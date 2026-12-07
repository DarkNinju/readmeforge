"""Monorepos: find the packages of a workspace (npm/pnpm/yarn, Cargo, Go, uv).

Only manifests are read. Member patterns are limited to what these tools document: plain
folders and `*` wildcards in a path segment (`packages/*`, `crates/*/plugins`), plus `!`/`exclude`
entries. A member must hold a manifest that a detector understands, so a glob that also matches
`docs/` or `scripts/` does not add noise.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

from readmeforge.detectors import registered_detectors
from readmeforge.errors import ParseError
from readmeforge.fileutils import load_json, load_toml, read_text
from readmeforge.gitignore import GitIgnore

MAX_PACKAGES = 100
_SKIPPED = {"node_modules", ".git", "target", "dist", "build", "venv", ".venv", "vendor"}


@dataclass(frozen=True)
class Package:
    """One package of a monorepo."""

    path: str  # relative to the project root, with forward slashes
    name: str
    language: str
    description: str | None = None
    version: str | None = None


def _strings(value: object) -> list[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _patterns(root: Path) -> tuple[list[str], list[str]]:
    """(include patterns, exclude patterns) declared by the workspace tools, in file order."""
    include: list[str] = []
    exclude: list[str] = []

    def add(items: list[str]) -> None:
        for item in items:
            (exclude if item.startswith("!") else include).append(item.lstrip("!"))

    try:
        if (root / "package.json").is_file():
            data = load_json(root / "package.json").get("workspaces")
            add(_strings(data.get("packages") if isinstance(data, dict) else data))
        if (root / "pnpm-workspace.yaml").is_file():
            block = re.search(
                r"^packages:\s*\n((?:[ \t]+-.*\n?|[ \t]*#.*\n?|\n)*)",
                read_text(root / "pnpm-workspace.yaml"),
                re.MULTILINE,
            )
            for line in (block.group(1) if block else "").splitlines():
                if match := re.match(r"\s*-\s*['\"]?([^'\"#]+?)['\"]?\s*(?:#.*)?$", line):
                    add([match.group(1)])
        if (root / "Cargo.toml").is_file():
            workspace = load_toml(root / "Cargo.toml").get("workspace")
            if isinstance(workspace, dict):
                add(_strings(workspace.get("members")))
                exclude += _strings(workspace.get("exclude"))
        if (root / "pyproject.toml").is_file():
            tool = load_toml(root / "pyproject.toml").get("tool")
            uv = tool.get("uv", {}).get("workspace") if isinstance(tool, dict) else None
            if isinstance(uv, dict):
                add(_strings(uv.get("members")))
                exclude += _strings(uv.get("exclude"))
        if (root / "go.work").is_file():
            text = read_text(root / "go.work")
            uses = re.findall(r"^use\s+(?!\()(\S+)", text, re.MULTILINE)
            for block in re.findall(r"^use\s*\((.*?)^\)", text, re.MULTILINE | re.DOTALL):
                uses += [ln.split("//")[0].strip() for ln in block.splitlines()]
            add([u.strip('"') for u in uses if u.strip()])
    except ParseError:
        pass  # a broken manifest is already reported by its detector
    return include, exclude


def _expand(root: Path, pattern: str) -> list[Path]:
    """Folders matching `pattern`, each segment may contain wildcards. Never leaves `root`."""
    pattern = pattern.strip().removeprefix("./").rstrip("/")
    parts = [p for p in pattern.split("/") if p not in ("", ".")]
    if not parts or ".." in parts or Path(pattern).is_absolute():
        return []
    current = [root]
    for part in parts:
        step: list[Path] = []
        for folder in current:
            part_matches = ["*"] if part == "**" else [part]  # `**` = one level, good enough
            for candidate in part_matches:
                if not any(c in candidate for c in "*?["):
                    step.append(folder / candidate)
                    continue
                try:
                    entries = sorted(folder.iterdir())
                except OSError:
                    continue
                step += [
                    e
                    for e in entries
                    if fnmatch.fnmatchcase(e.name, candidate) and e.name not in _SKIPPED
                ]
        current = step
    return [c for c in current if c.is_dir() and not c.is_symlink()]


def _describe(folder: Path, relative: str) -> Package | None:
    for detector in registered_detectors():
        if not detector.matches(folder):
            continue
        found = detector.detect(folder)
        if found.name:
            return Package(relative, found.name, found.language, found.description, found.version)
        return Package(relative, folder.name, found.language, found.description, found.version)
    return None


def detect_packages(root: Path, gitignore: GitIgnore | None = None) -> list[Package]:
    """The packages declared by the workspace files of `root` (empty for a normal project)."""
    include, exclude = _patterns(root)
    if not include:
        return []
    excluded = {p for pattern in exclude for p in _expand(root, pattern)}
    packages: list[Package] = []
    seen: set[Path] = set()
    for pattern in include:
        for folder in _expand(root, pattern):
            if folder in seen or folder in excluded or folder == root:
                continue
            seen.add(folder)
            relative = folder.relative_to(root).as_posix()
            if gitignore is not None and gitignore.is_ignored(relative, True):
                continue
            if package := _describe(folder, relative):
                packages.append(package)
            if len(packages) >= MAX_PACKAGES:
                return sorted(packages, key=lambda p: p.path)
    return sorted(packages, key=lambda p: p.path)
