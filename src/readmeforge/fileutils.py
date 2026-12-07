"""Small, forgiving file readers shared by the detectors."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from readmeforge.errors import ParseError

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - Python 3.10 only
    import tomli as tomllib


def read_text(path: Path) -> str:
    """Read a text file (UTF-8, BOM tolerated)."""
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise ParseError(f"Cannot read {path.name}: {exc}") from exc


def load_json(path: Path) -> dict[str, Any]:
    """Parse a JSON file whose top level must be an object."""
    try:
        data = json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        raise ParseError(f"Invalid JSON in {path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise ParseError(f"{path.name} must contain a JSON object")
    return data


def load_toml(path: Path) -> dict[str, Any]:
    """Parse a TOML file."""
    try:
        return tomllib.loads(read_text(path))
    except tomllib.TOMLDecodeError as exc:
        raise ParseError(f"Invalid TOML in {path.name}: {exc}") from exc
