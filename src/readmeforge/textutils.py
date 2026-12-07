"""Text helpers shared by detectors and the Git reader."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

_HOSTS = {"github": "github.com", "gitlab": "gitlab.com", "bitbucket": "bitbucket.org"}
_SCP_LIKE = re.compile(r"^(?:[\w.-]+@)?([\w-]+(?:\.[\w-]+)+):(?!//)(.+)$")


def normalize_repo_url(raw: str | None) -> str | None:
    """Turn any Git remote spelling into a clean browsable URL, or None.

    Credentials (`https://token@host/...`) are always dropped so they can
    never leak into a generated README.
    """
    if not raw:
        return None
    url = raw.strip().removeprefix("git+")
    if not url:
        return None

    shorthand = re.fullmatch(r"(github|gitlab|bitbucket):([\w.-]+/[\w.-]+)", url)
    if shorthand:
        url = f"https://{_HOSTS[shorthand.group(1)]}/{shorthand.group(2)}"
    elif re.fullmatch(r"[\w.-]+/[\w.-]+", url):  # npm "user/repo" shorthand
        url = f"https://github.com/{url}"
    elif "://" not in url:
        scp = _SCP_LIKE.match(url)  # git@github.com:user/repo.git
        if not scp:
            return None
        url = f"https://{scp.group(1)}/{scp.group(2)}"
    else:
        parts = urlsplit(url)
        host = parts.hostname
        if not host:
            return None
        if parts.scheme in ("http", "https"):
            port = f":{parts.port}" if parts.port else ""
            url = f"{parts.scheme}://{host}{port}{parts.path}"
        else:  # ssh://, git://
            url = f"https://{host}{parts.path}"

    return url.rstrip("/").removesuffix(".git").rstrip("/") or None


def strip_contact(person: str) -> str:
    """'Jane Doe <jane@x.org> (https://x.org)' -> 'Jane Doe'."""
    return re.sub(r"\s*[<(].*?[>)]", "", person).strip()


def join_people(people: list[str]) -> str | None:
    """Join a list of authors, dropping empties and duplicates."""
    seen: list[str] = []
    for person in people:
        cleaned = strip_contact(person)
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return ", ".join(seen) or None
