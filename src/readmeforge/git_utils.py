"""Read the Git remote URL straight from .git/config (no `git` binary needed)."""

from __future__ import annotations

import re
from pathlib import Path

from readmeforge.textutils import normalize_repo_url

_SECTION = re.compile(r'^\s*\[\s*remote\s+"([^"]+)"\s*\]\s*$', re.IGNORECASE)
_ANY_SECTION = re.compile(r"^\s*\[")
_URL = re.compile(r"^\s*url\s*=\s*(.+?)\s*$", re.IGNORECASE)


def _find_git_dir(start: Path) -> Path | None:
    """Locate the git directory of `start` or of one of its parents."""
    for folder in (start, *start.parents):
        candidate = folder / ".git"
        try:
            if candidate.is_dir():
                return candidate
            if candidate.is_file():  # worktree or submodule: ".git" holds "gitdir: <path>"
                content = candidate.read_text(encoding="utf-8").strip()
                if content.startswith("gitdir:"):
                    target = (folder / content.removeprefix("gitdir:").strip()).resolve()
                    commondir = target / "commondir"
                    if commondir.is_file():
                        return (target / commondir.read_text(encoding="utf-8").strip()).resolve()
                    return target
        except (OSError, UnicodeDecodeError):
            return None
    return None


def read_remote_url(project: Path) -> str | None:
    """Return the cleaned URL of `origin` (or the first remote), or None."""
    git_dir = _find_git_dir(project)
    if git_dir is None:
        return None
    try:
        lines = (git_dir / "config").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None

    remotes: dict[str, str] = {}
    current: str | None = None
    for line in lines:
        if match := _SECTION.match(line):
            current = match.group(1)
        elif _ANY_SECTION.match(line):
            current = None
        elif current and (url := _URL.match(line)):
            remotes.setdefault(current, url.group(1))

    raw = remotes.get("origin") or next(iter(remotes.values()), None)
    return normalize_repo_url(raw)
