import re
from pathlib import Path

import pytest

from readmeforge.analyzer import analyze
from readmeforge.models import Dependency, ProjectInfo, Script
from readmeforge.renderer import LANGUAGES, TEMPLATES, load_strings, make_badges, render

FIXTURES = Path(__file__).parent / "fixtures"
PROJECTS = sorted(p.name for p in FIXTURES.iterdir() if p.name != "unrecognized")


def bare(**overrides) -> ProjectInfo:
    base = {"path": Path("/tmp/x"), "name": "bare", "language": "Python"}
    return ProjectInfo(**{**base, **overrides})


@pytest.mark.parametrize("project", PROJECTS)
@pytest.mark.parametrize("template", TEMPLATES)
@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_fixture_renders_cleanly(project, template, lang):
    markdown = render(analyze(FIXTURES / project), template, lang)
    assert "\n# " in "\n" + markdown, "missing title"
    assert markdown.endswith("\n") and not markdown.endswith("\n\n")
    assert "\n\n\n" not in markdown
    assert not re.search(r"{{|{%|}}|%}", markdown), "unrendered template syntax"


@pytest.mark.parametrize("lang", [lang for lang in LANGUAGES if lang != "en"])
def test_translations_have_the_same_keys(lang):
    en, other = load_strings("en"), load_strings(lang)
    assert {k: set(v) for k, v in en.items()} == {k: set(v) for k, v in other.items()}


@pytest.mark.parametrize(
    ("lang", "headings"),
    [
        ("es", ("## Características", "## Instalación", "## Uso", "## Licencia")),
        ("de", ("## Funktionen", "## Installation", "## Verwendung", "## Lizenz")),
    ],
)
def test_spanish_and_german_output(lang, headings):
    markdown = render(analyze(FIXTURES / "python_pep621"), "standard", lang)
    for heading in headings:
        assert heading in markdown
    assert "## Features" not in markdown


@pytest.mark.parametrize("lang", ["es", "de"])
def test_update_detects_the_new_languages(lang):
    from readmeforge.updater import detect_language

    markdown = render(analyze(FIXTURES / "python_pep621"), "standard", lang, markers=False)
    assert detect_language(markdown) == lang


def test_french_output():
    markdown = render(analyze(FIXTURES / "python_pep621"), "standard", "fr")
    for heading in ("## Fonctionnalités", "## Installation", "## Utilisation", "## Licence"):
        assert heading in markdown
    assert "Les contributions sont les bienvenues" in markdown
    assert "## Features" not in markdown


def test_minimal_is_shorter_than_standard_than_detailed():
    info = analyze(FIXTURES / "python_pep621")
    sizes = [len(render(info, t)) for t in ("minimal", "standard", "detailed")]
    assert sizes == sorted(sizes) and len(set(sizes)) == 3


def test_missing_information_becomes_todo_comments():
    markdown = render(bare(), "standard")
    assert "<!-- TODO: describe what this project does" in markdown
    assert "<!-- TODO: list the main features" in markdown
    assert "<!-- TODO: show a short example" in markdown
    assert "<!-- TODO: add a LICENSE file" in markdown


def test_description_replaces_todo():
    markdown = render(bare(description="Does things."), "minimal")
    assert "Does things." in markdown and "TODO: describe" not in markdown


def test_installation_uses_detected_commands_and_clone_url():
    info = bare(
        repository="https://github.com/jane/tool",
        install_commands=["npm install"],
        language_version="Node.js >=18",
    )
    markdown = render(info, "standard")
    assert "git clone https://github.com/jane/tool.git\ncd tool\nnpm install" in markdown
    assert "Requires Node.js >=18." in markdown


def test_contributing_links_existing_guide():
    markdown = render(bare(existing_files=["CONTRIBUTING.md"]), "standard")
    assert "[CONTRIBUTING.md](CONTRIBUTING.md)" in markdown
    assert "CONTRIBUTING.md" not in render(bare(), "standard")


def test_license_section_links_the_file():
    markdown = render(bare(license="MIT", license_file="LICENSE"), "standard")
    assert "licensed under the MIT license. See the [LICENSE](LICENSE) file" in markdown


def test_tables_escape_pipes_and_backticks():
    info = bare(
        scripts=[Script("lint", "ruff check . | tee out `x`")],
        dependencies=[Dependency("a|b", ">=1")],
        test_commands=["pytest"],
    )
    markdown = render(info, "detailed")
    assert "ruff check . \\| tee out 'x'" in markdown
    assert "| a\\|b | >=1 |" in markdown


def test_long_dependency_lists_are_truncated():
    deps = [Dependency(f"pkg{i}") for i in range(45)]
    markdown = render(bare(dependencies=deps), "detailed")
    assert "pkg29" in markdown and "pkg30" not in markdown
    assert "…and 15 more" in markdown


def test_toc_matches_headings():
    markdown = render(analyze(FIXTURES / "node_cli"), "detailed")
    toc = re.findall(r"- \[(.+?)\]\(#(.+?)\)", markdown)
    headings = re.findall(r"^## (.+)$", markdown, re.MULTILINE)
    for title, anchor in toc:
        assert title in headings
        assert anchor == title.lower().replace(" ", "-")


def test_badges():
    info = bare(license="Apache-2.0", license_file="LICENSE", version="1.0.0-beta_1", language="Go")
    badges = make_badges(info)
    assert badges[0].startswith(
        "[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)"
    )
    assert "Go-00ADD8?logo=go" in badges[1]
    assert "version-1.0.0--beta__1-green" in badges[2]
    assert make_badges(bare(language="")) == []


def test_unknown_template_or_language():
    with pytest.raises(ValueError, match="Unknown template"):
        render(bare(), "fancy")
    with pytest.raises(ValueError, match="Unsupported language"):
        render(bare(), "standard", "xx")


def test_templates_are_packaged_in_the_wheel_layout():
    from readmeforge.renderer import _TEMPLATE_DIR

    for name in TEMPLATES:
        assert (_TEMPLATE_DIR / f"{name}.md.j2").is_file()
    for lang in LANGUAGES:
        assert (_TEMPLATE_DIR / "i18n" / f"{lang}.toml").is_file()


def test_custom_template_is_sandboxed(tmp_path):
    template = tmp_path / "evil.md.j2"
    template.write_text("{{ p.__class__.__mro__[1].__subclasses__() }}")
    with pytest.raises(ValueError, match="Problem in template"):
        render(bare(), str(template))


def test_custom_template_syntax_error(tmp_path):
    template = tmp_path / "bad.md.j2"
    template.write_text("{% if %}")
    with pytest.raises(ValueError, match=r"Problem in template bad\.md\.j2"):
        render(bare(), str(template))


def test_markers_wrap_only_sections_built_from_detected_facts():
    markdown = render(analyze(FIXTURES / "python_pep621"), "standard", "en")
    starts = re.findall(r"<!-- readmeforge:start (\w+)", markdown)
    ends = re.findall(r"<!-- readmeforge:end (\w+) -->", markdown)
    assert (
        starts == ends == ["header", "description", "installation", "usage", "structure", "license"]
    )
    assert "<!-- readmeforge:start header template=standard lang=en -->" in markdown
    # sections people are expected to edit by hand are never marked
    assert "readmeforge:start features" not in markdown
    assert "readmeforge:start contributing" not in markdown


def test_todo_placeholders_are_never_inside_markers():
    markdown = render(bare(), "standard")
    assert "readmeforge:start description" not in markdown  # no description detected
    assert "readmeforge:start usage" not in markdown  # no usage commands detected


def test_blank_line_around_markers():
    markdown = render(analyze(FIXTURES / "node_cli"), "detailed")
    assert "\n\n<!-- readmeforge:end" in markdown
    assert re.search(r"<!-- readmeforge:end \w+ -->\n\n", markdown)


def test_markers_can_be_turned_off():
    markdown = render(analyze(FIXTURES / "node_cli"), "detailed", markers=False)
    assert "readmeforge" not in markdown
