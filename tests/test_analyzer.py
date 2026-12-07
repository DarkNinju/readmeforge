import os

import pytest

from readmeforge.analyzer import analyze
from readmeforge.errors import NothingDetectedError, ProjectAccessError, ProjectNotFoundError


def test_python_cli_project(fixture_path):
    info = analyze(fixture_path("python_pep621"))
    assert info.name == "demo-tool" and info.language == "Python"
    assert info.ecosystems == ["python"]
    assert info.license == "MIT"
    assert info.project_type == "cli"
    assert [d.name for d in info.runtime_dependencies] == ["typer", "rich", "requests"]
    assert {d.name for d in info.dev_dependencies} == {"pytest", "ruff"}
    assert "pyproject.toml" in info.manifest_files
    assert info.tree.startswith("python_pep621/")
    assert "src/" in info.tree


def test_name_falls_back_to_folder(tmp_path):
    project = tmp_path / "my-project"
    project.mkdir()
    (project / "requirements.txt").write_text("flask\n")
    assert analyze(project).name == "my-project"


def test_license_file_overrides_manifest_and_fills_author(tmp_path):
    (tmp_path / "package.json").write_text('{"name": "p", "license": "ISC"}')
    (tmp_path / "LICENSE").write_text(
        "MIT License\n\nCopyright (c) 2026 Jane Doe\n\n"
        "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
    )
    info = analyze(tmp_path)
    assert (info.license, info.license_file, info.author) == ("MIT", "LICENSE", "Jane Doe")


def test_manifest_license_kept_when_file_unrecognised(tmp_path):
    (tmp_path / "package.json").write_text('{"name": "p", "license": "MIT License"}')
    (tmp_path / "LICENSE").write_text("Custom terms.")
    info = analyze(tmp_path)
    assert (info.license, info.license_file) == ("MIT", "LICENSE")


def test_git_remote_used_when_manifest_has_none(tmp_path):
    (tmp_path / "go.mod").write_text("module example.com/x\n\ngo 1.22\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text('[remote "origin"]\n\turl = git@github.com:a/x.git\n')
    assert analyze(tmp_path).repository == "https://github.com/a/x"


def test_mixed_project_main_language_follows_source_files(tmp_path):
    (tmp_path / "package.json").write_text('{"name": "front", "scripts": {"dev": "vite"}}')
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "back"\nversion = "1"\n')
    (tmp_path / "src").mkdir()
    for i in range(5):
        (tmp_path / "src" / f"m{i}.py").write_text("")
    (tmp_path / "src" / "app.js").write_text("")
    info = analyze(tmp_path)
    assert info.language == "Python" and info.name == "back"
    assert set(info.ecosystems) == {"python", "node"}
    assert any("npm install" in c for c in info.install_commands)
    assert any("pip" in c for c in info.install_commands)


def test_existing_community_files_are_listed(tmp_path):
    (tmp_path / "go.mod").write_text("module x\n")
    (tmp_path / "CONTRIBUTING.md").write_text("")
    assert analyze(tmp_path).existing_files == ["CONTRIBUTING.md"]


def test_warnings_are_propagated(fixture_path):
    info = analyze(fixture_path("node_broken"))
    assert info.warnings


def test_to_dict_is_json_friendly(fixture_path):
    import json

    data = analyze(fixture_path("rust_cli")).to_dict()
    assert json.loads(json.dumps(data))["name"] == "rusty"


def test_missing_folder(tmp_path):
    with pytest.raises(ProjectNotFoundError, match="not found"):
        analyze(tmp_path / "nope")


def test_path_is_a_file(tmp_path):
    file = tmp_path / "a.txt"
    file.write_text("")
    with pytest.raises(ProjectNotFoundError, match="Not a folder"):
        analyze(file)


def test_nothing_recognised(fixture_path):
    with pytest.raises(NothingDetectedError, match=r"No known project file"):
        analyze(fixture_path("unrecognized"))


@pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0,
    reason="needs POSIX permissions and a non-root user",
)
def test_unreadable_folder(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o000)
    try:
        with pytest.raises(ProjectAccessError):
            analyze(locked)
    finally:
        locked.chmod(0o755)
