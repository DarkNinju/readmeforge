"""Ruby projects: Gemfile and *.gemspec."""

from __future__ import annotations

import re
from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import read_text
from readmeforge.models import Dependency, DetectionResult, EntryPoint
from readmeforge.textutils import join_people, normalize_repo_url

_GEM = re.compile(r"""^\s*gem\s+['"]([^'"]+)['"](?:\s*,\s*['"]([^'"]+)['"])?""")
_GROUP = re.compile(r"^\s*group\s+(.*?)\s+do\b")
_DEV_GROUPS = (":development", ":test")


@register
class RubyDetector(Detector):
    ecosystem = "ruby"
    language = "Ruby"
    markers = ("Gemfile",)
    extensions = (".rb",)

    def matches(self, root: Path) -> bool:
        return super().matches(root) or any(root.glob("*.gemspec"))

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        if (root / "Gemfile").is_file():
            result.manifest_files.append("Gemfile")
            self._gemfile(root / "Gemfile", result)
        for gemspec in sorted(root.glob("*.gemspec"))[:1]:
            result.manifest_files.append(gemspec.name)
            self._gemspec(gemspec, result)
        self._version_file(root, result)
        self._commands(root, result)
        return result

    def _gemfile(self, path: Path, r: DetectionResult) -> None:
        try:
            lines = read_text(path).splitlines()
        except ParseError as exc:
            r.warnings.append(str(exc))
            return
        stack: list[bool] = []  # one entry per open `do` block: is it a dev/test group?
        for line in lines:
            code = line.split("#")[0]
            if group := _GROUP.match(code):
                stack.append(any(g in group.group(1) for g in _DEV_GROUPS))
            elif re.search(r"\bdo\s*(\|.*\|)?\s*$", code):
                stack.append(False)
            elif re.match(r"^\s*end\b", code):
                if stack:
                    stack.pop()
            elif gem := _GEM.match(code):
                inline_dev = "group:" in code and any(g in code for g in _DEV_GROUPS)
                r.dependencies.append(
                    Dependency(gem.group(1), gem.group(2), dev=any(stack) or inline_dev)
                )
            elif ruby := re.match(r"""^\s*ruby\s+['"]([^'"]+)['"]""", code):
                r.language_version = f"Ruby {ruby.group(1)}"

    def _gemspec(self, path: Path, r: DetectionResult) -> None:
        try:
            text = read_text(path)
        except ParseError as exc:
            r.warnings.append(str(exc))
            return

        def literal(attribute: str) -> str | None:
            match = re.search(rf"""\.{attribute}\s*=\s*['"]([^'"]+)['"]""", text)
            return match.group(1) if match else None

        r.name = literal("name") or path.stem
        r.version = literal("version")
        r.description = literal("summary") or literal("description")
        r.license = literal("license")
        r.repository = normalize_repo_url(literal("homepage"))
        authors = re.search(r"\.authors?\s*=\s*\[?([^\]\n]+)", text)
        if authors:
            r.author = join_people(re.findall(r"""['"]([^'"]+)['"]""", authors.group(1)))
        if required := re.search(r"""required_ruby_version\s*=\s*['"]([^'"]+)['"]""", text):
            r.language_version = f"Ruby {required.group(1)}"
        for match in re.finditer(
            r"""\.add_(development_)?dependency\s*\(?\s*['"]([^'"]+)['"](?:\s*,\s*['"]([^'"]+)['"])?""",
            text,
        ):
            r.dependencies.append(Dependency(match.group(2), match.group(3), bool(match.group(1))))

    @staticmethod
    def _version_file(root: Path, r: DetectionResult) -> None:
        if r.version:
            return
        for path in sorted(root.glob("lib/**/version.rb"))[:1]:
            try:
                match = re.search(r"""VERSION\s*=\s*['"]([^'"]+)['"]""", read_text(path))
            except ParseError:
                return
            r.version = match.group(1) if match else None

    @staticmethod
    def _commands(root: Path, r: DetectionResult) -> None:
        names = {d.name for d in r.dependencies}
        r.install_commands = ["bundle install"]
        executables = [p for folder in ("exe", "bin") for p in sorted((root / folder).glob("*"))]
        executables = [p for p in executables if p.is_file() and p.name not in {"setup", "console"}]

        if "rails" in names or (root / "bin" / "rails").is_file():
            r.project_type = "web"
            r.usage_commands = ["bin/rails server"]
        elif (root / "config.ru").is_file():
            r.project_type = "web"
            r.usage_commands = ["bundle exec rackup"]
        elif executables:
            r.project_type = "cli"
            r.entry_points = [EntryPoint(p.name, f"{p.parent.name}/{p.name}") for p in executables]
            r.usage_commands = [f"bundle exec {ep.name} --help" for ep in r.entry_points[:3]]
        else:
            r.project_type = "library" if any(root.glob("*.gemspec")) else "application"

        if (root / "spec").is_dir() or "rspec" in names:
            r.test_commands = ["bundle exec rspec"]
        elif (root / "Rakefile").is_file() or (root / "test").is_dir():
            r.test_commands = ["bundle exec rake test"]
