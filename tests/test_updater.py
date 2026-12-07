from pathlib import Path

from readmeforge.analyzer import analyze
from readmeforge.models import ProjectInfo
from readmeforge.renderer import render
from readmeforge.updater import detect_language, find_blocks, read_meta, update_readme

FIXTURES = Path(__file__).parent / "fixtures"


def project(**overrides) -> ProjectInfo:
    base = {
        "path": Path("/tmp/x"),
        "name": "demo",
        "language": "Python",
        "description": "First description.",
        "version": "1.0.0",
        "install_commands": ["pip install ."],
        "usage_commands": ["demo --help"],
        "license": "MIT",
        "license_file": "LICENSE",
        "tree": "demo/\n└── main.py",
    }
    return ProjectInfo(**{**base, **overrides})


def statuses(result):
    return {c.key: c.status for c in result.changes}


def test_fresh_readme_is_already_up_to_date():
    generated = render(project())
    result = update_readme(generated, generated)
    assert not result.changed and result.text == generated
    assert set(statuses(result).values()) == {"unchanged"}


def test_changed_facts_refresh_only_the_marked_blocks():
    old = render(project())
    hand_written = old.replace(
        "## Features\n\n", "## Features\n\nMy own paragraph about what makes this great.\n\n"
    )
    assert hand_written != old
    new = render(project(version="2.0.0", install_commands=["pipx install ."]))
    result = update_readme(hand_written, new)

    assert result.changed
    assert "version-2.0.0" in result.text and "version-1.0.0" not in result.text
    assert "pipx install ." in result.text and "pip install ." not in result.text
    assert "My own paragraph about what makes this great." in result.text  # untouched
    assert statuses(result)["header"] == "updated"
    assert statuses(result)["installation"] == "updated"
    assert statuses(result)["usage"] == "unchanged"


def test_text_outside_the_markers_is_preserved_byte_for_byte():
    generated = render(project())
    mine = (
        "Intro I wrote.\n\n"
        + generated
        + "\n## Roadmap\n\n- ship it\n\n```\n## not a heading\n```\n"
    )
    result = update_readme(mine, render(project(version="9.9.9")))
    assert result.text.startswith("Intro I wrote.\n\n")
    assert result.text.endswith("## Roadmap\n\n- ship it\n\n```\n## not a heading\n```\n")
    assert "version-9.9.9" in result.text


def test_hand_written_readme_is_left_alone():
    mine = "# demo\n\nMy words.\n\n## Installation\n\nrun make.\n\n## Licence\n\nWTFPL\n"
    result = update_readme(mine, render(project()))
    assert not result.changed and result.text == mine
    st = statuses(result)
    assert st["installation"] == "kept" and st["license"] == "kept"  # "Licence" is recognised
    assert st["usage"] == "missing" and st["structure"] == "missing"


def test_headings_with_emoji_or_french_titles_count_as_existing():
    mine = "# demo\n\n## 📦 Installation\n\nx\n\n## Utilisation\n\ny\n"
    st = statuses(update_readme(mine, render(project())))
    assert st["installation"] == "kept" and st["usage"] == "kept"


def test_headings_inside_code_fences_are_not_sections():
    mine = "# demo\n\n```bash\n## Installation\n```\n"
    assert statuses(update_readme(mine, render(project())))["installation"] == "missing"


def test_add_missing_inserts_after_the_previous_section():
    mine = "# demo\n\n## Installation\n\nrun make.\n\n## Roadmap\n\nlater\n\n## Licence\n\nWTFPL\n"
    result = update_readme(mine, render(project()), add_missing=True)
    st = statuses(result)
    assert st["usage"] == "added" and st["structure"] == "added"
    text = result.text
    order = [
        text.index(h) for h in ("## Installation", "## Usage", "## Project structure", "## Roadmap")
    ]
    assert order == sorted(order)  # inserted right after Installation, before Roadmap
    assert "run make." in text and "WTFPL" in text and text.count("## Licence") == 1
    assert "\n\n\n" not in text
    # the inserted blocks are marked, so the next update manages them
    assert {b.key for b in find_blocks(text)} == {"usage", "structure"}


def test_add_missing_on_marked_readme_restores_deleted_section():
    generated = render(project())
    without_usage = generated.replace(
        generated[
            generated.index("<!-- readmeforge:start usage") : generated.index(
                "<!-- readmeforge:end usage -->"
            )
            + 31
        ],
        "",
    )
    assert "## Usage" not in without_usage
    assert statuses(update_readme(without_usage, generated))["usage"] == "missing"
    restored = update_readme(without_usage, generated, add_missing=True)
    assert "## Usage" in restored.text and "demo --help" in restored.text


def test_add_missing_to_readme_with_no_headings_appends():
    result = update_readme("just words\n", render(project()), add_missing=True)
    assert result.text.startswith("just words\n\n")
    assert "## Installation" in result.text


def test_removing_the_markers_means_you_own_the_section():
    generated = render(project())
    owned = generated.replace("<!-- readmeforge:start installation -->\n", "").replace(
        "<!-- readmeforge:end installation -->\n", ""
    )
    owned = owned.replace("pip install .", "make install")
    result = update_readme(owned, render(project(install_commands=["pip install -e ."])))
    assert "make install" in result.text and "pip install -e ." not in result.text
    assert statuses(result)["installation"] == "kept"


def test_meta_and_language_detection():
    generated = render(project(), "detailed", "fr")
    assert read_meta(generated) == {"template": "detailed", "lang": "fr"}
    assert read_meta("# hand written\n") == {}
    assert detect_language(generated) == "fr"
    assert detect_language("# x\n\n## Installation\n\n## Usage\n") == "en"
    assert detect_language("# x\n") == "en"


def test_real_project_round_trip_with_changes():
    info = analyze(FIXTURES / "node_cli")
    before = render(info, "detailed")
    after = update_readme(before, render(info, "detailed"))
    assert not after.changed
    info.dependencies = info.dependencies[:1]
    refreshed = update_readme(before, render(info, "detailed"))
    assert refreshed.changed and statuses(refreshed)["dependencies"] == "updated"
    assert (
        "jest"
        not in refreshed.text.split("readmeforge:start dependencies")[1].split(
            "readmeforge:end dependencies"
        )[0]
    )


def test_unmatched_start_marker_is_ignored():
    mine = "# demo\n\n<!-- readmeforge:start installation -->\n## Installation\n\nbroken, no end marker\n"
    result = update_readme(mine, render(project()))
    assert "broken, no end marker" in result.text
