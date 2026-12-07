"""Swift packages: Package.swift (read as text, never built or executed)."""

from __future__ import annotations

import re
from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import read_text
from readmeforge.models import Dependency, DetectionResult, EntryPoint

_PACKAGE_NAME = re.compile(r"Package\s*\(\s*name:\s*\"([^\"]+)\"")
_TOOLS_VERSION = re.compile(r"swift-tools-version:\s*([\d.]+)")
_DEPENDENCY = re.compile(
    r"\.package\s*\(\s*url:\s*\"([^\"]+)\"(?:[^)]*?(?:from:|exact:)\s*\"([^\"]+)\")?"
)
_EXECUTABLE = re.compile(r"\.executable\s*\(\s*name:\s*\"([^\"]+)\"")


@register
class SwiftDetector(Detector):
    ecosystem = "swift"
    language = "Swift"
    markers = ("Package.swift",)
    extensions = (".swift",)

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        result.manifest_files.append("Package.swift")
        try:
            text = read_text(root / "Package.swift")
        except ParseError as exc:
            result.warnings.append(str(exc))
            return result

        if match := _PACKAGE_NAME.search(text):
            result.name = match.group(1)
        if match := _TOOLS_VERSION.search(text):
            result.language_version = f"Swift {match.group(1)}"
        for url, version in _DEPENDENCY.findall(text):
            name = url.rstrip("/").removesuffix(".git").rsplit("/", 1)[-1]
            result.dependencies.append(Dependency(name, version or None))

        executables = _EXECUTABLE.findall(text)
        result.install_commands = ["swift build"]
        result.test_commands = ["swift test"]
        if executables:
            result.project_type = "cli"
            result.entry_points = [EntryPoint(name, name) for name in executables]
            result.usage_commands = [f"swift run {name}" for name in executables[:3]]
        else:
            result.project_type = "library"
        return result
