"""Elixir projects: mix.exs (read with text rules; the file is never executed)."""

from __future__ import annotations

import re
from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import read_text
from readmeforge.models import Dependency, DetectionResult, EntryPoint

_DEP = re.compile(r'\{:(\w+)(?:,\s*"([^"]+)")?[^}]*\}')


@register
class ElixirDetector(Detector):
    ecosystem = "elixir"
    language = "Elixir"
    markers = ("mix.exs",)
    extensions = (".ex", ".exs")

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        result.manifest_files.append("mix.exs")
        try:
            text = read_text(root / "mix.exs")
        except ParseError as exc:
            result.warnings.append(str(exc))
            return result

        if match := re.search(r"\bapp:\s*:(\w+)", text):
            result.name = match.group(1)
        if match := re.search(r'\bversion:\s*"([^"]+)"', text):
            result.version = match.group(1)
        if match := re.search(r'\bdescription:\s*"([^"]+)"', text):
            result.description = match.group(1)
        if match := re.search(r'\bsource_url:\s*"([^"]+)"', text) or re.search(
            r'"(?:GitHub|Github|github)"\s*=>\s*"([^"]+)"', text
        ):
            result.repository = match.group(1).removesuffix(".git")
        if match := re.search(r'\belixir:\s*"([^"]+)"', text):
            result.language_version = f"Elixir {match.group(1)}"

        deps_block = re.search(r"defp?\s+deps\s+do(.*?)\n\s*end", text, re.DOTALL)
        for name, version in _DEP.findall(deps_block.group(1) if deps_block else ""):
            dev = False
            result.dependencies.append(Dependency(name, version or None, dev=dev))
        for item in result.dependencies[:]:  # `only: :dev` / `only: [:dev, :test]`
            pattern = rf"\{{:{item.name}\b[^}}]*only:\s*(?::dev|:test|\[[^\]]*(?::dev|:test))"
            if re.search(pattern, deps_block.group(1) if deps_block else ""):
                result.dependencies[result.dependencies.index(item)] = Dependency(
                    item.name, item.version, dev=True
                )

        phoenix = any(d.name == "phoenix" for d in result.dependencies)
        result.install_commands = ["mix deps.get"]
        result.test_commands = ["mix test"]
        if re.search(r"\bescript:", text) and result.name:
            result.project_type = "cli"
            result.entry_points = [EntryPoint(result.name, "escript")]
            result.usage_commands = ["mix escript.build", f"./{result.name} --help"]
        elif phoenix:
            result.project_type = "web"
            result.usage_commands = ["mix phx.server"]
        elif re.search(r"\bmod:\s*\{", text):
            result.project_type = "application"
            result.usage_commands = ["mix run --no-halt"]
        else:
            result.project_type = "library"
        return result
