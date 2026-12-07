"""Turn a ProjectInfo into Markdown with Jinja2 templates."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

from jinja2 import ChoiceLoader, FileSystemLoader, StrictUndefined, TemplateError
from jinja2.sandbox import SandboxedEnvironment

from readmeforge.fileutils import load_toml
from readmeforge.models import ProjectInfo

TEMPLATES = ("minimal", "standard", "detailed")
LANGUAGES = ("en", "fr", "es", "de")
_TEMPLATE_DIR = Path(__file__).parent / "templates"

# language -> (badge colour, shields.io logo, logo colour)
_LANGUAGE_BADGES = {
    "Python": ("3776AB", "python", "white"),
    "JavaScript": ("F7DF1E", "javascript", "black"),
    "TypeScript": ("3178C6", "typescript", "white"),
    "Rust": ("000000", "rust", "white"),
    "Go": ("00ADD8", "go", "white"),
    "Java": ("ED8B00", "openjdk", "white"),
}


def _shields(text: str) -> str:
    """Escape a text for a shields.io static badge path."""
    return quote(text.replace("-", "--").replace("_", "__").replace(" ", "_"), safe="_")


def _anchor(title: str) -> str:
    """GitHub-style heading anchor."""
    slug = re.sub(r"[^\w\- ]", "", title.lower()).strip().replace(" ", "-")
    return slug


def _cell(value: Any) -> str:
    """Make a value safe inside a Markdown table cell."""
    return str(value).replace("|", "\\|").replace("\n", " ").replace("`", "'")


_REPO = re.compile(
    r"^https?://(github\.com|gitlab\.com)/([\w.-]+/[\w.-]+?)(?:\.git)?/?$", re.IGNORECASE
)


def _ci_badges(info: ProjectInfo) -> list[str]:
    """Status badges for CI setups hosted on GitHub or GitLab (needs the repository URL)."""
    match = _REPO.match(info.repository or "")
    if not match:
        return []
    host, slug = match.group(1).lower(), match.group(2)
    badges: list[str] = []
    for system in info.ci:
        if host == "github.com" and system.provider == "GitHub Actions":
            for file, title in system.workflows:
                url = f"https://github.com/{slug}/actions/workflows/{quote(file)}"
                badges.append(f"[![{title}]({url}/badge.svg)]({url})")
        elif host == "gitlab.com" and system.provider == "GitLab CI":
            base = f"https://gitlab.com/{slug}"
            badges.append(f"[![pipeline]({base}/badges/HEAD/pipeline.svg)]({base}/-/pipelines)")
    return badges


def make_badges(info: ProjectInfo) -> list[str]:
    """CI, license, language and version badges as Markdown. Nothing is fetched here."""
    badges: list[str] = _ci_badges(info)
    if info.license:
        image = f"![License: {info.license}](https://img.shields.io/badge/License-{_shields(info.license)}-blue.svg)"
        badges.append(f"[{image}]({info.license_file})" if info.license_file else image)
    if info.language in _LANGUAGE_BADGES:
        color, logo, logo_color = _LANGUAGE_BADGES[info.language]
        badges.append(
            f"![{info.language}](https://img.shields.io/badge/{_shields(info.language)}-{color}"
            f"?logo={logo}&logoColor={logo_color})"
        )
    elif info.language:
        badges.append(
            f"![{info.language}](https://img.shields.io/badge/{_shields(info.language)}-blue)"
        )
    if info.version:
        badges.append(
            f"![Version](https://img.shields.io/badge/version-{_shields(info.version)}-green)"
        )
    return badges


def load_strings(lang: str) -> dict[str, Any]:
    if lang not in LANGUAGES:
        raise ValueError(f"Unsupported language '{lang}' (choose from: {', '.join(LANGUAGES)})")
    return load_toml(_TEMPLATE_DIR / "i18n" / f"{lang}.toml")


def _environment(extra_dir: Path | None = None) -> SandboxedEnvironment:
    """Sandboxed, so a template downloaded from somewhere cannot run arbitrary code."""
    folders = [FileSystemLoader(str(_TEMPLATE_DIR))]
    if extra_dir is not None:  # a custom template may {% include %} its own neighbours...
        folders.insert(0, FileSystemLoader(str(extra_dir)))  # ...or the built-in sections
    env = SandboxedEnvironment(
        loader=ChoiceLoader(folders),
        autoescape=False,  # Markdown, not HTML
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=StrictUndefined,
    )
    env.filters["anchor"] = _anchor
    env.filters["cell"] = _cell
    return env


def _repo_dir(info: ProjectInfo) -> str:
    if info.repository:
        return info.repository.rstrip("/").rsplit("/", 1)[-1]
    return info.name


def render(
    info: ProjectInfo, template: str = "standard", lang: str = "en", markers: bool = True
) -> str:
    """Render the README for `info`.

    `template` is a built-in name or the path of your own Jinja2 file. With `markers`, the
    sections that come from detected facts are wrapped in invisible HTML comments so that
    `readmeforge update` can refresh them later without touching the rest. Raises ValueError for an
    unknown template or language, or when a custom template is broken.
    """
    custom: Path | None = None
    if template not in TEMPLATES:
        custom = Path(template).expanduser()
        if not custom.is_file():
            raise ValueError(
                f"Unknown template '{template}' "
                f"(choose from: {', '.join(TEMPLATES)}, or give the path of a Jinja2 file)"
            )
    strings = load_strings(lang)

    groups = [
        (strings["text"]["runtime_deps"], info.runtime_dependencies),
        (strings["text"]["dev_deps"], info.dev_dependencies),
    ]
    toc = ["features"]
    if info.packages:
        toc.append("packages")
    if info.language_version or info.install_commands:
        toc.append("requirements")
    toc += ["installation", "usage"]
    if info.env_vars:
        toc.append("configuration")
    if info.docker:
        toc.append("docker")
    if info.scripts:
        toc.append("scripts")
    if info.test_commands:
        toc.append("testing")
    dependency_groups = [(title, deps) for title, deps in groups if deps]
    if dependency_groups:
        toc.append("dependencies")
    toc += ["structure", "contributing", "license"]

    name = custom.name if custom else f"{template}.md.j2"
    context = {
        "p": info,
        "t": strings,
        "lang": lang,
        "badges": make_badges(info),
        "repo_dir": _repo_dir(info),
        "show_requires": template != "detailed",
        "dependency_groups": dependency_groups,
        "toc": toc,
        "markers": markers,
        "meta": f" template={'custom' if custom else template} lang={lang}",
    }
    try:
        env = _environment(custom.parent if custom else None)
        text = env.get_template(name).render(**context)
    except (TemplateError, UnicodeDecodeError) as exc:
        raise ValueError(f"Problem in template {name}: {exc}") from exc
    return _tidy(text)


def _tidy(markdown: str) -> str:
    """One blank line between blocks, exactly one newline at the end."""
    return re.sub(r"\n{3,}", "\n\n", markdown).strip() + "\n"


if __name__ == "__main__":  # pragma: no cover - handy for manual checks
    from readmeforge.analyzer import analyze

    sys.stdout.write(render(analyze(sys.argv[1] if len(sys.argv) > 1 else ".")))
