import pytest

from readmeforge.git_utils import read_remote_url
from readmeforge.license_utils import detect_license, identify_license, normalize_license_name
from readmeforge.textutils import normalize_repo_url

MIT = """MIT License

Copyright (c) 2026 Jane Doe <jane@example.org>

Permission is hereby granted, free of charge, to any person obtaining a copy
"""
APACHE = "                                 Apache License\n                           Version 2.0, January 2004\n"
GPL3 = (
    "                    GNU GENERAL PUBLIC LICENSE\n                       Version 3, 29 June 2007\n"
    + "x" * 800
    + "\nuse the GNU Lesser General Public License instead of this License. GNU Affero General Public License"
)
LGPL3 = "GNU LESSER GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n"
BSD3 = (
    "Redistribution and use in source and binary forms, with or without modification, are permitted\n"
    "Neither the name of the copyright holder nor the names of its contributors"
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (MIT, "MIT"),
        (APACHE, "Apache-2.0"),
        (GPL3, "GPL-3.0"),  # mentions LGPL/AGPL later, but its title says GPL
        (LGPL3, "LGPL-3.0"),
        (BSD3, "BSD-3-Clause"),
        ("This is free and unencumbered software released into the public domain.", "Unlicense"),
        ("All rights reserved. Do whatever I say.", None),
    ],
)
def test_identify_license(text, expected):
    assert identify_license(text) == expected


def test_detect_license_file_with_holder(tmp_path):
    (tmp_path / "LICENSE").write_text(MIT)
    info = detect_license(tmp_path)
    assert (info.spdx, info.filename, info.holder) == ("MIT", "LICENSE", "Jane Doe")


@pytest.mark.parametrize("name", ["LICENSE.md", "LICENSE.txt", "LICENCE", "COPYING", "license"])
def test_license_file_name_variants(tmp_path, name):
    (tmp_path / name).write_text(MIT)
    assert detect_license(tmp_path).spdx == "MIT"


def test_unrecognised_license_file(tmp_path):
    (tmp_path / "LICENSE").write_text("Custom terms.")
    info = detect_license(tmp_path)
    assert info.spdx == "" and info.filename == "LICENSE"


def test_no_license_file(tmp_path):
    assert detect_license(tmp_path) is None


def test_normalize_license_name():
    assert normalize_license_name("MIT License") == "MIT"
    assert normalize_license_name("Apache License, Version 2.0") == "Apache-2.0"
    assert normalize_license_name("MIT OR Apache-2.0") == "MIT OR Apache-2.0"
    assert normalize_license_name("  ") is None and normalize_license_name(None) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("git@github.com:jane/repo.git", "https://github.com/jane/repo"),
        ("https://github.com/jane/repo.git", "https://github.com/jane/repo"),
        ("https://ghp_SECRET123@github.com/jane/repo.git", "https://github.com/jane/repo"),
        ("https://user:pass@gitlab.com/g/r/", "https://gitlab.com/g/r"),
        ("ssh://git@host.org:2222/team/repo.git", "https://host.org/team/repo"),
        ("git+https://github.com/jane/repo.git", "https://github.com/jane/repo"),
        ("github:jane/repo", "https://github.com/jane/repo"),
        ("jane/repo", "https://github.com/jane/repo"),
        ("http://git.local:8080/x/y.git", "http://git.local:8080/x/y"),
        ("/srv/git/repo.git", None),
        ("", None),
    ],
)
def test_normalize_repo_url(raw, expected):
    assert normalize_repo_url(raw) == expected


def write_git_config(project, body):
    git = project / ".git"
    git.mkdir()
    (git / "config").write_text(body)


def test_remote_url_prefers_origin(tmp_path):
    write_git_config(
        tmp_path,
        '[core]\n\tbare = false\n[remote "backup"]\n\turl = git@a.org:x/backup.git\n'
        '[remote "origin"]\n\turl = https://token@github.com/jane/repo.git\n'
        "\tfetch = +refs/heads/*:refs/remotes/origin/*\n",
    )
    assert read_remote_url(tmp_path) == "https://github.com/jane/repo"


def test_remote_url_falls_back_to_first_remote(tmp_path):
    write_git_config(tmp_path, '[remote "up"]\n\turl = git@github.com:a/b.git\n')
    assert read_remote_url(tmp_path) == "https://github.com/a/b"


def test_remote_url_none_without_git_or_remote(tmp_path):
    assert read_remote_url(tmp_path) is None
    write_git_config(tmp_path, "[core]\n\tbare = false\n")
    assert read_remote_url(tmp_path) is None


def test_remote_url_found_from_subfolder(tmp_path):
    write_git_config(tmp_path, '[remote "origin"]\n\turl = git@github.com:a/mono.git\n')
    sub = tmp_path / "packages" / "app"
    sub.mkdir(parents=True)
    assert read_remote_url(sub) == "https://github.com/a/mono"


def test_remote_url_from_gitdir_file(tmp_path):
    real = tmp_path / "store"
    real.mkdir()
    (real / "config").write_text('[remote "origin"]\n\turl = git@github.com:a/wt.git\n')
    project = tmp_path / "wt"
    project.mkdir()
    (project / ".git").write_text(f"gitdir: {real}\n")
    assert read_remote_url(project) == "https://github.com/a/wt"
