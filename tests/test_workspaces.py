import contextlib
import json
from pathlib import Path

from typer.testing import CliRunner

from readmeforge.analyzer import analyze
from readmeforge.cli import app
from readmeforge.renderer import render
from readmeforge.updater import update_readme
from readmeforge.workspaces import MAX_PACKAGES, detect_packages


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def npm_package(root: Path, folder: str, name: str, description: str | None = None) -> None:
    data = {"name": name, "version": "1.0.0"}
    if description:
        data["description"] = description
    write(root / folder / "package.json", json.dumps(data))


def names(packages):
    return [(p.path, p.name) for p in packages]


def test_npm_workspaces_with_wildcards(tmp_path):
    write(tmp_path / "package.json", json.dumps({"name": "root", "workspaces": ["packages/*"]}))
    npm_package(tmp_path, "packages/core", "@acme/core", "The core.")
    npm_package(tmp_path, "packages/cli", "@acme/cli")
    (tmp_path / "packages" / "docs").mkdir()  # no manifest: not a package
    packages = detect_packages(tmp_path)
    assert names(packages) == [("packages/cli", "@acme/cli"), ("packages/core", "@acme/core")]
    assert packages[1].description == "The core." and packages[0].language == "JavaScript"


def test_npm_workspaces_object_form_and_negation(tmp_path):
    workspaces = {"packages": ["apps/*", "!apps/old"]}
    write(tmp_path / "package.json", json.dumps({"name": "root", "workspaces": workspaces}))
    npm_package(tmp_path, "apps/web", "web")
    npm_package(tmp_path, "apps/old", "old")
    assert names(detect_packages(tmp_path)) == [("apps/web", "web")]


def test_pnpm_workspace_file(tmp_path):
    write(tmp_path / "package.json", json.dumps({"name": "root"}))
    write(
        tmp_path / "pnpm-workspace.yaml",
        "packages:\n  # all of them\n  - 'libs/*'\n  - \"tools/one\"\n\ncatalog:\n  x: 1\n",
    )
    npm_package(tmp_path, "libs/a", "a")
    npm_package(tmp_path, "tools/one", "one")
    npm_package(tmp_path, "tools/two", "two")
    assert names(detect_packages(tmp_path)) == [("libs/a", "a"), ("tools/one", "one")]


def test_cargo_workspace(tmp_path):
    write(
        tmp_path / "Cargo.toml",
        '[workspace]\nmembers = ["crates/*"]\nexclude = ["crates/skip"]\n',
    )
    for crate in ("alpha", "skip"):
        write(
            tmp_path / "crates" / crate / "Cargo.toml",
            f'[package]\nname = "{crate}"\nversion = "0.2.0"\ndescription = "Crate {crate}."\n',
        )
    packages = detect_packages(tmp_path)
    assert names(packages) == [("crates/alpha", "alpha")] and packages[0].language == "Rust"
    info = analyze(tmp_path)  # a workspace-only Cargo.toml is a valid project root
    assert info.language == "Rust" and len(info.packages) == 1


def test_go_work_only_root(tmp_path):
    write(
        tmp_path / "go.work",
        "go 1.22\n\nuse (\n\t./svc/api // main\n\t./svc/worker\n)\nuse ./lib\n",
    )
    for folder in ("svc/api", "svc/worker", "lib"):
        write(tmp_path / folder / "go.mod", f"module example.com/{folder}\n\ngo 1.22\n")
    info = analyze(tmp_path)
    assert info.language == "Go"
    assert [p.path for p in info.packages] == ["lib", "svc/api", "svc/worker"]


def test_uv_workspace(tmp_path):
    write(
        tmp_path / "pyproject.toml",
        '[project]\nname = "root"\n\n[tool.uv.workspace]\nmembers = ["packages/*"]\n',
    )
    write(tmp_path / "packages" / "lib" / "pyproject.toml", '[project]\nname = "lib"\n')
    assert names(detect_packages(tmp_path)) == [("packages/lib", "lib")]


def test_normal_project_has_no_packages(tmp_path):
    write(tmp_path / "package.json", json.dumps({"name": "solo"}))
    assert detect_packages(tmp_path) == []


def test_hostile_patterns_are_ignored(tmp_path):
    write(
        tmp_path / "package.json",
        json.dumps({"name": "r", "workspaces": ["../*", "/etc", "a/../../b", ""]}),
    )
    assert detect_packages(tmp_path) == []


def test_symlinks_and_ignored_folders_are_skipped(tmp_path):
    write(tmp_path / "package.json", json.dumps({"name": "r", "workspaces": ["p/*"]}))
    write(tmp_path / ".gitignore", "p/hidden\n")
    npm_package(tmp_path, "p/real", "real")
    npm_package(tmp_path, "p/hidden", "hidden")
    outside = tmp_path.parent / (tmp_path.name + "-outside")
    npm_package(outside, ".", "outside")
    with contextlib.suppress(OSError):  # symlinks may be unavailable (Windows)
        (tmp_path / "p" / "link").symlink_to(outside, target_is_directory=True)
    from readmeforge.gitignore import GitIgnore

    found = detect_packages(tmp_path, GitIgnore.from_file(tmp_path / ".gitignore"))
    assert names(found) == [("p/real", "real")]


def test_package_count_is_capped(tmp_path):
    write(tmp_path / "package.json", json.dumps({"name": "r", "workspaces": ["p/*"]}))
    for n in range(MAX_PACKAGES + 20):
        npm_package(tmp_path, f"p/pkg{n:03d}", f"pkg{n}")
    assert len(detect_packages(tmp_path)) == MAX_PACKAGES


def test_broken_manifests_do_not_crash(tmp_path):
    write(tmp_path / "package.json", "{not json")
    write(tmp_path / "Cargo.toml", "[workspace\n")
    assert detect_packages(tmp_path) == []


# --- README output ----------------------------------------------------------------------------


def monorepo(tmp_path):
    write(tmp_path / "package.json", json.dumps({"name": "root", "workspaces": ["packages/*"]}))
    npm_package(tmp_path, "packages/core", "@acme/core", "The | core.")
    return tmp_path


def test_packages_section_is_rendered_marked_and_in_the_toc(tmp_path):
    info = analyze(monorepo(tmp_path))
    markdown = render(info, "detailed", "en")
    assert "## Packages" in markdown and "<!-- readmeforge:start packages -->" in markdown
    assert "| `@acme/core` | [`packages/core`](packages/core) | The \\| core. |" in markdown
    assert "- [Packages](#packages)" in markdown
    assert "## Paquets" in render(info, "standard", "fr")


def test_no_packages_section_for_a_normal_project(tmp_path):
    write(tmp_path / "package.json", json.dumps({"name": "solo"}))
    assert "## Packages" not in render(analyze(tmp_path), "detailed", "en")


def test_update_refreshes_the_packages_table(tmp_path):
    root = monorepo(tmp_path)
    readme = render(analyze(root), "standard", "en")
    npm_package(root, "packages/extra", "@acme/extra")
    result = update_readme(readme, render(analyze(root), "standard", "en"))
    assert "@acme/extra" in result.text and result.changed


def test_hand_written_workspaces_section_is_kept(tmp_path):
    readme = "# root\n\n## Workspaces\n\nMy own words.\n"
    result = update_readme(readme, render(analyze(monorepo(tmp_path)), "standard", "en"))
    assert "My own words." in result.text
    assert {c.key: c.status for c in result.changes}["packages"] == "kept"


def test_analyze_command_shows_the_packages(tmp_path):
    result = CliRunner().invoke(app, ["analyze", str(monorepo(tmp_path))])
    assert result.exit_code == 0 and "1 in this monorepo" in result.output
