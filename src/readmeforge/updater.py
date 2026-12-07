"""Refresh the generated parts of an existing README without touching what people wrote.

Sections built from detected facts are wrapped by `render()` in invisible markers:

    <!-- readmeforge:start installation -->
    ...
    <!-- readmeforge:end installation -->

`update_readme` replaces the content of those blocks and leaves everything else exactly as it is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from readmeforge.renderer import LANGUAGES, load_strings

_BLOCK = re.compile(
    r"<!-- readmeforge:start (?P<key>\w+)(?P<attrs>[^>]*?)-->.*?<!-- readmeforge:end (?P=key) -->",
    re.DOTALL,
)
_ATTR = re.compile(r"(\w+)=(\S+)")
_H2 = re.compile(r"^##[ \t]+(.+?)[ \t]*#*[ \t]*$")
_UNMANAGED = {"header", "description"}  # no heading to look for, never added from scratch
_ALIASES = {
    "install": "installation",
    "setup": "installation",
    "getting started": "installation",
    "quick start": "usage",
    "examples": "usage",
    "example": "usage",
    "prerequisites": "requirements",
    "tests": "testing",
    "running tests": "testing",
    "project layout": "structure",
    "folder structure": "structure",
    "licence": "license",
    "contents": "toc",
    "contribute": "contributing",
    "environment variables": "configuration",
    "environment": "configuration",
    "config": "configuration",
    "env": "configuration",
    "docker compose": "docker",
    "containers": "docker",
    "workspaces": "packages",
    "monorepo": "packages",
}


@dataclass(frozen=True)
class Block:
    """One marked block found in a README."""

    key: str
    attrs: dict[str, str]
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class Change:
    """What happened to one generated section. `status` is one of:

    updated, unchanged, kept (the README has its own, unmarked version), missing, added.
    """

    key: str
    status: str


@dataclass(frozen=True)
class UpdateResult:
    text: str
    changes: list[Change]
    changed: bool


def find_blocks(text: str) -> list[Block]:
    return [
        Block(m["key"], dict(_ATTR.findall(m["attrs"])), m.group(0), m.start(), m.end())
        for m in _BLOCK.finditer(text)
    ]


def read_meta(text: str) -> dict[str, str]:
    """Template and language recorded in the header marker (empty for hand-written READMEs)."""
    return next((b.attrs for b in find_blocks(text) if b.key == "header"), {})


def _normalize(title: str) -> str:
    return re.sub(r"[^\w\s]", "", title).strip().lower()  # drops emoji and punctuation


@lru_cache(maxsize=1)
def _titles() -> dict[str, str]:
    """Normalized heading text (any supported language) -> section key."""
    titles = dict(_ALIASES)
    for lang in LANGUAGES:
        for key, title in load_strings(lang)["sections"].items():
            titles[_normalize(title)] = key
    return titles


def _headings(text: str) -> list[tuple[str, int, int]]:
    """Level-2 headings outside code fences: (title, start offset, end offset)."""
    found: list[tuple[str, int, int]] = []
    in_fence, offset, current = False, 0, None
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
        elif not in_fence and (match := _H2.match(line.rstrip("\r\n"))):
            if current:
                found.append((current[0], current[1], offset))
            current = (match.group(1), offset)
        offset += len(line)
    if current:
        found.append((current[0], current[1], offset))
    return found


def detect_language(text: str) -> str:
    """Guess the language of a hand-written README from its section titles."""
    scores = dict.fromkeys(LANGUAGES, 0)
    for lang in LANGUAGES:
        names = {_normalize(t) for t in load_strings(lang)["sections"].values()}
        scores[lang] = sum(_normalize(title) in names for title, _, _ in _headings(text))
    return max(LANGUAGES, key=lambda lang: (scores[lang], lang == "en"))


def _hand_written_sections(text: str, blocks: list[Block]) -> dict[str, tuple[int, int]]:
    """Known sections that the README holds outside any marker: key -> (start, end)."""
    sections: dict[str, tuple[int, int]] = {}
    for title, start, end in _headings(text):
        key = _titles().get(_normalize(title))
        if key is None or key in sections:
            continue
        if any(b.start <= start < b.end for b in blocks):
            continue  # heading belongs to a marked block
        cut = min([b.start for b in blocks if b.start > start] + [end])
        sections[key] = (start, cut)
    return sections


def _insertion(before: str, after: str, blocks: list[str]) -> str:
    """Text to insert between `before` and `after`, with one blank line around it."""
    lead = len(before) - len(before.rstrip("\n"))
    trail = len(after) - len(after.lstrip("\n"))
    prefix = "\n" * max(0, 2 - lead) if before else ""
    suffix = "\n" * max(0, 2 - trail) if after.strip() else "\n"
    return prefix + "\n\n".join(blocks) + suffix


def update_readme(existing: str, generated: str, add_missing: bool = False) -> UpdateResult:
    """Refresh the marked blocks of `existing` with those of `generated`.

    Blocks present in both are replaced. Sections the README already has in its own words
    (same heading, no marker) are kept untouched. With `add_missing`, generated sections that
    the README lacks entirely are inserted after the section that precedes them.
    """
    old_blocks = find_blocks(existing)
    own = _hand_written_sections(existing, old_blocks)
    edits: list[tuple[int, int, str]] = []
    inserts: dict[int, list[str]] = {}
    changes: list[Change] = []
    anchor: int | None = None

    for new in find_blocks(generated):
        fresh = new.text.strip()
        olds = [b for b in old_blocks if b.key == new.key]
        if olds:
            stale = [b for b in olds if b.text.strip() != fresh]
            edits += [(b.start, b.end, fresh) for b in stale]
            changes.append(Change(new.key, "updated" if stale else "unchanged"))
            anchor = olds[-1].end
        elif new.key in own:
            changes.append(Change(new.key, "kept"))
            anchor = own[new.key][1]
        elif new.key in _UNMANAGED:
            continue
        elif add_missing:
            if anchor is None:
                starts = [s for s, _ in own.values()] + [b.start for b in old_blocks]
                anchor = min(starts, default=len(existing))
            inserts.setdefault(anchor, []).append(fresh)
            changes.append(Change(new.key, "added"))
        else:
            changes.append(Change(new.key, "missing"))

    for position, blocks in inserts.items():
        edits.append(
            (position, position, _insertion(existing[:position], existing[position:], blocks))
        )
    text = existing
    for start, end, replacement in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        text = text[:start] + replacement + text[end:]
    return UpdateResult(text=text, changes=changes, changed=text != existing)
