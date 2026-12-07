"""Identify a license from its LICENSE file, or normalize a manifest's license name."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_LICENSE_STEMS = {"LICENSE", "LICENCE", "COPYING", "UNLICENSE"}
_HEAD_CHARS = 700
_BSD_CLAUSE = "redistribution and use in source and binary forms"

# (SPDX id, scope, phrases that must all appear). "head" = only the title block, because
# the GPL text itself mentions the LGPL/AGPL further down. Order matters: first match wins.
_SIGNATURES: list[tuple[str, str, tuple[str, ...]]] = [
    ("AGPL-3.0", "head", ("gnu affero general public license",)),
    ("LGPL-3.0", "head", ("gnu lesser general public license", "version 3")),
    ("LGPL-2.1", "head", ("gnu lesser general public license", "version 2.1")),
    ("GPL-3.0", "head", ("gnu general public license", "version 3")),
    ("GPL-2.0", "head", ("gnu general public license", "version 2")),
    ("Apache-2.0", "head", ("apache license", "version 2.0")),
    ("MPL-2.0", "head", ("mozilla public license", "2.0")),
    ("Unlicense", "full", ("this is free and unencumbered software",)),
    ("CC0-1.0", "head", ("cc0 1.0 universal",)),
    ("BSD-3-Clause", "full", (_BSD_CLAUSE, "neither the name")),
    ("BSD-2-Clause", "full", (_BSD_CLAUSE,)),
    ("ISC", "full", ("permission to use, copy, modify, and/or distribute this software",)),
    ("MIT", "full", ("permission is hereby granted, free of charge",)),
]  # fmt: skip

_PERMISSIVE_WITH_HOLDER = {"MIT", "BSD-2-Clause", "BSD-3-Clause", "ISC"}
_COPYRIGHT = re.compile(
    r"^\s*(?:copyright|\(c\)|©)\s*(?:\(c\)|©)?\s*\d{4}(?:\s*[-,]\s*\d{4})*\s+(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_ALIASES = {
    "mit": "MIT",
    "mit license": "MIT",
    "the mit license": "MIT",
    "apache 2.0": "Apache-2.0",
    "apache-2.0": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache license, version 2.0": "Apache-2.0",
    "gpl-3.0": "GPL-3.0",
    "gpl-3.0-only": "GPL-3.0",
    "gpl-3.0-or-later": "GPL-3.0",
    "gplv3": "GPL-3.0",
    "gpl-2.0": "GPL-2.0",
    "gplv2": "GPL-2.0",
    "bsd": "BSD-3-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "bsd-2-clause": "BSD-2-Clause",
    "isc": "ISC",
    "isc license": "ISC",
    "unlicense": "Unlicense",
    "mpl-2.0": "MPL-2.0",
}


@dataclass(frozen=True)
class LicenseInfo:
    spdx: str  # e.g. "MIT"
    filename: str  # e.g. "LICENSE"
    holder: str | None = None  # copyright holder, only for permissive licenses


def normalize_license_name(raw: str | None) -> str | None:
    """'MIT License' -> 'MIT'. Unknown names (and SPDX expressions) are kept as written."""
    if not raw or not raw.strip():
        return None
    cleaned = raw.strip()
    return _ALIASES.get(cleaned.lower(), cleaned)


def identify_license(text: str) -> str | None:
    """Return the SPDX id of a license text, or None when it is not recognised."""
    flat = re.sub(r"\s+", " ", text).lower()
    head = flat[:_HEAD_CHARS]
    for spdx, scope, phrases in _SIGNATURES:
        haystack = head if scope == "head" else flat
        if all(phrase in haystack for phrase in phrases):
            return spdx
    return None


def find_license_file(root: Path) -> Path | None:
    """Find LICENSE / LICENSE.md / LICENSE.txt / COPYING ... at the project root."""
    try:
        candidates = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError:
        return None
    for path in candidates:
        stem = path.name.split(".")[0].split("-")[0].upper()
        if stem in _LICENSE_STEMS and path.is_file():
            return path
    return None


def detect_license(root: Path) -> LicenseInfo | None:
    """Read the project's license file. None when there is no file or it is unreadable."""
    path = find_license_file(root)
    if path is None:
        return None
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    spdx = identify_license(text)
    if spdx is None:
        return LicenseInfo(spdx="", filename=path.name)  # a file exists, but unrecognised
    holder = None
    if spdx in _PERMISSIVE_WITH_HOLDER and (match := _COPYRIGHT.search(text)):
        holder = re.sub(r"\s*<[^>]*>", "", match.group(1)).rstrip(".").strip() or None
    return LicenseInfo(spdx=spdx, filename=path.name, holder=holder)
