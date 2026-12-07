"""Command-line entry point (Typer + Rich)."""

import contextlib
import difflib
import json
import shutil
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
from readmeforge.ai import AiError, build_request, enhance
from readmeforge.analyzer import analyze
from readmeforge.errors import ReadmeforgeError
from readmeforge.models import ProjectInfo
from readmeforge.renderer import render
from readmeforge.updater import detect_language, read_meta, update_readme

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
    es = "es"
    de = "de"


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
        str,
        typer.Option(
            "--template",
            help="minimal, standard or detailed - or the path of your own Jinja2 template.",
        ),
    ] = "standard",
    no_markers: Annotated[
        bool,
        typer.Option(
            "--no-markers",
            help="Do not add the invisible comments that let `update` refresh sections later.",
        ),
    ] = False,
    ai: Annotated[
        bool,
        typer.Option(
            "--ai",
            help="Let Claude write the description and the features (sends metadata, see README).",
        ),
    ] = False,
    ai_model: Annotated[
        str | None,
        typer.Option("--ai-model", help="Claude model for --ai.", show_default="claude-opus-5-5"),
    ] = None,
    show_prompt: Annotated[
        bool,
        typer.Option(
            "--show-prompt",
            help="Print exactly what --ai would send, then stop. Sends nothing.",
        ),
    ] = False,
) -> None:
    """Generate a README.md for the project in PATH."""
    try:
        info = analyze(path)
        if not _run_ai(info, lang.value, ai, ai_model, show_prompt):
            return
        markdown = render(info, template, lang.value, markers=not no_markers)
    except (ReadmeforgeError, ValueError) as exc:
        raise _fail(str(exc)) from exc

    for warning in info.warnings:
        errors.print(f"[yellow]Warning:[/] {escape(warning)}", soft_wrap=True)
    target = output if output is not None else info.path / "README.md"

    if dry_run:
        _show_markdown(markdown)
        errors.print(
            f"[dim]Dry run: nothing written (would write {escape(str(target))}).[/]", soft_wrap=True
        )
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
    console.print(f"[green]✔[/] Wrote [bold]{escape(str(target))}[/]", soft_wrap=True)


_STATUS_STYLE = {
    "updated": "[green]updated[/]",
    "unchanged": "[dim]unchanged[/]",
    "kept": "[cyan]kept[/] [dim](your own version)[/]",
    "missing": "[yellow]missing[/]",
    "added": "[green]added[/]",
}


@app.command()
def update(
    path: Annotated[
        Path, typer.Argument(help="Project folder to analyze.", show_default="current folder")
    ] = Path("."),
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="README to update.", show_default="<PATH>/README.md"),
    ] = None,
    add_missing: Annotated[
        bool,
        typer.Option("--add-missing", help="Also insert generated sections your README lacks."),
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Apply without asking.")] = False,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Write nothing; exit with code 1 if the README is out of date (for CI).",
        ),
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would change, write nothing.")
    ] = False,
    lang: Annotated[
        Lang | None,
        typer.Option("--lang", help="Language of the sections.", show_default="from the README"),
    ] = None,
    template: Annotated[
        str | None,
        typer.Option("--template", help="Template to use.", show_default="from the README"),
    ] = None,
    ai: Annotated[
        bool,
        typer.Option(
            "--ai",
            help="Let Claude write the description and the features (sends metadata, see README).",
        ),
    ] = False,
    ai_model: Annotated[
        str | None,
        typer.Option("--ai-model", help="Claude model for --ai.", show_default="claude-opus-5-5"),
    ] = None,
    show_prompt: Annotated[
        bool,
        typer.Option(
            "--show-prompt",
            help="Print exactly what --ai would send, then stop. Sends nothing.",
        ),
    ] = False,
) -> None:
    """Refresh the generated parts of an existing README and keep everything you wrote.

    Only the blocks wrapped in <!-- readmeforge:start ... --> markers are rewritten.
    Remove the two marker lines around a section to take it over for good.
    """
    try:
        info = analyze(path)
    except ReadmeforgeError as exc:
        raise _fail(str(exc)) from exc
    target = output if output is not None else info.path / "README.md"
    if not target.is_file():
        raise _fail(f"No README at {target}. Create one first with: readmeforge generate {path}")

    existing, crlf = _read_text(target)
    meta = read_meta(existing)
    chosen_template = template or meta.get("template") or "standard"
    if chosen_template == "custom":
        raise _fail("This README came from a custom template: pass it again with --template PATH.")
    chosen_lang = lang.value if lang else meta.get("lang") or detect_language(existing)
    try:
        if not _run_ai(info, chosen_lang, ai, ai_model, show_prompt):
            return
        generated = render(info, chosen_template, chosen_lang)
    except ValueError as exc:
        raise _fail(str(exc)) from exc
    for warning in info.warnings:
        errors.print(f"[yellow]Warning:[/] {escape(warning)}", soft_wrap=True)

    result = update_readme(existing, generated, add_missing=add_missing)
    report = Table(title=escape(str(target)), title_justify="left", header_style="bold")
    report.add_column("Section")
    report.add_column("Status")
    for change in result.changes:
        report.add_row(change.key, _STATUS_STYLE[change.status])
    errors.print(report)
    missing = [c.key for c in result.changes if c.status == "missing"]
    if missing:
        errors.print(f"[dim]Not in your README: {', '.join(missing)}. Use --add-missing to add.[/]")

    if not result.changed:
        errors.print("[green]✔[/] Already up to date.")
        return
    diff = "".join(
        difflib.unified_diff(
            existing.splitlines(keepends=True),
            result.text.splitlines(keepends=True),
            fromfile=str(target),
            tofile=f"{target} (updated)",
        )
    )
    _show_diff(diff)
    if check:
        errors.print("[red]✘[/] The README is out of date. Run: readmeforge update")
        raise typer.Exit(code=1)
    if dry_run:
        errors.print("[dim]Dry run: nothing written.[/]")
        return
    if not yes:
        try:
            apply = typer.confirm("Apply these changes?", default=False)
        except typer.Abort:
            apply = False
            errors.print("[dim]No answer given. Use --yes to apply without asking.[/]")
        if not apply:
            errors.print("Nothing written.")
            raise typer.Exit(code=1)
    _write_atomic(target, result.text, crlf)
    console.print(f"[green]✔[/] Updated [bold]{escape(str(target))}[/]", soft_wrap=True)


def _run_ai(info: ProjectInfo, lang: str, ai: bool, model: str | None, show_prompt: bool) -> bool:
    """Fill `info` with Claude's text. Returns False when the command should stop here.

    A failure never blocks the command: the README is simply built without the AI text.
    """
    if show_prompt:
        sys.stdout.write(build_request(info, lang, model).preview())
        return False
    if not ai:
        return True
    errors.print(
        "[dim]AI: sending project metadata (names, scripts, file list - no file contents) "
        "to the Claude API. Use --show-prompt to see it.[/]",
        soft_wrap=True,
    )
    try:
        with errors.status("Asking Claude..."):
            enhance(info, lang, model)
    except AiError as exc:
        errors.print(f"[yellow]AI skipped:[/] {escape(str(exc))}", soft_wrap=True)
    return True


def _read_text(path: Path) -> tuple[str, bool]:
    """Read a README as UTF-8 and remember whether it used Windows line endings."""
    try:
        raw = path.read_bytes().decode("utf-8")
    except OSError as exc:
        raise _fail(f"Cannot read {path}: {exc.strerror or exc}") from exc
    except UnicodeDecodeError as exc:
        raise _fail(f"{path} is not UTF-8 text.") from exc
    return raw.replace("\r\n", "\n"), "\r\n" in raw


def _write_atomic(path: Path, text: str, crlf: bool) -> None:
    """Write next to the file, then rename: a crash never leaves a half-written README."""
    data = (text.replace("\n", "\r\n") if crlf else text).encode("utf-8")
    temp = path.with_name(path.name + ".tmp")
    try:
        temp.write_bytes(data)
        shutil.copymode(path, temp)
        temp.replace(path)
    except OSError as exc:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)
        raise _fail(f"Cannot write {path}: {exc.strerror or exc}") from exc


def _show_diff(diff: str) -> None:
    if sys.stdout.isatty():
        console.print(Syntax(diff, "diff", word_wrap=True, background_color="default"))
    else:
        sys.stdout.write(diff)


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


def _docker_summary(info: ProjectInfo) -> str | None:
    docker = info.docker
    if docker is None:
        return None
    parts = [f for f in (docker.dockerfile, docker.compose_file) if f]
    text = ", ".join(parts)
    if docker.services:
        text += f"; services: {', '.join(docker.services)}"
    if docker.ports:
        text += f"; ports: {', '.join(docker.ports)}"
    return escape(text)


def _ci_summary(info: ProjectInfo) -> str | None:
    if not info.ci:
        return None
    return escape(", ".join(system.provider for system in info.ci))


def _env_summary(info: ProjectInfo) -> str | None:
    if not info.env_file:
        return None
    return escape(f"{info.env_file} ({len(info.env_vars)} variables)")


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
        ("Docker", _docker_summary(info) or missing),
        ("Env file", _env_summary(info) or missing),
        ("CI", _ci_summary(info) or missing),
        ("Packages", f"{len(info.packages)} in this monorepo" if info.packages else missing),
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
