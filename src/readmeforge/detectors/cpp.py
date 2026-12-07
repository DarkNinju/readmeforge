"""C and C++ projects built with CMake: CMakeLists.txt (read as text, never run)."""

from __future__ import annotations

import re
from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import read_text
from readmeforge.models import Dependency, DetectionResult, EntryPoint

_PROJECT = re.compile(
    r"^\s*project\s*\(\s*([\w.+-]+)(.*?)\)", re.IGNORECASE | re.MULTILINE | re.DOTALL
)
_VERSION = re.compile(r"\bVERSION\s+([\d][\w.]*)", re.IGNORECASE)
_DESCRIPTION = re.compile(r'\bDESCRIPTION\s+"([^"]+)"', re.IGNORECASE)
_HOMEPAGE = re.compile(r"\bHOMEPAGE_URL\s+\"?(https?://[^\s\")]+)", re.IGNORECASE)
_STANDARD = re.compile(r"\bCMAKE_(C|CXX)_STANDARD\s+(\d+)", re.IGNORECASE)
_EXECUTABLE = re.compile(r"^\s*add_executable\s*\(\s*([\w.+-]+)", re.IGNORECASE | re.MULTILINE)
_LIBRARY = re.compile(r"^\s*add_library\s*\(\s*([\w.+-]+)", re.IGNORECASE | re.MULTILINE)
_FIND_PACKAGE = re.compile(r"^\s*find_package\s*\(\s*([\w.+-]+)", re.IGNORECASE | re.MULTILINE)
_IGNORED_PACKAGES = {"threads", "git", "python", "python3", "doxygen"}


@register
class CppDetector(Detector):
    ecosystem = "cpp"
    language = "C++"
    markers = ("CMakeLists.txt",)
    extensions = (".cpp", ".cc", ".cxx", ".hpp", ".c", ".h")

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        result.manifest_files.append("CMakeLists.txt")
        try:
            text = read_text(root / "CMakeLists.txt")
        except ParseError as exc:
            result.warnings.append(str(exc))
            return result

        if match := _PROJECT.search(text):
            result.name = match.group(1)
            arguments = match.group(2)
            if version := _VERSION.search(arguments):
                result.version = version.group(1)
            if description := _DESCRIPTION.search(arguments):
                result.description = description.group(1)
            if homepage := _HOMEPAGE.search(arguments):
                result.repository = homepage.group(1)
            if re.search(r"\bLANGUAGES\s+C\s*(?:\)|$)", arguments + ")", re.IGNORECASE):
                result.language = "C"
        if standard := _STANDARD.search(text):
            label = "C" if standard.group(1).upper() == "C" else "C++"
            result.language_version = f"{label}{standard.group(2)}"

        seen: set[str] = set()
        for package in _FIND_PACKAGE.findall(text):
            if package.lower() not in _IGNORED_PACKAGES and package not in seen:
                seen.add(package)
                result.dependencies.append(Dependency(package))

        executables = _EXECUTABLE.findall(text)
        result.install_commands = ["cmake -S . -B build", "cmake --build build"]
        if re.search(r"\b(enable_testing|add_test|gtest_discover_tests)\b", text):
            result.test_commands = ["ctest --test-dir build"]
        if executables:
            result.project_type = "cli"
            result.entry_points = [EntryPoint(name, f"build/{name}") for name in executables]
            result.usage_commands = [f"./build/{name}" for name in executables[:3]]
        else:
            result.project_type = "library" if _LIBRARY.search(text) else "application"
        return result
