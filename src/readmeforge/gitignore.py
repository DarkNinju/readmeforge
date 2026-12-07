"""A small .gitignore matcher (root and nested files, no external dependency)."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class _Rule:
    regex: re.Pattern[str]
    negate: bool
    dir_only: bool
    base: str = ""  # folder (relative to the project root) of the .gitignore holding the rule


def _translate(pattern: str) -> str:
    """Translate one gitignore glob (without leading '!', '/' or trailing '/') to a regex."""
    out: list[str] = []
    i, n = 0, len(pattern)
    while i < n:
        char = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        if char == "*":
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        elif char == "[" and (end := pattern.find("]", i + 2)) != -1:
            body = pattern[i + 1 : end]
            body = "^" + body[1:] if body[:1] in ("!", "^") else body
            out.append("[" + body.replace("\\", "\\\\") + "]")
            i = end
        elif char == "\\" and i + 1 < n:
            i += 1
            out.append(re.escape(pattern[i]))
        else:
            out.append(re.escape(char))
        i += 1
    return "".join(out)


def _compile(line: str) -> _Rule | None:
    line = line.rstrip("\n").rstrip()
    if not line or line.startswith("#"):
        return None
    negate = line.startswith("!")
    if negate:
        line = line[1:]
    dir_only = line.endswith("/")
    line = line.rstrip("/")
    if not line:
        return None
    anchored = "/" in line
    line = line.lstrip("/")
    prefix = "^" if anchored else "^(?:.*/)?"
    return _Rule(re.compile(prefix + _translate(line) + "$"), negate, dir_only)


class GitIgnore:
    """Answers "would Git ignore this path?" for the .gitignore files of a project.

    The root file is loaded with `from_file`; files in sub-folders are added while walking
    the tree with `load_directory`. Rules of deeper files come last, so they win.
    """

    def __init__(self, lines: Iterable[str] = ()) -> None:
        self._rules: list[_Rule] = []
        self._loaded: set[str] = set()
        self._add(lines, base="")

    def _add(self, lines: Iterable[str], base: str) -> None:
        for line in lines:
            rule = _compile(line)
            if rule is not None:
                self._rules.append(replace(rule, base=base))

    @classmethod
    def from_file(cls, path: Path) -> GitIgnore:
        """Load the root .gitignore; a missing or unreadable file means "ignore nothing"."""
        ignore = cls()
        ignore._loaded.add("")
        with contextlib.suppress(OSError, UnicodeDecodeError):
            ignore._add(path.read_text(encoding="utf-8-sig").splitlines(), base="")
        return ignore

    def load_directory(self, directory: Path, root: Path) -> None:
        """Add the .gitignore found in `directory` (once). Unreadable files are skipped."""
        relative = "" if directory == root else directory.relative_to(root).as_posix()
        if relative in self._loaded:
            return
        self._loaded.add(relative)
        try:
            lines = (directory / ".gitignore").read_text(encoding="utf-8-sig").splitlines()
        except (OSError, UnicodeDecodeError):
            return
        self._add(lines, base=relative)

    def is_ignored(self, relative_path: str, is_dir: bool = False) -> bool:
        """`relative_path` uses '/' separators and is relative to the project root."""
        ignored = False
        for rule in self._rules:
            if rule.dir_only and not is_dir:
                continue
            target = relative_path
            if rule.base:
                prefix = rule.base + "/"
                if not relative_path.startswith(prefix):
                    continue
                target = relative_path[len(prefix) :]
            if rule.regex.match(target):
                ignored = not rule.negate
        return ignored
