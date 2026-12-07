from readmeforge.detectors.python import PythonDetector, parse_requirement
from readmeforge.models import Dependency


def detect(path):
    detector = PythonDetector()
    assert detector.matches(path)
    return detector.detect(path)


def test_parse_requirement():
    assert parse_requirement("requests[socks]>=2.31 ; python_version >= '3.9'") == Dependency(
        "requests", ">=2.31"
    )
    assert parse_requirement("rich") == Dependency("rich", None)
    assert parse_requirement("pytest>=8", dev=True).dev is True
    assert parse_requirement("") is None


def test_pep621_metadata(fixture_path):
    r = detect(fixture_path("python_pep621"))
    assert (r.name, r.version, r.license) == ("demo-tool", "1.2.3", "MIT")
    assert r.description == "A demo command line tool."
    assert r.author == "Jane Doe, John Roe"
    assert r.language_version == "Python >=3.10"
    assert r.repository == "https://github.com/jane/demo-tool"
    assert r.keywords == ["demo", "cli"]


def test_pep621_dependencies_and_entry_points(fixture_path):
    r = detect(fixture_path("python_pep621"))
    runtime = {d.name for d in r.dependencies if not d.dev}
    dev = {d.name for d in r.dependencies if d.dev}
    assert runtime == {"typer", "rich", "requests"}
    assert dev == {"pytest", "ruff"}  # the "speedups" extra is not a dev group
    assert [(e.name, e.target) for e in r.entry_points] == [("demo", "demo.cli:app")]


def test_pep621_commands(fixture_path):
    r = detect(fixture_path("python_pep621"))
    assert r.project_type == "cli"
    assert r.install_commands == ["pipx install ."]
    assert r.usage_commands == ["demo --help"]
    assert r.test_commands == ["pytest"]


def test_poetry(fixture_path):
    r = detect(fixture_path("python_poetry"))
    assert (r.name, r.version, r.license) == ("poetic", "0.4.0", "Apache-2.0")
    assert r.author == "Ada Lovelace"
    assert r.language_version == "Python ^3.10"
    deps = {d.name: d for d in r.dependencies}
    assert deps["flask"].version == "^3.0" and not deps["flask"].dev
    assert deps["click"].version is None  # "*" means no constraint
    assert deps["pytest"].dev
    assert r.install_commands == ["poetry install"]
    assert r.usage_commands == ["python main.py"]
    assert r.project_type == "web"  # flask


def test_requirements_only(fixture_path):
    r = detect(fixture_path("python_requirements"))
    assert [d.name for d in r.dependencies] == ["flask", "requests"]
    assert r.dependencies[1].version == "==2.31.0"
    assert r.install_commands == ["pip install -r requirements.txt"]
    assert r.usage_commands == ["python main.py"]


def test_malformed_pyproject_gives_warning_not_crash(fixture_path):
    r = detect(fixture_path("python_broken"))
    assert r.warnings and "pyproject.toml" in r.warnings[0]
    assert r.manifest_files == ["pyproject.toml"]


def test_setup_cfg_and_setup_py(tmp_path):
    (tmp_path / "setup.cfg").write_text(
        "[metadata]\nname = legacy\nversion = 0.9\nauthor = Old Timer\n"
        "[options]\ninstall_requires =\n    six>=1.0\n    attrs\n"
        "[options.entry_points]\nconsole_scripts =\n    legacy = legacy.main:run\n"
    )
    (tmp_path / "setup.py").write_text("setup(name='ignored', license='BSD')")
    r = detect(tmp_path)
    assert (r.name, r.version, r.author, r.license) == ("legacy", "0.9", "Old Timer", "BSD")
    assert [d.name for d in r.dependencies] == ["six", "attrs"]
    assert r.entry_points[0].name == "legacy"


def test_pipfile(tmp_path):
    (tmp_path / "Pipfile").write_text(
        '[packages]\nrequests = "*"\n[dev-packages]\npytest = ">=8"\n'
        '[requires]\npython_version = "3.11"\n'
    )
    r = detect(tmp_path)
    assert {(d.name, d.dev) for d in r.dependencies} == {("requests", False), ("pytest", True)}
    assert r.install_commands == ["pipenv install"]
    assert r.language_version == "Python >=3.11"


def test_uv_lock_selects_uv(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "1"\n')
    (tmp_path / "uv.lock").write_text("")
    assert detect(tmp_path).install_commands == ["uv sync"]


def test_not_matching_empty_folder(tmp_path):
    assert not PythonDetector().matches(tmp_path)


def test_hatch_dynamic_version_is_read_from_the_declared_file(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text('__version__ = "4.5.6"\n')
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\ndynamic = ["version"]\n'
        '[tool.hatch.version]\npath = "pkg/__init__.py"\n'
    )
    assert detect(tmp_path).version == "4.5.6"


def test_hatch_version_file_missing_is_not_an_error(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\ndynamic = ["version"]\n[tool.hatch.version]\npath = "nope.py"\n'
    )
    r = detect(tmp_path)
    assert r.version is None and not r.warnings
