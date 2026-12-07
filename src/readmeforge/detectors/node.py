"""Node.js projects: package.json (JavaScript or TypeScript)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import load_json
from readmeforge.models import Dependency, DetectionResult, EntryPoint, Script
from readmeforge.textutils import join_people, normalize_repo_url

_LOCKFILES = (
    ("pnpm-lock.yaml", "pnpm"),
    ("yarn.lock", "yarn"),
    ("bun.lockb", "bun"),
    ("bun.lock", "bun"),
    ("package-lock.json", "npm"),
)
_WEB_PACKAGES = {
    "react", "vue", "next", "nuxt", "svelte", "@angular/core", "astro",
    "express", "fastify", "koa", "hono", "@nestjs/core",
}  # fmt: skip
_USAGE_SCRIPTS = ("start", "dev", "serve", "build")


@register
class NodeDetector(Detector):
    ecosystem = "node"
    language = "JavaScript"
    markers = ("package.json",)
    extensions = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx")

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        result.manifest_files.append("package.json")
        try:
            data = load_json(root / "package.json")
        except ParseError as exc:
            result.warnings.append(str(exc))
            data = {}

        self._metadata(data, result)
        self._dependencies(data, result)
        manager = self._package_manager(root, data)
        self._commands(data, result, manager)

        names = {d.name for d in result.dependencies}
        if (root / "tsconfig.json").is_file() or "typescript" in names:
            result.language = "TypeScript"
        return result

    def _metadata(self, data: dict[str, Any], r: DetectionResult) -> None:
        r.name = _text(data.get("name"))
        r.description = _text(data.get("description"))
        r.version = _text(data.get("version"))
        r.keywords = [k for k in data.get("keywords", []) if isinstance(k, str)]

        license_ = data.get("license")
        if isinstance(license_, dict):
            license_ = license_.get("type")
        r.license = _text(license_)

        author = data.get("author")
        people = [author.get("name", "") if isinstance(author, dict) else str(author or "")]
        r.author = join_people(people)

        repo = data.get("repository")
        r.repository = normalize_repo_url(repo.get("url") if isinstance(repo, dict) else repo)

        node = (
            data.get("engines", {}).get("node") if isinstance(data.get("engines"), dict) else None
        )
        if isinstance(node, str):
            r.language_version = f"Node.js {node}"

    def _dependencies(self, data: dict[str, Any], r: DetectionResult) -> None:
        for key, dev in (("dependencies", False), ("devDependencies", True)):
            section = data.get(key)
            if isinstance(section, dict):
                r.dependencies += [Dependency(n, _text(v), dev=dev) for n, v in section.items()]

    @staticmethod
    def _package_manager(root: Path, data: dict[str, Any]) -> str:
        declared = data.get("packageManager")
        if isinstance(declared, str) and declared.split("@")[0] in {"npm", "pnpm", "yarn", "bun"}:
            return declared.split("@")[0]
        for lockfile, manager in _LOCKFILES:
            if (root / lockfile).is_file():
                return manager
        return "npm"

    def _commands(self, data: dict[str, Any], r: DetectionResult, manager: str) -> None:
        scripts = data.get("scripts") if isinstance(data.get("scripts"), dict) else {}
        r.scripts = [Script(n, str(c)) for n, c in scripts.items()]
        r.install_commands = [f"{manager} install"]

        bins = data.get("bin")
        if isinstance(bins, str):
            bins = {r.name or "cli": bins}
        if isinstance(bins, dict):
            r.entry_points = [EntryPoint(str(n), str(t)) for n, t in bins.items()]

        names = {d.name for d in r.dependencies if not d.dev}
        if r.entry_points:
            r.project_type = "cli"
            r.usage_commands = [f"node {ep.target} --help" for ep in r.entry_points[:3]]
        else:
            r.project_type = "web" if names & _WEB_PACKAGES else "application"
            r.usage_commands = [_run(manager, name) for name in _USAGE_SCRIPTS if name in scripts][
                :3
            ]
            if not r.usage_commands and data.get("main") and "start" not in scripts:
                r.project_type = "library"

        test = scripts.get("test")
        if isinstance(test, str) and "no test specified" not in test:
            r.test_commands = [_run(manager, "test")]


def _run(manager: str, script: str) -> str:
    if manager == "npm":
        return f"npm {script}" if script in {"start", "test"} else f"npm run {script}"
    if manager == "yarn":
        return f"yarn {script}"
    return f"{manager} run {script}"


def _text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None
