"""Errors that are shown to the user as a clean message (no traceback)."""

from __future__ import annotations


class ReadmeforgeError(Exception):
    """Base class for expected, user-facing errors."""


class ProjectNotFoundError(ReadmeforgeError):
    """The given path does not exist or is not a folder."""


class ProjectAccessError(ReadmeforgeError):
    """The project folder cannot be read (permissions)."""


class NothingDetectedError(ReadmeforgeError):
    """No known project file was found in the folder."""


class ParseError(Exception):
    """A manifest file is unreadable or malformed. Detectors turn it into a warning."""
