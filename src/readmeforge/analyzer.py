"""Run every detector and merge their findings into a single ProjectInfo."""

from __future__ import annotations

import os
from collections import Counter
from pathlib import Path
from typing import TypeVar

from readmeforge.detectors import Detector, registered_detectors
from readmeforge.errors import NothingDetectedError, ProjectAccessError, ProjectNotFoundError
from readmeforge.extras import detect_ci, detect_docker, detect_env
from readmeforge.git_utils import read_remote_url
from readmeforge.gitignore import GitIgnore
from readmeforge.license_utils import detect_license, normalize_license_name
from readmeforge.models import DetectionResult, ProjectInfo
from readmeforge.tree import build_tree, walk_files
from readmeforge.workspaces import detect_packages

_NOTEWORTHY_FILES = ("CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "CHANGELOG.md", "SECURITY.md")
_T = TypeVar("_T")


def resolve_project(path: Path | str) -> Path:
    """Validate the folder to analyze and return its absolute path."""
    root = Path(path).expanduser()
    if not root.exists():
        raise ProjectNotFoundError(f"Folder not found: {root}")
    if not root.is_dir():
        raise ProjectNotFoundError(f"Not a folder: {root}")
    root = root.resolve()
    if not os.access(root, os.R_OK | os.X_OK):
        raise ProjectAccessError(f"Permission denied: cannot read {root}")
    return root


def analyze(path: Path | str) -> ProjectInfo:
    """Analyze a project folder. Raises ReadmeforgeError subclasses for expected failures."""
    root = resolve_project(path)
    gitignore = GitIgnore.from_file(root / ".gitignore")

    matching = [d for d in registered_detectors() if d.matches(root)]
    if not matching:
        raise NothingDetectedError(
            f"No known project file found in {root}.\nSupported: " + ", ".join(_supported_markers())
        )
    results = [d.detect(root) for d in matching]
    ordered = _order_by_importance(root, gitignore, matching, results)

    info = _merge(root, ordered)
    _apply_license(root, info)
    info.repository = info.repository or read_remote_url(root)
    info.env_file, info.env_vars = detect_env(root)
    info.docker = detect_docker(root, info.name, info.env_file)
    info.ci = detect_ci(root)
    info.packages = detect_packages(root, gitignore)
    info.existing_files = [f for f in _NOTEWORTHY_FILES if (root / f).is_file()]
    info.tree = build_tree(root, gitignore)
    return info


def _supported_markers() -> list[str]:
    return sorted({m for d in registered_detectors() for m in d.markers})


def _order_by_importance(
    root: Path, gitignore: GitIgnore, detectors: list[Detector], results: list[DetectionResult]
) -> list[DetectionResult]:
    """Put the main ecosystem first: the one owning the most source files."""
    if len(results) == 1:
        return results
    counts: Counter[str] = Counter()
    for file in walk_files(root, gitignore):
        counts[file.suffix.lower()] += 1
    scores = [
        (sum(counts[ext] for ext in d.extensions), r.name is not None)
        for d, r in zip(detectors, results, strict=True)
    ]
    order = sorted(range(len(results)), key=lambda i: scores[i], reverse=True)
    return [results[i] for i in order]


def _first(values: list[_T | None]) -> _T | None:
    return next((v for v in values if v), None)


def _unique(items: list[_T], key=lambda item: item) -> list[_T]:
    seen: set = set()
    kept: list[_T] = []
    for item in items:
        if key(item) not in seen:
            seen.add(key(item))
            kept.append(item)
    return kept


def _merge(root: Path, results: list[DetectionResult]) -> ProjectInfo:
    def field(name: str):
        return _first([getattr(r, name) for r in results])

    def joined(name: str) -> list:
        return [item for r in results for item in getattr(r, name)]

    return ProjectInfo(
        path=root,
        name=field("name") or root.name,
        language=results[0].language,
        ecosystems=[r.ecosystem for r in results],
        description=field("description"),
        version=field("version"),
        author=field("author"),
        license=normalize_license_name(field("license")),
        repository=field("repository"),
        language_version=field("language_version"),
        project_type=field("project_type") or "application",
        keywords=_unique(joined("keywords")),
        dependencies=_unique(joined("dependencies"), key=lambda d: (d.name, d.dev)),
        scripts=_unique(joined("scripts"), key=lambda s: s.name),
        entry_points=_unique(joined("entry_points"), key=lambda e: e.name),
        install_commands=_unique(joined("install_commands")),
        usage_commands=_unique(joined("usage_commands")),
        test_commands=_unique(joined("test_commands")),
        manifest_files=joined("manifest_files"),
        warnings=joined("warnings"),
    )


def _apply_license(root: Path, info: ProjectInfo) -> None:
    """The LICENSE file wins over the manifest; its holder fills a missing author."""
    found = detect_license(root)
    if found is None:
        return
    info.license_file = found.filename
    if found.spdx:
        info.license = found.spdx
    if found.holder and not info.author:
        info.author = found.holder
