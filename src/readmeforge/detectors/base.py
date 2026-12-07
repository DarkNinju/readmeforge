"""Common interface and registry for ecosystem detectors.

To support a new ecosystem, subclass `Detector`, decorate it with `@register`
and import the module in `detectors/__init__.py`. See CONTRIBUTING.md.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import ClassVar

from readmeforge.models import DetectionResult


class Detector(ABC):
    """Looks for one ecosystem (Python, Node, ...) in a project folder."""

    #: Short machine name, unique across detectors ("python", "node", ...).
    ecosystem: ClassVar[str]
    #: Human-readable language name shown in the README ("Python", ...).
    language: ClassVar[str]
    #: Files at the project root whose presence means "this ecosystem is used".
    markers: ClassVar[tuple[str, ...]] = ()
    #: Source file extensions, used to pick the main language of mixed projects.
    extensions: ClassVar[tuple[str, ...]] = ()

    def matches(self, root: Path) -> bool:
        """Return True when the folder looks like a project of this ecosystem."""
        return any((root / marker).is_file() for marker in self.markers)

    @abstractmethod
    def detect(self, root: Path) -> DetectionResult:
        """Extract metadata. Must not raise on malformed files: add a warning instead."""

    def new_result(self) -> DetectionResult:
        return DetectionResult(ecosystem=self.ecosystem, language=self.language)


_REGISTRY: list[type[Detector]] = []


def register(cls: type[Detector]) -> type[Detector]:
    """Class decorator adding a detector to the registry."""
    if any(existing.ecosystem == cls.ecosystem for existing in _REGISTRY):
        raise ValueError(f"A detector for '{cls.ecosystem}' is already registered")
    _REGISTRY.append(cls)
    return cls


def registered_detectors() -> list[Detector]:
    """Instantiate every registered detector, in registration order."""
    return [cls() for cls in _REGISTRY]
