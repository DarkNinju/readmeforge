""".NET projects: *.csproj, *.fsproj (found at the root, or one folder down next to a .sln)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import read_text
from readmeforge.models import Dependency, DetectionResult
from readmeforge.textutils import join_people, normalize_repo_url

_PROJECT_PATTERNS = ("*.csproj", "*.fsproj")


def _find_project(root: Path) -> Path | None:
    for pattern in _PROJECT_PATTERNS:
        if found := sorted(root.glob(pattern)):
            return found[0]
    if any(root.glob("*.sln")):  # solution at the root, projects in sub-folders
        for pattern in _PROJECT_PATTERNS:
            if found := sorted(root.glob(f"*/{pattern}")):
                return found[0]
    return None


@register
class DotnetDetector(Detector):
    ecosystem = "dotnet"
    language = "C#"
    extensions = (".cs", ".fs")

    def matches(self, root: Path) -> bool:
        return _find_project(root) is not None

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        project = _find_project(root)
        if project is None:  # pragma: no cover - matches() guarantees one
            return result
        relative = project.relative_to(root)
        result.manifest_files.append(relative.as_posix())
        if project.suffix == ".fsproj":
            result.language = "F#"
        try:
            self._read(project, result)
        except ParseError as exc:
            result.warnings.append(str(exc))
        result.name = result.name or project.stem
        self._commands(root, relative, result)
        return result

    @staticmethod
    def _read(project: Path, r: DetectionResult) -> None:
        text = read_text(project)
        if "<!DOCTYPE" in text or "<!ENTITY" in text:
            raise ParseError(
                f"{project.name} uses a DOCTYPE/ENTITY declaration, skipped for safety"
            )
        try:
            tree = ET.fromstring(text)
        except ET.ParseError as exc:
            raise ParseError(f"Invalid XML in {project.name}: {exc}") from exc

        def prop(*names: str) -> str | None:
            for name in names:
                node = tree.find(f"PropertyGroup/{name}")
                if node is not None and node.text and node.text.strip():
                    return node.text.strip()
            return None

        r.name = prop("PackageId", "AssemblyName")
        r.version = prop("Version", "VersionPrefix")
        r.description = prop("Description")
        r.license = prop("PackageLicenseExpression")
        r.repository = normalize_repo_url(prop("RepositoryUrl", "PackageProjectUrl"))
        r.author = join_people((prop("Authors") or "").replace(";", ",").split(","))
        framework = prop("TargetFramework", "TargetFrameworks")
        if framework:
            r.language_version = f".NET {framework.split(';')[0]}"
        r.project_type = "application" if prop("OutputType") in {"Exe", "WinExe"} else "library"

        for ref in tree.iter("PackageReference"):
            name = ref.get("Include")
            if name:
                version = ref.get("Version") or ref.findtext("Version")
                is_test = any(k in name.lower() for k in ("test", "xunit", "nunit", "moq"))
                r.dependencies.append(Dependency(name, version, dev=is_test))

    @staticmethod
    def _commands(root: Path, project: Path, r: DetectionResult) -> None:
        target = "" if len(project.parts) == 1 else f" --project {project.parent.as_posix()}"
        r.install_commands = ["dotnet restore", "dotnet build"]
        if r.project_type == "application":
            r.usage_commands = [f"dotnet run{target}"]
        if any(d.dev for d in r.dependencies) or any(root.glob("**/*Tests*.csproj")):
            r.test_commands = ["dotnet test"]
