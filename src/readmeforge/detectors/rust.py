"""Rust projects: Cargo.toml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import load_toml
from readmeforge.models import Dependency, DetectionResult, EntryPoint
from readmeforge.textutils import join_people, normalize_repo_url


@register
class RustDetector(Detector):
    ecosystem = "rust"
    language = "Rust"
    markers = ("Cargo.toml",)
    extensions = (".rs",)

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        result.manifest_files.append("Cargo.toml")
        try:
            data = load_toml(root / "Cargo.toml")
        except ParseError as exc:
            result.warnings.append(str(exc))
            data = {}

        package = data.get("package") if isinstance(data.get("package"), dict) else {}
        result.name = _text(package.get("name"))
        result.description = _text(package.get("description"))
        result.version = _text(package.get("version"))  # {workspace = true} is ignored
        result.license = _text(package.get("license"))
        result.repository = normalize_repo_url(_text(package.get("repository")))
        result.keywords = [k for k in package.get("keywords", []) if isinstance(k, str)]
        result.author = join_people([str(a) for a in package.get("authors", [])])
        if msrv := _text(package.get("rust-version")):
            result.language_version = f"Rust {msrv}"

        for key, dev in (("dependencies", False), ("dev-dependencies", True),
                         ("build-dependencies", True)):  # fmt: skip
            for name, spec in data.get(key, {}).items():
                result.dependencies.append(Dependency(name, _version(spec), dev=dev))

        self._targets(root, data, result)
        return result

    @staticmethod
    def _targets(root: Path, data: dict[str, Any], r: DetectionResult) -> None:
        bins = [b.get("name") for b in data.get("bin", []) if isinstance(b, dict)]
        if (root / "src" / "main.rs").is_file() and r.name and r.name not in bins:
            bins.insert(0, r.name)
        r.entry_points = [EntryPoint(str(b), "") for b in bins if b]

        if r.entry_points:
            r.project_type = "cli"
            r.install_commands = ["cargo install --path ."]
            r.usage_commands = ["cargo run --release"]
        else:
            r.project_type = "library"
            r.install_commands = ["cargo build --release"]
        r.test_commands = ["cargo test"]


def _version(spec: Any) -> str | None:
    if isinstance(spec, dict):
        spec = spec.get("version")
    return spec if isinstance(spec, str) else None


def _text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None
