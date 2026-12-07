import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from readmeforge import __version__
from readmeforge.cli import app

FIXTURES = Path(__file__).parent / "fixtures"
runner = CliRunner()


@pytest.fixture
def project(tmp_path):
    """A writable copy-less project: a tiny Node package in a temp folder."""
    (tmp_path / "package.json").write_text(
        '{"name": "tmp-app", "version": "1.0.0", "description": "Tmp.", "license": "MIT"}'
    )
    return tmp_path


def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0 and __version__ in result.output


def test_no_arguments_shows_help():
    result = runner.invoke(app, [])
    assert "Usage" in result.output and "generate" in result.output and "analyze" in result.output


def test_generate_writes_readme(project):
    result = runner.invoke(app, ["generate", str(project)])
    assert result.exit_code == 0, result.output
    written = (project / "README.md").read_text(encoding="utf-8")
    assert "\n# tmp-app\n" in "\n" + written
    assert "package.json" in written and "## Installation" in written


def test_dry_run_prints_and_writes_nothing(project):
    result = runner.invoke(app, ["generate", str(project), "--dry-run"])
    assert result.exit_code == 0
    assert "# tmp-app" in result.stdout
    assert not (project / "README.md").exists()


def test_dry_run_ignores_existing_readme_without_asking(project):
    (project / "README.md").write_text("mine")
    result = runner.invoke(app, ["generate", str(project), "--dry-run"])
    assert result.exit_code == 0
    assert (project / "README.md").read_text() == "mine"


def test_existing_readme_asks_and_respects_no(project):
    (project / "README.md").write_text("mine")
    result = runner.invoke(app, ["generate", str(project)], input="n\n")
    assert result.exit_code == 1
    assert "already exists" in result.output and "Nothing written" in result.output
    assert (project / "README.md").read_text() == "mine"


def test_existing_readme_overwritten_on_yes(project):
    (project / "README.md").write_text("mine")
    result = runner.invoke(app, ["generate", str(project)], input="y\n")
    assert result.exit_code == 0
    assert "# tmp-app" in (project / "README.md").read_text()


def test_force_overwrites_without_prompt(project):
    (project / "README.md").write_text("mine")
    result = runner.invoke(app, ["generate", str(project), "--force"])
    assert result.exit_code == 0 and "already exists" not in result.output
    assert "# tmp-app" in (project / "README.md").read_text()


def test_no_answer_available_does_not_overwrite(project):
    (project / "README.md").write_text("mine")
    result = runner.invoke(app, ["generate", str(project)], input="")
    assert result.exit_code == 1
    assert (project / "README.md").read_text() == "mine"


def test_custom_output_relative_to_cwd(project, tmp_path_factory, monkeypatch):
    elsewhere = tmp_path_factory.mktemp("cwd")
    monkeypatch.chdir(elsewhere)
    result = runner.invoke(app, ["generate", str(project), "-o", "DOCS.md"])
    assert result.exit_code == 0
    assert (elsewhere / "DOCS.md").is_file() and not (project / "README.md").exists()


def test_lang_and_template_options(project):
    result = runner.invoke(
        app, ["generate", str(project), "--lang", "fr", "--template", "minimal", "--dry-run"]
    )
    assert result.exit_code == 0
    assert "## Installation" in result.stdout and "## Licence" in result.stdout
    assert "## Fonctionnalités" not in result.stdout  # minimal has no features section


def test_invalid_option_values_are_rejected(project):
    assert runner.invoke(app, ["generate", str(project), "--lang", "de"]).exit_code == 2
    bad = runner.invoke(app, ["generate", str(project), "--template", "x"])
    assert bad.exit_code == 1 and "Unknown template" in bad.output


def test_missing_folder_is_a_clean_error(tmp_path):
    result = runner.invoke(app, ["generate", str(tmp_path / "nope")])
    assert result.exit_code == 1
    assert "Folder not found" in result.output and "Traceback" not in result.output


def test_unrecognised_project_is_a_clean_error():
    result = runner.invoke(app, ["generate", str(FIXTURES / "unrecognized")])
    assert result.exit_code == 1 and "No known project file" in result.output


def test_output_inside_missing_folder(project):
    result = runner.invoke(app, ["generate", str(project), "-o", str(project / "no" / "R.md")])
    assert result.exit_code == 1 and "Cannot write" in result.output


def test_output_is_a_folder(project):
    result = runner.invoke(app, ["generate", str(project), "-o", str(project)])
    assert result.exit_code == 1 and "is a folder" in result.output


def test_write_permission_error(project, monkeypatch):
    def deny(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "write_text", deny)
    result = runner.invoke(app, ["generate", str(project)])
    assert result.exit_code == 1 and "Permission denied" in result.output


def test_warnings_are_shown(tmp_path):
    (tmp_path / "package.json").write_text("{ broken")
    result = runner.invoke(app, ["generate", str(tmp_path), "--dry-run"])
    assert result.exit_code == 0 and "Warning" in result.output and "package.json" in result.output


def test_analyze_shows_detected_values():
    result = runner.invoke(app, ["analyze", str(FIXTURES / "python_pep621")])
    assert result.exit_code == 0, result.output
    for expected in ("demo-tool", "1.2.3", "Python", "MIT", "pipx install .", "Dependencies"):
        assert expected in result.output


def test_analyze_json():
    result = runner.invoke(app, ["analyze", str(FIXTURES / "rust_cli"), "--json"])
    data = json.loads(result.stdout)
    assert data["name"] == "rusty" and data["language"] == "Rust"


def test_analyze_marks_missing_values(tmp_path):
    (tmp_path / "go.mod").write_text("module x\n")
    result = runner.invoke(app, ["analyze", str(tmp_path)])
    assert result.exit_code == 0 and "not detected" in result.output


def test_analyze_error(tmp_path):
    result = runner.invoke(app, ["analyze", str(tmp_path)])
    assert result.exit_code == 1 and "No known project file" in result.output


def test_brackets_in_names_do_not_break_rich(tmp_path):
    (tmp_path / "package.json").write_text('{"name": "[bold]x[/bold]", "description": "[red]"}')
    result = runner.invoke(app, ["analyze", str(tmp_path)])
    assert result.exit_code == 0 and "[bold]x[/bold]" in result.output


def test_custom_template_file(project, tmp_path_factory):
    folder = tmp_path_factory.mktemp("tpl")
    (folder / "mine.md.j2").write_text(
        "# {{ p.name }} v{{ p.version }}\n\n{% include 'sections/license.md.j2' %}"
    )
    result = runner.invoke(
        app, ["generate", str(project), "--template", str(folder / "mine.md.j2"), "--dry-run"]
    )
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("# tmp-app v1.0.0")
    assert "## License" in result.stdout  # a built-in section reused from the custom file


def test_broken_custom_template_is_a_clean_error(project, tmp_path_factory):
    folder = tmp_path_factory.mktemp("tpl")
    (folder / "bad.md.j2").write_text("{{ p.nope }}")
    result = runner.invoke(app, ["generate", str(project), "--template", str(folder / "bad.md.j2")])
    assert result.exit_code == 1 and "Problem in template bad.md.j2" in result.output
    assert not (project / "README.md").exists()


# --- update ----------------------------------------------------------------------


def generate_readme(project, *args):
    result = runner.invoke(app, ["generate", str(project), *args])
    assert result.exit_code == 0, result.output
    return project / "README.md"


def bump_version(project, version):
    manifest = project / "package.json"
    manifest.write_text(manifest.read_text().replace('"1.0.0"', f'"{version}"'))


def test_update_right_after_generate_changes_nothing(project):
    generate_readme(project)
    result = runner.invoke(app, ["update", str(project)])
    assert result.exit_code == 0 and "Already up to date" in result.output


def test_update_refreshes_generated_parts_and_keeps_your_text(project):
    readme = generate_readme(project)
    readme.write_text(readme.read_text().replace("## Features", "## Features\n\nMY OWN WORDS\n"))
    bump_version(project, "2.5.0")
    result = runner.invoke(app, ["update", str(project), "--yes"])
    assert result.exit_code == 0, result.output
    text = readme.read_text()
    assert "version-2.5.0" in text and "version-1.0.0" not in text
    assert "MY OWN WORDS" in text
    assert "Updated" in result.output
    assert not list(project.glob("*.tmp"))  # temporary file is gone


def test_update_dry_run_shows_diff_and_writes_nothing(project):
    readme = generate_readme(project)
    before = readme.read_text()
    bump_version(project, "3.0.0")
    result = runner.invoke(app, ["update", str(project), "--dry-run"])
    assert result.exit_code == 0
    assert "+![License" in result.stdout and "version-3.0.0" in result.stdout
    assert readme.read_text() == before


def test_update_asks_before_writing(project):
    readme = generate_readme(project)
    before = readme.read_text()
    bump_version(project, "4.0.0")
    declined = runner.invoke(app, ["update", str(project)], input="n\n")
    assert declined.exit_code == 1 and "Nothing written" in declined.output
    assert readme.read_text() == before
    accepted = runner.invoke(app, ["update", str(project)], input="y\n")
    assert accepted.exit_code == 0 and "version-4.0.0" in readme.read_text()


def test_update_without_an_answer_does_not_write(project):
    readme = generate_readme(project)
    bump_version(project, "5.0.0")
    result = runner.invoke(app, ["update", str(project)], input="")
    assert result.exit_code == 1 and "version-1.0.0" in readme.read_text()


def test_update_keeps_windows_line_endings(project):
    readme = generate_readme(project)
    readme.write_bytes(readme.read_bytes().replace(b"\n", b"\r\n"))
    bump_version(project, "6.0.0")
    assert runner.invoke(app, ["update", str(project), "-y"]).exit_code == 0
    data = readme.read_bytes()
    assert b"version-6.0.0" in data
    assert b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")


def test_update_reuses_template_and_language_of_the_readme(project):
    readme = generate_readme(project, "--template", "detailed", "--lang", "fr")
    bump_version(project, "7.0.0")
    assert runner.invoke(app, ["update", str(project), "-y"]).exit_code == 0
    text = readme.read_text()
    assert "## Sommaire" in text and "## Licence" in text and "version-7.0.0" in text


def test_update_flags_override_the_readme_settings(project):
    generate_readme(project)
    result = runner.invoke(
        app, ["update", str(project), "--lang", "fr", "--template", "minimal", "--dry-run"]
    )
    assert result.exit_code == 0 and "Licence" in result.stdout


def test_update_on_a_hand_written_readme_only_reports(project):
    readme = project / "README.md"
    readme.write_text("# mine\n\n## Installation\n\nrun make\n")
    result = runner.invoke(app, ["update", str(project)])
    assert result.exit_code == 0 and "Already up to date" in result.output
    assert "Use --add-missing" in result.output
    assert readme.read_text() == "# mine\n\n## Installation\n\nrun make\n"


def test_update_add_missing(project):
    readme = project / "README.md"
    readme.write_text("# mine\n\n## Installation\n\nrun make\n")
    result = runner.invoke(app, ["update", str(project), "--add-missing", "-y"])
    assert result.exit_code == 0, result.output
    text = readme.read_text()
    assert "run make" in text and "## License" in text and "## Project structure" in text


def test_update_without_readme_is_a_clean_error(project):
    result = runner.invoke(app, ["update", str(project)])
    assert result.exit_code == 1 and "No README" in result.output and "generate" in result.output


def test_update_custom_template_must_be_repeated(project, tmp_path_factory):
    folder = tmp_path_factory.mktemp("tpl")
    template = folder / "t.md.j2"
    template.write_text(
        "{% include 'sections/header.md.j2' %}{% include 'sections/license.md.j2' %}"
    )
    generate_readme(project, "--template", str(template))
    result = runner.invoke(app, ["update", str(project), "-y"])
    assert result.exit_code == 1 and "custom template" in result.output
    again = runner.invoke(app, ["update", str(project), "--template", str(template), "-y"])
    assert again.exit_code == 0


def test_update_not_utf8(project):
    (project / "README.md").write_bytes(b"\xff\xfe bad")
    result = runner.invoke(app, ["update", str(project)])
    assert result.exit_code == 1 and "not UTF-8" in result.output


def test_update_unrecognised_project(tmp_path):
    result = runner.invoke(app, ["update", str(tmp_path)])
    assert result.exit_code == 1 and "No known project file" in result.output


def test_generate_without_markers(project):
    readme = generate_readme(project, "--no-markers")
    assert "readmeforge" not in readme.read_text()


def test_analyze_reports_docker_and_env():
    result = runner.invoke(app, ["analyze", str(FIXTURES / "node_docker")])
    assert result.exit_code == 0, result.output
    assert "Dockerfile, docker-compose.yml" in result.output
    assert "services: web, db" in result.output and ".env.example (" in result.output


def test_analyze_json_contains_docker_and_env():
    data = json.loads(
        runner.invoke(app, ["analyze", str(FIXTURES / "node_docker"), "--json"]).stdout
    )
    assert data["docker"]["services"] == ["web", "db"]
    assert data["env_file"] == ".env.example" and data["env_vars"][0]["name"] == "PORT"


def test_update_check_reports_stale_readme_without_writing(project):
    runner.invoke(app, ["generate", str(project)])
    ok = runner.invoke(app, ["update", str(project), "--check"])
    assert ok.exit_code == 0 and "up to date" in ok.output
    (project / "package.json").write_text(
        '{"name": "tmp-app", "version": "2.0.0", "description": "Tmp.", "license": "MIT"}'
    )
    before = (project / "README.md").read_text(encoding="utf-8")
    stale = runner.invoke(app, ["update", str(project), "--check"])
    assert stale.exit_code == 1 and "out of date" in stale.output
    assert (project / "README.md").read_text(encoding="utf-8") == before
