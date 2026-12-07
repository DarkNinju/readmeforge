import json
from pathlib import Path

from readmeforge.analyzer import analyze
from readmeforge.extras import detect_docker, detect_env, parse_env_example
from readmeforge.renderer import render
from readmeforge.updater import update_readme

FIXTURES = Path(__file__).parent / "fixtures"


def variables(text):
    return {v.name: v for v in parse_env_example(text)}


# --- .env.example ----------------------------------------------------------------


def test_env_descriptions_and_examples(fixture_path):
    filename, found = detect_env(fixture_path("node_docker"))
    assert filename == ".env.example"
    by_name = {v.name: v for v in found}
    assert (
        by_name["PORT"].example == "3000"
        and by_name["PORT"].description == "Port the server listens on"
    )
    assert (
        by_name["LOG_LEVEL"].example == "info" and by_name["LOG_LEVEL"].description == "verbosity"
    )
    assert (
        by_name["SESSION_SECRET"].description
        == "Secret used to sign sessions (generate a long random string)"
    )
    assert by_name["API_TOKEN"].example is None  # empty value
    assert "DEBUG" not in by_name  # a commented-out assignment is not a variable
    assert list(by_name).count("PORT") == 1  # duplicates keep the first


def test_secret_looking_values_are_never_copied():
    found = variables(
        "SESSION_SECRET=s3cr3t-real-looking-VALUE-9f8a7b\n"
        "DB_PASSWORD=changeme\n"
        "STRIPE_API_KEY=sk_live_abcdef\n"
        "AWS_TOKEN=<your token>\n"
        "DATABASE_URL=postgres://user:pass@localhost/app\n"
        "REAL_URL=postgres://admin:Zx9!realpw@db.internal/app\n"
        "APP_NAME=My App\n"
    )
    assert found["SESSION_SECRET"].example is None
    assert found["STRIPE_API_KEY"].example is None
    assert found["DB_PASSWORD"].example == "changeme"  # obvious placeholder
    assert found["AWS_TOKEN"].example == "<your token>"
    assert found["DATABASE_URL"].example == "postgres://user:pass@localhost/app"
    assert found["REAL_URL"].example is None  # credentials embedded in a URL
    assert found["APP_NAME"].example == "My App"


def test_long_values_and_quotes():
    found = variables(f'LONG={"x" * 80}\nQUOTED="hello world" # greeting\n')
    assert found["LONG"].example is None
    assert found["QUOTED"].example == "hello world" and found["QUOTED"].description == "greeting"


def test_the_real_env_file_is_never_read(fixture_path):
    root = fixture_path("node_docker")
    assert (root / ".env").is_file()
    info = analyze(root)
    everything = (
        json.dumps(info.to_dict()) + render(info, "detailed") + render(info, "detailed", "fr")
    )
    assert "SUPER_REAL_SECRET_DO_NOT_LEAK" not in everything and "abc123" not in everything
    assert "Zx9!realpw" not in everything and "s3cr3t-real-looking" not in everything


def test_other_example_file_names(tmp_path):
    (tmp_path / "example.env").write_text("A=1\n")
    assert detect_env(tmp_path) == ("example.env", parse_env_example("A=1\n"))
    assert detect_env(tmp_path / "nothing-here") == (None, [])


# --- Docker ----------------------------------------------------------------------


def test_docker_files_of_a_project(fixture_path):
    docker = detect_docker(fixture_path("node_docker"), "docker-app", ".env.example")
    assert (docker.dockerfile, docker.compose_file) == ("Dockerfile", "docker-compose.yml")
    assert docker.base_images == ["node:20-alpine"]  # stage aliases are not images
    assert docker.services == ["web", "db"]
    assert docker.ports == ["3000", "9229", "5353/udp", "5432"]
    assert docker.compose_commands == ["docker compose up --build -d"]  # a service builds
    assert docker.image_commands == []  # compose is the entry point when it exists


def test_dockerfile_only(tmp_path):
    (tmp_path / "Dockerfile").write_text("FROM scratch\nEXPOSE 8080 8081\n")
    docker = detect_docker(tmp_path, "My_App!", ".env.example")
    assert docker.compose_file is None and docker.base_images == []
    assert docker.image_commands == [
        "docker build -t my_app .",
        "docker run --rm -p 8080:8080 -p 8081:8081 --env-file .env my_app",
    ]
    no_env = detect_docker(tmp_path, "app", None)
    assert no_env.image_commands[1] == "docker run --rm -p 8080:8080 -p 8081:8081 app"


def test_compose_without_build(tmp_path):
    (tmp_path / "compose.yaml").write_text("services:\n  a:\n    image: nginx\n")
    docker = detect_docker(tmp_path, "x")
    assert docker.compose_file == "compose.yaml" and docker.compose_commands == [
        "docker compose up -d"
    ]
    assert docker.services == ["a"]


def test_no_docker_files(tmp_path):
    assert detect_docker(tmp_path, "x") is None


# --- rendering and updating ------------------------------------------------------


def test_sections_appear_in_standard_and_detailed_only(fixture_path):
    info = analyze(fixture_path("node_docker"))
    standard = render(info, "standard")
    assert "## Configuration" in standard and "## Docker" in standard
    assert "cp .env.example .env" in standard
    assert "| `PORT` | Port the server listens on | `3000` |" in standard
    assert "| `SESSION_SECRET` |" in standard and "s3cr3t" not in standard
    assert "docker compose up --build -d" in standard
    assert "Services: `web`, `db`." in standard and "Ports: `3000`, `9229`" in standard
    assert "## Configuration" not in render(info, "minimal")
    detailed = render(info, "detailed")
    assert "- [Configuration](#configuration)" in detailed and "- [Docker](#docker)" in detailed
    order = [
        standard.index(h)
        for h in ("## Usage", "## Configuration", "## Docker", "## Project structure")
    ]
    assert order == sorted(order)


def test_sections_are_translated(fixture_path):
    markdown = render(analyze(fixture_path("node_docker")), "standard", "fr")
    assert "Copiez `.env.example` vers `.env`" in markdown and "Services : `web`, `db`." in markdown


def test_projects_without_docker_or_env_get_no_such_section(fixture_path):
    markdown = render(analyze(fixture_path("node_cli")), "detailed")
    assert "## Docker" not in markdown and "## Configuration" not in markdown


def test_sections_are_marked_so_update_keeps_them_in_sync(fixture_path, tmp_path):
    info = analyze(fixture_path("node_docker"))
    before = render(info, "standard")
    assert "<!-- readmeforge:start docker -->" in before
    assert "<!-- readmeforge:start configuration -->" in before
    info.env_vars = [v for v in info.env_vars if v.name != "PORT"]
    result = update_readme(before, render(info, "standard"))
    changes = {c.key: c.status for c in result.changes}
    assert changes["configuration"] == "updated" and changes["docker"] == "unchanged"
    assert "| `PORT` |" not in result.text


def test_add_missing_brings_in_docker_and_configuration(fixture_path):
    info = analyze(fixture_path("node_docker"))
    mine = "# docker-app\n\n## Usage\n\nrun it\n\n## License\n\nMIT\n"
    result = update_readme(mine, render(info, "standard"), add_missing=True)
    order = [
        result.text.index(h) for h in ("## Usage", "## Configuration", "## Docker", "## License")
    ]
    assert order == sorted(order)


# --- CI detection ---------------------------------------------------------------------------


def test_detect_ci_reads_workflow_titles(tmp_path):
    from readmeforge.extras import detect_ci

    flows = tmp_path / ".github" / "workflows"
    flows.mkdir(parents=True)
    (flows / "ci.yml").write_text('name: "Build & test" # comment\non: push\n')
    (flows / "release.yaml").write_text("on: push\n")
    (flows / "notes.txt").write_text("ignored")
    (tmp_path / ".gitlab-ci.yml").write_text("stages: []\n")
    (tmp_path / "Jenkinsfile").write_text("")
    systems = {s.provider: s for s in detect_ci(tmp_path)}
    assert set(systems) == {"GitHub Actions", "GitLab CI", "Jenkins"}
    assert systems["GitHub Actions"].workflows == [
        ("ci.yml", "Build & test"),
        ("release.yaml", "release"),
    ]


def test_detect_ci_nothing(tmp_path):
    from readmeforge.extras import detect_ci

    assert detect_ci(tmp_path) == []


def _ci_info(repository, provider="GitHub Actions"):
    from pathlib import Path

    from readmeforge.extras import CiSystem
    from readmeforge.models import ProjectInfo

    system = CiSystem(provider, ["x"], [("ci.yml", "CI")])
    return ProjectInfo(
        path=Path("/tmp/x"), name="x", language="Python", repository=repository, ci=[system]
    )


def test_github_badge():
    from readmeforge.renderer import make_badges

    badges = make_badges(_ci_info("https://github.com/o/r"))
    assert badges[0].startswith(
        "[![CI](https://github.com/o/r/actions/workflows/ci.yml/badge.svg)]"
    )


def test_gitlab_badge():
    from readmeforge.renderer import make_badges

    badges = make_badges(_ci_info("https://gitlab.com/o/r.git", "GitLab CI"))
    assert "gitlab.com/o/r/badges/HEAD/pipeline.svg" in badges[0]


def test_no_ci_badge_without_matching_repository():
    from readmeforge.renderer import _ci_badges

    assert _ci_badges(_ci_info(None)) == []
    assert _ci_badges(_ci_info("https://example.com/o/r")) == []
    assert _ci_badges(_ci_info("https://github.com/o/r", "GitLab CI")) == []
