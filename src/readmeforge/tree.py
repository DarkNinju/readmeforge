"""Walk a project while skipping noise, and draw a simplified file tree."""

from __future__ import annotations

from collections.abc import Iterator
from fnmatch import fnmatch
from pathlib import Path

from readmeforge.gitignore import GitIgnore

IGNORED_DIRS = frozenset(
    {
        ".git", ".hg", ".svn", "node_modules", "venv", ".venv", "env", "__pycache__",
        "dist", "build", "target", "out", ".idea", ".vscode", ".mypy_cache", ".pytest_cache",
        ".ruff_cache", ".tox", ".nox", ".next", ".nuxt", ".cache", ".gradle", "coverage",
        "htmlcov", "vendor", ".terraform",
    }
)  # fmt: skip
IGNORED_PATTERNS = ("*.egg-info", "*.pyc", ".DS_Store", "Thumbs.db", ".env", ".env.local")


def _skip(name: str, relative: str, is_dir: bool, gitignore: GitIgnore) -> bool:
    if is_dir and name in IGNORED_DIRS:
        return True
    if any(fnmatch(name, pattern) for pattern in IGNORED_PATTERNS):
        return True
    return gitignore.is_ignored(relative, is_dir)


def list_entries(
    directory: Path, root: Path, gitignore: GitIgnore
) -> tuple[list[Path], list[Path]]:
    """Return (folders, files) of a directory, sorted, noise removed. Never raises on I/O errors."""
    gitignore.load_directory(directory, root)
    try:
        children = sorted(directory.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return [], []
    folders: list[Path] = []
    files: list[Path] = []
    for child in children:
        try:
            is_dir = child.is_dir() and not child.is_symlink()  # never follow symlinked folders
        except OSError:
            continue
        relative = child.relative_to(root).as_posix()
        if _skip(child.name, relative, is_dir, gitignore):
            continue
        (folders if is_dir else files).append(child)
    return folders, files


def walk_files(root: Path, gitignore: GitIgnore, limit: int = 5000) -> Iterator[Path]:
    """Yield project files breadth-first, stopping after `limit` files."""
    count = 0
    pending = [root]
    while pending:
        folders, files = list_entries(pending.pop(0), root, gitignore)
        pending.extend(folders)
        for file in files:
            yield file
            count += 1
            if count >= limit:
                return


def build_tree(
    root: Path,
    gitignore: GitIgnore | None = None,
    max_depth: int = 3,
    max_entries: int = 12,
    max_lines: int = 60,
) -> str:
    """Draw the project tree with box characters, e.g. for a README code block.

    README.md is always listed at the root, even before it exists, so that the tree does not
    change the moment the generated README is written.
    """
    gitignore = gitignore or GitIgnore()
    lines = [f"{root.name}/"]

    def render(directory: Path, prefix: str, depth: int) -> None:
        folders, files = list_entries(directory, root, gitignore)
        if directory == root and not any(f.name == "README.md" for f in files):
            files = sorted([*files, root / "README.md"], key=lambda p: p.name.lower())
        items = folders + files
        shown = items[:max_entries]
        hidden = len(items) - len(shown)
        for index, child in enumerate(shown):
            last = index == len(shown) - 1 and hidden == 0
            is_folder = child in folders
            lines.append(
                f"{prefix}{'└── ' if last else '├── '}{child.name}{'/' if is_folder else ''}"
            )
            if is_folder and depth < max_depth:
                render(child, prefix + ("    " if last else "│   "), depth + 1)
        if hidden:
            lines.append(f"{prefix}└── … ({hidden} more)")

    render(root, "", 1)
    if len(lines) > max_lines:
        lines = [*lines[:max_lines], "…"]
    return "\n".join(lines)
