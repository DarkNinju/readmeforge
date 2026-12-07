"""Go projects: go.mod."""

from __future__ import annotations

import re
from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import read_text
from readmeforge.models import Dependency, DetectionResult, EntryPoint

_FORGES = ("github.com", "gitlab.com", "bitbucket.org")


@register
class GoDetector(Detector):
    ecosystem = "go"
    language = "Go"
    markers = ("go.mod", "go.work")
    extensions = (".go",)

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        if not (root / "go.mod").is_file():  # a workspace root can hold only go.work
            result.manifest_files.append("go.work")
            result.project_type = "library"
            result.install_commands = ["go work sync"]
            result.test_commands = ["go test ./..."]
            return result
        result.manifest_files.append("go.mod")
        try:
            text = read_text(root / "go.mod")
        except ParseError as exc:
            result.warnings.append(str(exc))
            return result

        module = re.search(r"^module\s+(\S+)", text, re.MULTILINE)
        if module:
            path = module.group(1).strip('"')
            result.name = self._short_name(path)
            result.repository = self._repository(path)
        if version := re.search(r"^go\s+(\d[\w.]*)", text, re.MULTILINE):
            result.language_version = f"Go {version.group(1)}"

        result.dependencies = self._requirements(text)
        self._commands(root, result)
        return result

    @staticmethod
    def _short_name(module: str) -> str:
        parts = module.split("/")
        if len(parts) > 1 and re.fullmatch(r"v\d+", parts[-1]):  # github.com/x/tool/v2
            return parts[-2]
        return parts[-1]

    @staticmethod
    def _repository(module: str) -> str | None:
        parts = module.split("/")
        if len(parts) >= 3 and parts[0] in _FORGES:
            return "https://" + "/".join(parts[:3])
        return None

    @staticmethod
    def _requirements(text: str) -> list[Dependency]:
        lines = [m.group(1) for m in re.finditer(r"^require\s*\((.*?)^\)", text, re.S | re.M)]
        lines += re.findall(r"^require\s+(\S+\s+\S+.*)$", text, re.MULTILINE)
        deps: list[Dependency] = []
        for block in lines:
            for line in block.splitlines():
                if "// indirect" in line or not line.strip():
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    deps.append(Dependency(parts[0], parts[1]))
        return deps

    @staticmethod
    def _commands(root: Path, r: DetectionResult) -> None:
        if (root / "main.go").is_file() and r.name:
            r.entry_points.append(EntryPoint(r.name, "."))
        cmd_dir = root / "cmd"
        if cmd_dir.is_dir():
            for sub in sorted(cmd_dir.iterdir()):
                if (sub / "main.go").is_file():
                    r.entry_points.append(EntryPoint(sub.name, f"./cmd/{sub.name}"))

        r.install_commands = ["go mod download"]
        r.test_commands = ["go test ./..."]
        if r.entry_points:
            r.project_type = "cli" if (root / "cmd").is_dir() else "application"
            r.usage_commands = [f"go run {ep.target}" for ep in r.entry_points[:3]]
        else:
            r.project_type = "library"
