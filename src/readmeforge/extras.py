"""Facts that are not tied to a language: Docker files, environment variables, CI systems.

Safety rule: only *example* env files (`.env.example`...) are ever read, never a real `.env`,
and values that look like real secrets are not copied into the result.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from readmeforge.errors import ParseError
from readmeforge.fileutils import read_text

ENV_EXAMPLE_FILES = (
    ".env.example",
    ".env.sample",
    ".env.template",
    ".env.dist",
    "env.example",
    "example.env",
    "sample.env",
)
_COMPOSE_FILES = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")
_MAX_VALUE_LENGTH = 60
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_COMMENTED_ASSIGNMENT = re.compile(r"#\s*(?:export\s+)?[A-Za-z_][A-Za-z0-9_]*\s*=")
_SECRET_NAME = re.compile(
    r"SECRET|TOKEN|PASSW|PRIVATE|API_?KEY|AUTH|CREDENTIAL|SIGNING|SALT|DSN|CONNECTION_?STRING",
    re.IGNORECASE,
)
_PLACEHOLDER = re.compile(
    r"^(<.*>|\$\{.*\}|your[-_ ]|change[-_ ]?me|replace|example|x{3,}|\*+$|\.{3}|todo|dummy|"
    r"placeholder|secret$|password$|token$|key$|none$|null$|true$|false$)",
    re.IGNORECASE,
)
_PORT = re.compile(r"(?:(?:\d{1,3}\.){3}\d{1,3}:)?(\d+)(?::(\d+))?(?:/\w+)?")


@dataclass(frozen=True)
class EnvVar:
    """One variable of an example env file."""

    name: str
    description: str | None = None
    example: str | None = None  # None when absent, too long, or secret-looking


@dataclass
class DockerInfo:
    """What the Docker files of a project tell us."""

    dockerfile: str | None = None
    compose_file: str | None = None
    base_images: list[str] = field(default_factory=list)
    ports: list[str] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    compose_commands: list[str] = field(default_factory=list)
    image_commands: list[str] = field(default_factory=list)


# --- Docker ----------------------------------------------------------------------


def detect_docker(root: Path, name: str, env_file: str | None = None) -> DockerInfo | None:
    """Read Dockerfile and Compose file at the project root. None when there are none."""
    info = DockerInfo()
    if (root / "Dockerfile").is_file():
        info.dockerfile = "Dockerfile"
        _read_dockerfile(root / "Dockerfile", info)
    for candidate in _COMPOSE_FILES:
        if (root / candidate).is_file():
            info.compose_file = candidate
            build = _read_compose(root / candidate, info)
            info.compose_commands = [f"docker compose up {'--build ' if build else ''}-d"]
            break
    if info.dockerfile is None and info.compose_file is None:
        return None

    if info.dockerfile and not info.compose_file:
        tag = re.sub(r"[^a-z0-9._-]+", "-", name.lower()).strip("-.") or "app"
        publish = "".join(f" -p {p}:{p}" for p in info.ports[:3] if p.isdigit())
        env = " --env-file .env" if env_file else ""
        info.image_commands = [f"docker build -t {tag} .", f"docker run --rm{publish}{env} {tag}"]
    return info


def _read_dockerfile(path: Path, info: DockerInfo) -> None:
    try:
        text = read_text(path).replace("\\\n", " ")  # join continued lines
    except ParseError:
        return
    stages: set[str] = set()
    for line in text.splitlines():
        line = line.strip()
        if from_ := re.match(r"FROM\s+(?:--\S+\s+)*(\S+)(?:\s+AS\s+(\S+))?", line, re.IGNORECASE):
            image, stage = from_.group(1), from_.group(2)
            usable = image.lower() != "scratch" and image not in stages and "$" not in image
            if usable and image not in info.base_images:
                info.base_images.append(image)
            if stage:
                stages.add(stage)
        elif line.upper().startswith("EXPOSE "):
            for token in line.split()[1:]:
                port = token.removesuffix("/tcp")
                if re.fullmatch(r"\d+(/udp)?", port) and port not in info.ports:
                    info.ports.append(port)


def _read_compose(path: Path, info: DockerInfo) -> bool:
    """Tiny indentation-based reader (no YAML dependency). Returns True if a service builds."""
    try:
        lines = read_text(path).splitlines()
    except ParseError:
        return False
    in_services, in_ports, builds = False, False, False
    service_indent: int | None = None
    property_indent: int | None = None
    service: str | None = None
    for raw in lines:
        line = raw.split(" #")[0].rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if indent == 0:
            in_services = stripped == "services:"
            service, in_ports = None, False
            continue
        if not in_services:
            continue
        service_indent = indent if service_indent is None else service_indent
        if indent == service_indent and stripped.endswith(":"):
            service = stripped[:-1].strip("'\"")
            info.services.append(service)
            property_indent, in_ports = None, False
        elif service is not None and indent > service_indent:
            if stripped.startswith("- "):
                if in_ports:
                    _add_compose_port(stripped[2:].strip().strip("'\""), info)
                continue
            property_indent = indent if property_indent is None else property_indent
            if indent == property_indent:
                key, _, inline = stripped.partition(":")
                in_ports = key == "ports" and not inline.strip()
                builds = builds or key == "build"
                if key == "ports" and inline.strip().startswith("["):
                    for item in inline.strip().strip("[]").split(","):
                        _add_compose_port(item.strip().strip("'\""), info)
    return builds


def _add_compose_port(spec: str, info: DockerInfo) -> None:
    if (match := _PORT.fullmatch(spec)) is None:
        return
    published = match.group(1)  # "8080:80" -> 8080 ; "80" -> 80
    if published not in info.ports:
        info.ports.append(published)


# --- Environment variables -------------------------------------------------------


def detect_env(root: Path) -> tuple[str | None, list[EnvVar]]:
    """Variables documented by the first example env file found."""
    for filename in ENV_EXAMPLE_FILES:
        path = root / filename
        if path.is_file():
            try:
                return filename, parse_env_example(read_text(path))
            except ParseError:
                return filename, []
    return None, []


_HARMLESS_PASSWORDS = {"pass", "password", "postgres", "root", "user", "admin", "secret"}


def _looks_secret(name: str, value: str) -> bool:
    if _SECRET_NAME.search(name) and not _PLACEHOLDER.match(value):
        return True
    credentials = re.search(r"://[^/:@\s]+:([^/@\s]+)@", value)  # scheme://user:password@host
    if credentials:
        password = credentials.group(1)
        return password.lower() not in _HARMLESS_PASSWORDS and not _PLACEHOLDER.match(password)
    return False


def parse_env_example(text: str) -> list[EnvVar]:
    """Parse `KEY=value` lines; comments right above a variable describe it."""
    variables: list[EnvVar] = []
    seen: set[str] = set()
    comment: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            comment = []
            continue
        if line.startswith("#"):
            if _COMMENTED_ASSIGNMENT.match(line):
                comment = []  # a disabled variable, not a description
            else:
                comment.append(line.lstrip("#").strip())
            continue
        line = line.removeprefix("export ").strip()
        name, sep, value = line.partition("=")
        name = name.strip()
        if not sep or not _NAME.fullmatch(name) or name in seen:
            comment = []
            continue
        seen.add(name)
        value = value.strip()
        inline = None
        if value[:1] in ("'", '"'):  # quoted: the value ends at the closing quote
            end = value.find(value[0], 1)
            if end != -1:
                rest = value[end + 1 :]
                inline = rest.split("#", 1)[1].strip() if "#" in rest else None
                value = value[1:end]
        elif " #" in value:
            value, _, inline = value.partition(" #")
        value = value.strip()
        description = " ".join(c for c in comment if c) or (inline or "").strip() or None
        keep = value and len(value) <= _MAX_VALUE_LENGTH and not _looks_secret(name, value)
        variables.append(EnvVar(name, description, value if keep else None))
        comment = []
    return variables


@dataclass(frozen=True)
class CiSystem:
    """A continuous-integration setup found in the project."""

    provider: str  # "GitHub Actions", "GitLab CI", ...
    files: list[str] = field(default_factory=list)
    workflows: list[tuple[str, str]] = field(default_factory=list)  # (file name, display name)


_CI_FILES = (
    ("GitLab CI", ".gitlab-ci.yml"),
    ("CircleCI", ".circleci/config.yml"),
    ("Travis CI", ".travis.yml"),
    ("Azure Pipelines", "azure-pipelines.yml"),
    ("Jenkins", "Jenkinsfile"),
)
_MAX_WORKFLOWS = 3
_WORKFLOW_NAME = re.compile(r"^name:[ \t]*(.+?)[ \t]*$", re.MULTILINE)


def _workflow_title(text: str, fallback: str) -> str:
    match = _WORKFLOW_NAME.search(text)
    title = match.group(1).split(" #")[0].strip().strip("\"'") if match else ""
    title = re.sub(r"[\[\]\r\n]", "", title)
    return title[:40] or fallback


def detect_ci(root: Path) -> list[CiSystem]:
    """Find CI configuration files. Only file names and workflow titles are read."""
    found: list[CiSystem] = []
    folder = root / ".github" / "workflows"
    try:
        names = sorted(
            f.name for f in folder.iterdir() if f.suffix in (".yml", ".yaml") and f.is_file()
        )
    except OSError:
        names = []
    if names:
        workflows = []
        for name in names[:_MAX_WORKFLOWS]:
            try:
                title = _workflow_title(read_text(folder / name), Path(name).stem)
            except ParseError:
                title = Path(name).stem
            workflows.append((name, title))
        found.append(
            CiSystem("GitHub Actions", [f".github/workflows/{n}" for n in names], workflows)
        )
    for provider, relative in _CI_FILES:
        if (root / relative).is_file():
            found.append(CiSystem(provider, [relative]))
    return found
