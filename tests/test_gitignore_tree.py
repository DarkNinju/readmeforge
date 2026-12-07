import pytest

from readmeforge.gitignore import GitIgnore
from readmeforge.tree import build_tree, walk_files


def test_gitignore_basic_patterns():
    gi = GitIgnore(
        ["*.log", "build/", "/secret.txt", "docs/**/*.tmp", "!keep.log", "# comment", ""]
    )
    assert gi.is_ignored("debug.log")
    assert gi.is_ignored("sub/dir/debug.log")  # unanchored: any depth
    assert not gi.is_ignored("keep.log")  # negation
    assert gi.is_ignored("build", is_dir=True)
    assert not gi.is_ignored("build", is_dir=False)  # "build/" only matches folders
    assert gi.is_ignored("secret.txt")
    assert not gi.is_ignored("sub/secret.txt")  # leading "/" anchors to the root
    assert gi.is_ignored("docs/a/b/x.tmp")
    assert not gi.is_ignored("src/main.py")


def test_gitignore_char_classes_and_escapes():
    gi = GitIgnore(["file[0-9].txt", r"\#notacomment", "a?c"])
    assert gi.is_ignored("file3.txt")
    assert not gi.is_ignored("filex.txt")
    assert gi.is_ignored("#notacomment")
    assert gi.is_ignored("abc") and not gi.is_ignored("ac")


def test_gitignore_missing_file_ignores_nothing(tmp_path):
    gi = GitIgnore.from_file(tmp_path / ".gitignore")
    assert not gi.is_ignored("anything")


def make_project(root):
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "src" / "pkg" / "core.py").write_text("")
    (root / "tests").mkdir()
    (root / "tests" / "test_core.py").write_text("")
    (root / "README.md").write_text("")
    (root / "main.py").write_text("")
    for noisy in (
        "node_modules/lib",
        ".git/objects",
        "venv/bin",
        "dist",
        "__pycache__",
        "x.egg-info",
    ):
        (root / noisy).mkdir(parents=True)
        (root / noisy / "junk.txt").write_text("")
    (root / "secrets.env").write_text("")
    (root / "out.log").write_text("")


def test_tree_skips_noise_and_respects_gitignore(tmp_path):
    project = tmp_path / "demo"
    project.mkdir()
    make_project(project)
    (project / ".gitignore").write_text("*.log\nsecrets.env\n")
    tree = build_tree(project, GitIgnore.from_file(project / ".gitignore"))
    assert tree.splitlines()[0] == "demo/"
    for hidden in (
        "node_modules",
        ".git/",
        "venv",
        "dist",
        "__pycache__",
        "egg-info",
        "out.log",
        "secrets.env",
    ):
        assert hidden not in tree
    assert "├── src/" in tree and "│   └── pkg/" in tree
    assert "core.py" in tree and "main.py" in tree
    assert tree.splitlines()[-1].startswith("└── ")


def test_tree_limits(tmp_path):
    for i in range(20):
        (tmp_path / f"f{i:02}.txt").write_text("")
    tree = build_tree(tmp_path, max_entries=5)
    assert "… (16 more)" in tree  # 20 files + the always-listed README.md - 5 shown
    deep = tmp_path / "a" / "b" / "c" / "d" / "e"
    deep.mkdir(parents=True)
    assert "e/" not in build_tree(tmp_path, max_depth=3, max_entries=50)


def test_tree_does_not_follow_symlinked_folders(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "inner.txt").write_text("")
    try:
        (tmp_path / "link").symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available here (Windows without developer mode)")
    tree = build_tree(tmp_path)
    assert tree.count("inner.txt") == 1


def test_walk_files_limit(tmp_path):
    for i in range(10):
        (tmp_path / f"{i}.py").write_text("")
    assert len(list(walk_files(tmp_path, GitIgnore(), limit=4))) == 4


def test_nested_gitignore_applies_only_inside_its_folder(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / ".gitignore").write_text("*.gen\n/local/\n")
    (tmp_path / "app" / "a.gen").write_text("")
    (tmp_path / "app" / "keep.txt").write_text("")
    (tmp_path / "app" / "local").mkdir()
    (tmp_path / "app" / "local" / "x").write_text("")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "b.gen").write_text("")
    (tmp_path / "root.gen").write_text("")
    tree = build_tree(tmp_path)
    assert "a.gen" not in tree and "local" not in tree  # ignored by app/.gitignore
    assert "keep.txt" in tree
    assert "b.gen" in tree and "root.gen" in tree  # app/.gitignore does not reach them


def test_deeper_gitignore_can_reinclude(tmp_path):
    (tmp_path / ".gitignore").write_text("*.log\n")
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / ".gitignore").write_text("!important.log\n")
    (tmp_path / "logs" / "important.log").write_text("")
    (tmp_path / "logs" / "noise.log").write_text("")
    tree = build_tree(tmp_path, GitIgnore.from_file(tmp_path / ".gitignore"))
    assert "important.log" in tree and "noise.log" not in tree


def test_nested_gitignore_also_filters_language_counting(tmp_path):
    (tmp_path / "gen").mkdir()
    (tmp_path / "gen" / ".gitignore").write_text("*\n")
    (tmp_path / "gen" / "huge.py").write_text("")
    (tmp_path / "ok.py").write_text("")
    names = {p.name for p in walk_files(tmp_path, GitIgnore())}
    assert "ok.py" in names and "huge.py" not in names


def test_readme_is_always_listed_even_before_it_exists(tmp_path):
    (tmp_path / "main.py").write_text("")
    before = build_tree(tmp_path)
    assert "README.md" in before
    (tmp_path / "README.md").write_text("")
    assert build_tree(tmp_path) == before  # the tree does not change once README.md is written


def test_real_env_files_are_never_listed(tmp_path):
    for name in (".env", ".env.local", ".env.example"):
        (tmp_path / name).write_text("")
    tree = build_tree(tmp_path)
    assert ".env.example" in tree
    assert ".env\n" not in tree + "\n" and ".env.local" not in tree
