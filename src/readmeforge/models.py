"""Data model shared by detectors, analyzer and renderer."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from readmeforge.extras import CiSystem, DockerInfo, EnvVar
    from readmeforge.workspaces import Package


@dataclass(frozen=True)
class Dependency:
    """A third-party dependency. `dev` marks test/build/lint-only dependencies."""

    name: str
    version: str | None = None
    dev: bool = False


@dataclass(frozen=True)
class Script:
    """A named command defined by the project (npm scripts, ...)."""

    name: str
    command: str


@dataclass(frozen=True)
class EntryPoint:
    """An executable exposed by the project (`name` is what the user types)."""

    name: str
    target: str = ""


@dataclass
class DetectionResult:
    """What a single detector found. Every field except the identity is optional."""

    ecosystem: str
    language: str
    name: str | None = None
    description: str | None = None
    version: str | None = None
    author: str | None = None
    license: str | None = None
    repository: str | None = None
    language_version: str | None = None
    project_type: str | None = None  # "cli" | "library" | "web" | "application"
    keywords: list[str] = field(default_factory=list)
    dependencies: list[Dependency] = field(default_factory=list)
    scripts: list[Script] = field(default_factory=list)
    entry_points: list[EntryPoint] = field(default_factory=list)
    install_commands: list[str] = field(default_factory=list)
    usage_commands: list[str] = field(default_factory=list)
    test_commands: list[str] = field(default_factory=list)
    manifest_files: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ProjectInfo:
    """Everything known about a project, merged from all detectors."""

    path: Path
    name: str
    language: str
    ecosystems: list[str] = field(default_factory=list)
    description: str | None = None
    version: str | None = None
    author: str | None = None
    license: str | None = None
    license_file: str | None = None
    repository: str | None = None
    language_version: str | None = None
    project_type: str = "application"
    keywords: list[str] = field(default_factory=list)
    dependencies: list[Dependency] = field(default_factory=list)
    scripts: list[Script] = field(default_factory=list)
    entry_points: list[EntryPoint] = field(default_factory=list)
    install_commands: list[str] = field(default_factory=list)
    usage_commands: list[str] = field(default_factory=list)
    test_commands: list[str] = field(default_factory=list)
    manifest_files: list[str] = field(default_factory=list)
    existing_files: list[str] = field(default_factory=list)
    tree: str = ""
    warnings: list[str] = field(default_factory=list)
    docker: DockerInfo | None = None
    env_file: str | None = None
    env_vars: list[EnvVar] = field(default_factory=list)
    packages: list[Package] = field(default_factory=list)
    ci: list[CiSystem] = field(default_factory=list)
    ai_description: str | None = None  # written by `--ai`, never overrides a manifest text
    ai_features: list[str] = field(default_factory=list)

    @property
    def runtime_dependencies(self) -> list[Dependency]:
        return [d for d in self.dependencies if not d.dev]

    @property
    def dev_dependencies(self) -> list[Dependency]:
        return [d for d in self.dependencies if d.dev]

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly view (used by `analyze --json`)."""
        from dataclasses import asdict

        data = asdict(self)
        data["path"] = str(self.path)
        return data
