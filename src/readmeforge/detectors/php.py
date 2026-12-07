"""PHP projects: composer.json."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import load_json
from readmeforge.models import Dependency, DetectionResult, EntryPoint, Script
from readmeforge.textutils import join_people, normalize_repo_url

_WEB_PACKAGES = ("laravel/framework", "symfony/framework-bundle", "slim/slim", "cakephp/cakephp")


@register
class PhpDetector(Detector):
    ecosystem = "php"
    language = "PHP"
    markers = ("composer.json",)
    extensions = (".php",)

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        result.manifest_files.append("composer.json")
        try:
            data = load_json(root / "composer.json")
        except ParseError as exc:
            result.warnings.append(str(exc))
            return result

        name = data.get("name")
        result.name = name.rsplit("/", 1)[-1] if isinstance(name, str) and name else None
        result.description = data.get("description") or None
        result.version = data.get("version") if isinstance(data.get("version"), str) else None
        result.keywords = [k for k in data.get("keywords", []) if isinstance(k, str)]
        result.license = self._license(data.get("license"))
        authors = [a.get("name", "") for a in data.get("authors", []) if isinstance(a, dict)]
        result.author = join_people(authors)
        support = data.get("support")
        if isinstance(support, dict):
            result.repository = normalize_repo_url(support.get("source"))

        require = data.get("require") if isinstance(data.get("require"), dict) else {}
        if isinstance(php := require.get("php"), str):
            result.language_version = f"PHP {php}"
        for section, dev in (("require", False), ("require-dev", True)):
            packages = data.get(section) if isinstance(data.get(section), dict) else {}
            result.dependencies += [
                Dependency(pkg, version if isinstance(version, str) else None, dev=dev)
                for pkg, version in packages.items()
                if pkg != "php" and not pkg.startswith("ext-")
            ]

        scripts = data.get("scripts") if isinstance(data.get("scripts"), dict) else {}
        result.scripts = [Script(n, self._command(c)) for n, c in scripts.items()]
        bins = data.get("bin") if isinstance(data.get("bin"), list) else []
        result.entry_points = [EntryPoint(Path(str(b)).name, str(b)) for b in bins]
        self._commands(root, data, result, scripts)
        return result

    @staticmethod
    def _license(value: Any) -> str | None:
        if isinstance(value, str):
            return value or None
        if isinstance(value, list):
            return " OR ".join(str(v) for v in value) or None
        return None

    @staticmethod
    def _command(value: Any) -> str:
        return " && ".join(str(v) for v in value) if isinstance(value, list) else str(value)

    @staticmethod
    def _commands(root: Path, data: dict[str, Any], r: DetectionResult, scripts: dict) -> None:
        names = {d.name for d in r.dependencies}
        r.install_commands = ["composer install"]
        if (root / "artisan").is_file():
            r.project_type = "web"
            r.usage_commands = ["php artisan serve"]
        elif r.entry_points:
            r.project_type = "cli"
            r.usage_commands = [f"php {ep.target}" for ep in r.entry_points[:3]]
        elif any(pkg in names for pkg in _WEB_PACKAGES):
            r.project_type = "web"
            r.usage_commands = [f"composer {n}" for n in ("start", "serve") if n in scripts][:1]
        else:
            r.project_type = (
                "library" if data.get("type", "library") == "library" else "application"
            )

        if "test" in scripts:
            r.test_commands = ["composer test"]
        elif "phpunit/phpunit" in names:
            r.test_commands = ["vendor/bin/phpunit"]
