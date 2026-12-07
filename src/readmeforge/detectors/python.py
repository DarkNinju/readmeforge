"""Python projects: pyproject.toml (PEP 621, Poetry), setup.cfg, setup.py, Pipfile."""

from __future__ import annotations

import configparser
import re
from pathlib import Path
from typing import Any

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import load_toml, read_text
from readmeforge.models import Dependency, DetectionResult, EntryPoint
from readmeforge.textutils import join_people, normalize_repo_url

_REQ_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*([^;]*)")
_DEV_GROUPS = {"dev", "test", "tests", "testing", "lint", "docs", "typing", "ci"}
_WEB_FRAMEWORKS = {"django", "flask", "fastapi", "starlette", "aiohttp", "tornado", "sanic"}
_URL_KEYS = ("repository", "source", "source code", "code", "github", "homepage")


def parse_requirement(spec: str, dev: bool = False) -> Dependency | None:
    """'requests[socks]>=2.0 ; python_version>"3"' -> Dependency('requests', '>=2.0')."""
    match = _REQ_NAME.match(spec)
    if not match:
        return None
    version = match.group(2).strip().strip("()") or None
    return Dependency(name=match.group(1), version=version, dev=dev)


@register
class PythonDetector(Detector):
    ecosystem = "python"
    language = "Python"
    markers = ("pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "requirements.txt")
    extensions = (".py",)

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        installer = "pip"

        steps = (
            ("pyproject.toml", self._from_pyproject),
            ("setup.cfg", self._from_setup_cfg),
            ("setup.py", self._from_setup_py),
            ("Pipfile", self._from_pipfile),
        )
        for filename, reader in steps:
            path = root / filename
            if not path.is_file():
                continue
            result.manifest_files.append(filename)
            try:
                found = reader(path, result)
            except ParseError as exc:
                result.warnings.append(str(exc))
                continue
            installer = found or installer

        for filename, dev in (
            ("requirements.txt", False),
            ("requirements-dev.txt", True),
            ("dev-requirements.txt", True),
        ):
            path = root / filename
            if path.is_file():
                result.manifest_files.append(filename)
                self._from_requirements(path, result, dev)

        if (root / "uv.lock").is_file():
            installer = "uv"
        elif (root / "poetry.lock").is_file():
            installer = "poetry"

        self._fill_commands(root, result, installer)
        return result

    # --- readers -----------------------------------------------------------------

    def _from_pyproject(self, path: Path, result: DetectionResult) -> str | None:
        data = load_toml(path)
        installer: str | None = None
        project = data.get("project")
        poetry = data.get("tool", {}).get("poetry")
        backend = data.get("build-system", {}).get("build-backend", "")

        if isinstance(project, dict):
            self._pep621(project, data, result)
        if isinstance(poetry, dict):
            self._poetry(poetry, result)
            installer = "poetry"
        elif "poetry" in backend:
            installer = "poetry"
        if _version_missing(result):
            result.version = self._hatch_version(path.parent, data)
        if "pytest" in data.get("tool", {}):
            result.test_commands = ["pytest"]
        return installer

    @staticmethod
    def _hatch_version(root: Path, data: dict[str, Any]) -> str | None:
        """`dynamic = ["version"]` with hatch: read `__version__ = "x"` from the declared file."""
        relative = data.get("tool", {}).get("hatch", {}).get("version", {}).get("path")
        if not isinstance(relative, str):
            return None
        try:
            text = read_text(root / relative)
        except ParseError:
            return None
        match = re.search(r"""^__version__\s*=\s*['"]([^'"]+)['"]""", text, re.MULTILINE)
        return match.group(1) if match else None

    def _pep621(self, project: dict[str, Any], data: dict[str, Any], r: DetectionResult) -> None:
        r.name = r.name or project.get("name")
        r.description = r.description or project.get("description")
        if "version" not in project.get("dynamic", []):
            r.version = r.version or project.get("version")
        if requires := project.get("requires-python"):
            r.language_version = r.language_version or f"Python {requires}"
        r.keywords += [k for k in project.get("keywords", []) if isinstance(k, str)]

        authors = [a.get("name", "") for a in project.get("authors", []) if isinstance(a, dict)]
        r.author = r.author or join_people(authors)

        lic = project.get("license")
        if isinstance(lic, dict):
            lic = lic.get("text")
        if isinstance(lic, str) and len(lic) < 60:  # a short id, not a pasted license text
            r.license = r.license or lic.strip()

        urls = {str(k).lower(): v for k, v in project.get("urls", {}).items()}
        for key in _URL_KEYS:
            if key in urls and not r.repository:
                r.repository = normalize_repo_url(urls[key])

        for spec in project.get("dependencies", []):
            if (dep := parse_requirement(spec)) is not None:
                r.dependencies.append(dep)
        for group, specs in project.get("optional-dependencies", {}).items():
            if group.lower() in _DEV_GROUPS:
                r.dependencies += self._dev_deps(specs)
        for specs in data.get("dependency-groups", {}).values():  # PEP 735
            r.dependencies += self._dev_deps(s for s in specs if isinstance(s, str))

        for name, target in project.get("scripts", {}).items():
            r.entry_points.append(EntryPoint(name=name, target=str(target)))

    def _poetry(self, poetry: dict[str, Any], r: DetectionResult) -> None:
        r.name = r.name or poetry.get("name")
        r.description = r.description or poetry.get("description")
        r.version = r.version or poetry.get("version")
        r.license = r.license or poetry.get("license")
        r.author = r.author or join_people([str(a) for a in poetry.get("authors", [])])
        r.repository = r.repository or normalize_repo_url(
            poetry.get("repository") or poetry.get("homepage")
        )
        r.keywords += [k for k in poetry.get("keywords", []) if isinstance(k, str)]

        for name, spec in poetry.get("dependencies", {}).items():
            if name.lower() == "python":
                if version := _spec_version(spec):
                    r.language_version = r.language_version or f"Python {version}"
            else:
                r.dependencies.append(Dependency(name, _spec_version(spec)))
        groups = {"dev": poetry.get("dev-dependencies", {})}
        for group, content in poetry.get("group", {}).items():
            groups[group] = content.get("dependencies", {})
        for deps in groups.values():
            for name, spec in deps.items():
                r.dependencies.append(Dependency(name, _spec_version(spec), dev=True))
        for name, target in poetry.get("scripts", {}).items():
            r.entry_points.append(EntryPoint(name=name, target=str(target)))

    def _from_setup_cfg(self, path: Path, r: DetectionResult) -> str | None:
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(read_text(path))
        except configparser.Error as exc:
            raise ParseError(f"Invalid setup.cfg: {exc}") from exc
        meta = parser["metadata"] if parser.has_section("metadata") else {}
        r.name = r.name or meta.get("name")
        r.version = r.version or meta.get("version")
        r.description = r.description or meta.get("description")
        r.author = r.author or join_people([meta.get("author", "")])
        r.license = r.license or meta.get("license")
        r.repository = r.repository or normalize_repo_url(meta.get("url"))
        if parser.has_option("options", "install_requires"):
            for line in parser.get("options", "install_requires").splitlines():
                if line.strip() and (dep := parse_requirement(line)) is not None:
                    r.dependencies.append(dep)
        if parser.has_option("options.entry_points", "console_scripts"):
            for line in parser.get("options.entry_points", "console_scripts").splitlines():
                name, _, target = line.partition("=")
                if name.strip():
                    r.entry_points.append(EntryPoint(name.strip(), target.strip()))
        return None

    def _from_setup_py(self, path: Path, r: DetectionResult) -> str | None:
        """setup.py is code: only read plain `key="value"` literals, never execute it."""
        text = read_text(path)

        def literal(key: str) -> str | None:
            match = re.search(rf"\b{key}\s*=\s*['\"]([^'\"]+)['\"]", text)
            return match.group(1) if match else None

        r.name = r.name or literal("name")
        r.version = r.version or literal("version")
        r.description = r.description or literal("description")
        r.license = r.license or literal("license")
        r.author = r.author or join_people([literal("author") or ""])
        r.repository = r.repository or normalize_repo_url(literal("url"))
        return None

    def _from_pipfile(self, path: Path, r: DetectionResult) -> str | None:
        data = load_toml(path)
        for section, dev in (("packages", False), ("dev-packages", True)):
            for name, spec in data.get(section, {}).items():
                r.dependencies.append(Dependency(name, _spec_version(spec), dev=dev))
        py = data.get("requires", {}).get("python_version")
        if py:
            r.language_version = r.language_version or f"Python >={py}"
        return "pipenv"

    def _from_requirements(self, path: Path, r: DetectionResult, dev: bool) -> None:
        try:
            lines = read_text(path).splitlines()
        except ParseError as exc:
            r.warnings.append(str(exc))
            return
        for line in lines:
            line = line.split(" #")[0].strip()
            if not line or line.startswith(("#", "-")) or "://" in line:
                continue
            if (dep := parse_requirement(line, dev=dev)) is not None:
                r.dependencies.append(dep)

    @staticmethod
    def _dev_deps(specs: Any) -> list[Dependency]:
        found = (parse_requirement(spec, dev=True) for spec in specs)
        return [dep for dep in found if dep is not None]

    # --- derived data ------------------------------------------------------------

    def _fill_commands(self, root: Path, r: DetectionResult, installer: str) -> None:
        has_pyproject = "pyproject.toml" in r.manifest_files or "setup.py" in r.manifest_files
        has_cli = bool(r.entry_points)

        if installer == "poetry":
            r.install_commands = ["poetry install"]
        elif installer == "uv":
            r.install_commands = ["uv sync"]
        elif installer == "pipenv":
            r.install_commands = ["pipenv install"]
        elif has_pyproject or "setup.cfg" in r.manifest_files:
            r.install_commands = ["pipx install ." if has_cli else "pip install ."]
        else:
            r.install_commands = ["pip install -r requirements.txt"]

        names = {d.name.lower() for d in r.dependencies}
        if has_cli:
            r.project_type = "cli"
            r.usage_commands = [f"{ep.name} --help" for ep in r.entry_points[:3]]
        else:
            module = self._runnable_module(root)
            if (root / "manage.py").is_file():
                r.project_type = "web"
                r.usage_commands = ["python manage.py runserver"]
            elif module:
                r.project_type = "web" if names & _WEB_FRAMEWORKS else "application"
                r.usage_commands = [module]
            else:
                r.project_type = "library"

        if not r.test_commands and (
            "pytest" in names or (root / "tests").is_dir() or (root / "test").is_dir()
        ):
            r.test_commands = ["pytest"]

    @staticmethod
    def _runnable_module(root: Path) -> str | None:
        for pattern in ("*/__main__.py", "src/*/__main__.py"):
            for match in sorted(root.glob(pattern)):
                return f"python -m {match.parent.name}"
        for script in ("main.py", "app.py", "run.py", "bot.py"):
            if (root / script).is_file():
                return f"python {script}"
        return None


def _version_missing(result: DetectionResult) -> bool:
    return result.version is None


def _spec_version(spec: Any) -> str | None:
    """Poetry/Pipfile spec: a string, or a table with a `version` key."""
    if isinstance(spec, dict):
        spec = spec.get("version")
    if not isinstance(spec, str) or spec in ("", "*"):
        return None
    return spec
