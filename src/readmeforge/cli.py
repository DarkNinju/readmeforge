"""Command-line entry point (Typer + Rich)."""

import json
import sys
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console, Group
from rich.markup import escape
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from readmeforge import __version__
from readmeforge.analyzer import analyze
from readmeforge.errors import ReadmeforgeError
from readmeforge.models import ProjectInfo
from readmeforge.renderer import render

app = typer.Typer(
    name="readmeforge",
    help="Analyze a project folder and generate a clean, complete README.md - fully offline.",
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode="rich",
)
console = Console()
errors = Console(stderr=True)


class Lang(str, Enum):
    en = "en"
    fr = "fr"


class TemplateName(str, Enum):
    minimal = "minimal"
    standard = "standard"
    detailed = "detailed"


def _fail(message: str) -> typer.Exit:
    errors.print(f"[bold red]Error:[/] {escape(message)}", soft_wrap=True)
    return typer.Exit(code=1)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"readmeforge {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    """readmeforge: generate a README.md from what your project already says about itself."""


@app.command()
def generate(
    path: Annotated[
        Path, typer.Argument(help="Project folder to analyze.", show_default="current folder")
    ] = Path("."),
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="File to write.", show_default="<PATH>/README.md"),
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Overwrite an existing file without asking.")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print the result instead of writing a file.")
    ] = False,
    lang: Annotated[Lang, typer.Option("--lang", help="Language of the README.")] = Lang.en,
    template: Annotated[
        TemplateName, typer.Option("--template", help="How much the README contains.")
    ] = TemplateName.standard,
) -> None:
    """Generate a README.md for the project in PATH."""
    try:
        info = analyze(path)
        markdown = render(info, template.value, lang.value)
    except ReadmeforgeError as exc:
        raise _fail(str(exc)) from exc

    for warning in info.warnings:
        errors.print(f"[yellow]Warning:[/] {escape(warning)}", soft_wrap=True)
    target = output if output is not None else info.path / "README.md"

    if dry_run:
        _show_markdown(markdown)
        errors.print(f"[dim]Dry run: nothing written (would write {escape(str(target))}).[/]")
        return

    if target.is_dir():
        raise _fail(f"{target} is a folder, not a file.")
    if target.exists() and not force:
        try:
            overwrite = typer.confirm(f"{target} already exists. Overwrite?", default=False)
        except typer.Abort:
            overwrite = False
            errors.print("[dim]No answer given. Use --force to overwrite without asking.[/]")
        if not overwrite:
            errors.print("Nothing written.")
            raise typer.Exit(code=1)

    try:
        target.write_text(markdown, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise _fail(f"Cannot write {target}: {exc.strerror or exc}") from exc
    console.print(f"[green]✔[/] Wrote [bold]{escape(str(target))}[/]")


def _show_markdown(markdown: str) -> None:
    """Colourful in a terminal, byte-for-byte plain when piped."""
    if sys.stdout.isatty():
        console.print(Syntax(markdown, "markdown", word_wrap=True, background_color="default"))
    else:
        sys.stdout.write(markdown)


@app.command("analyze")
def analyze_command(
    path: Annotated[
        Path, typer.Argument(help="Project folder to analyze.", show_default="current folder")
    ] = Path("."),
    as_json: Annotated[
        bool, typer.Option("--json", help="Print the result as JSON (for scripts).")
    ] = False,
) -> None:
    """Show what was detected in PATH, without writing anything."""
    try:
        info = analyze(path)
    except ReadmeforgeError as exc:
        raise _fail(str(exc)) from exc

    if as_json:
        typer.echo(json.dumps(info.to_dict(), indent=2, ensure_ascii=False))
        return
    console.print(_summary(info))
    for warning in info.warnings:
        errors.print(f"[yellow]Warning:[/] {escape(warning)}", soft_wrap=True)


def _summary(info: ProjectInfo) -> Group:
    missing = "[dim]not detected[/]"

    def value(text: str | None) -> str:
        return escape(text) if text else missing

    license_text = value(info.license)
    if info.license_file:
        license_text += f" [dim]({escape(info.license_file)})[/]"
    rows = [
        ("Name", value(info.name)),
        ("Version", value(info.version)),
        ("Description", value(info.description)),
        ("Language", escape(info.language)),
        ("Ecosystems", escape(", ".join(info.ecosystems))),
        ("Project type", escape(info.project_type)),
        ("Requires", value(info.language_version)),
        ("Author", value(info.author)),
        ("License", license_text),
        ("Repository", value(info.repository)),
        ("Manifest files", escape(", ".join(info.manifest_files))),
    ]
    details = Table.grid(padding=(0, 2))
    details.add_column(style="bold cyan", no_wrap=True)
    details.add_column(overflow="fold")
    for label, text in rows:
        details.add_row(label, text)

    parts: list = [Panel(details, title=f"[bold]{escape(info.name)}[/]", title_align="left")]

    runtime, dev = info.runtime_dependencies, info.dev_dependencies
    deps = Table(
        title=f"Dependencies ({len(runtime)} runtime, {len(dev)} dev)", title_justify="left"
    )
    deps.add_column("Package")
    deps.add_column("Version")
    deps.add_column("Kind")
    for dep in (runtime + dev)[:15]:
        deps.add_row(escape(dep.name), escape(dep.version or "-"), "dev" if dep.dev else "runtime")
    if len(runtime) + len(dev) > 15:
        deps.caption = f"… and {len(runtime) + len(dev) - 15} more"
    if runtime or dev:
        parts.append(deps)

    commands = Table.grid(padding=(0, 2))
    commands.add_column(style="bold cyan", no_wrap=True)
    commands.add_column(overflow="fold")
    for label, items in (
        ("Install", info.install_commands),
        ("Usage", info.usage_commands),
        ("Test", info.test_commands),
    ):
        for item in items:
            commands.add_row(label, escape(item))
            label = ""
    for script in info.scripts:
        commands.add_row(
            "Script" if script is info.scripts[0] else "",
            escape(f"{script.name}: {script.command}"),
        )
    for entry in info.entry_points:
        commands.add_row("Entry point" if entry is info.entry_points[0] else "", escape(entry.name))
    parts.append(Panel(commands, title="Commands", title_align="left"))
    parts.append(Panel(escape(info.tree), title="Structure", title_align="left"))
    return Group(*parts)
