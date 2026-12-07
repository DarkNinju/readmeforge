"""Dart and Flutter projects: pubspec.yaml (read with plain text rules, no YAML library)."""

from __future__ import annotations

import re
from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import read_text
from readmeforge.models import Dependency, DetectionResult, EntryPoint

_TOP_SCALAR = re.compile(r"^(\w+):[ \t]+(.+?)[ \t]*$")
_SECTION = re.compile(r"^(\w+):[ \t]*$")
_DEPENDENCY = re.compile(r"^ {2}([\w.]+):(?:[ \t]+(.+?))?[ \t]*$")


def _unquote(value: str) -> str:
    value = value.split(" #")[0].strip()
    return value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"" else value


@register
class DartDetector(Detector):
    ecosystem = "dart"
    language = "Dart"
    markers = ("pubspec.yaml",)
    extensions = (".dart",)

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        result.manifest_files.append("pubspec.yaml")
        try:
            text = read_text(root / "pubspec.yaml")
        except ParseError as exc:
            result.warnings.append(str(exc))
            return result

        scalars: dict[str, str] = {}
        sections: dict[str, list[tuple[str, str]]] = {}
        current: str | None = None
        for line in text.splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if (match := _TOP_SCALAR.match(line)) and not line.startswith(" "):
                scalars[match.group(1)] = _unquote(match.group(2))
                current = None
            elif (match := _SECTION.match(line)) and not line.startswith(" "):
                current = match.group(1)
                sections.setdefault(current, [])
            elif current and (match := _DEPENDENCY.match(line)):
                sections[current].append((match.group(1), _unquote(match.group(2) or "")))

        result.name = scalars.get("name")
        result.description = scalars.get("description")
        result.version = scalars.get("version")
        result.repository = scalars.get("repository") or scalars.get("homepage")
        flutter = any(name == "flutter" for name, _ in sections.get("dependencies", []))
        for name, version in sections.get("dependencies", []):
            if name not in ("flutter", "flutter_localizations"):
                result.dependencies.append(Dependency(name, version or None))
        for name, version in sections.get("dev_dependencies", []):
            if name not in ("flutter_test", "flutter_lints"):
                result.dependencies.append(Dependency(name, version or None, dev=True))
        if sdk := next((v for n, v in sections.get("environment", []) if n == "sdk"), None):
            result.language_version = f"Dart {sdk}"

        tool = "flutter" if flutter else "dart"
        result.install_commands = [f"{tool} pub get"]
        result.test_commands = [f"{tool} test"]
        bins = (
            sorted(p.stem for p in (root / "bin").glob("*.dart")) if (root / "bin").is_dir() else []
        )
        if flutter:
            result.project_type = "application"
            result.usage_commands = ["flutter run"]
        elif bins:
            result.project_type = "cli"
            result.entry_points = [EntryPoint(b, f"bin/{b}.dart") for b in bins]
            result.usage_commands = [f"dart run bin/{b}.dart" for b in bins[:3]]
        else:
            result.project_type = "library"
        return result
