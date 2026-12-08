"""Small helpers shared by several rules."""

from __future__ import annotations

import ipaddress
import posixpath
import re
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from verifier_audit.loader import Task

# Directories the agent can write to during its run. /tests and /opt belong to the verifier.
AGENT_PATH = re.compile(r"^/(?:app|workspace|tmp|home|root)(?:/|$)")
URL = re.compile(r"\b(?:https?|ftp)://([^/\s'\"`)\]}>,;]+)")


def is_agent_path(text: str | None) -> bool:
    return bool(text) and bool(AGENT_PATH.match(text))


_SEPARATE_WORKDIRS = re.compile(r"^/(?:app|workspace)(?:/|$)")


def agent_writable(task: Task, path: str | None) -> bool:
    """Whether the agent can control the file or directory `path` when grading runs.

    In a shared verifier, that is anything under /app, /workspace, /tmp, /home or /root. In a
    separate verifier the container starts fresh: the agent controls the declared artifacts
    (and a directory that directly holds one), plus /app and /workspace content the verifier
    may rebuild from them, except files that tests/Dockerfile itself copies into the image.
    """
    if not path or not path.startswith("/"):
        return False
    path = posixpath.normpath(path)
    if not task.separate_verifier:
        return is_agent_path(path)
    for artifact in task.artifact_paths:
        if path == artifact or path.startswith(artifact + "/"):
            return True
        if posixpath.dirname(artifact) == path:
            return True
    if path in task.verifier_image_files:
        return False
    return bool(_SEPARATE_WORKDIRS.match(path))


def url_host(url: str) -> str | None:
    """The host of an http(s) URL, or None when it is not a URL or the host is not literal."""
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return None
    if not host or any(char in host for char in "{}$%<>"):
        return None
    return host


def is_external_host(host: str | None) -> bool:
    """True for a dotted public name or address. Localhost, loopback, unspecified addresses and
    dot-less names (compose service names) are local."""
    if not host:
        return False
    host = host.strip("[]").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "." in host
    return not (address.is_loopback or address.is_unspecified or address.is_private)


def external_urls(text: str) -> list[str]:
    """URLs in `text` whose host is external."""
    found = []
    for match in URL.finditer(text):
        url = match.group(0)
        if is_external_host(url_host(url)):
            found.append(url)
    return found


def shell_logical_lines(code_lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Join lines ending in a backslash; each logical line keeps the number of its first line."""
    joined: list[tuple[int, str]] = []
    start: int | None = None
    parts: list[str] = []
    for number, code in code_lines:
        stripped = code.rstrip()
        if start is None:
            start = number
        if stripped.endswith("\\"):
            parts.append(stripped[:-1])
            continue
        parts.append(stripped)
        joined.append((start, " ".join(parts)))
        start, parts = None, []
    if parts and start is not None:
        joined.append((start, " ".join(parts)))
    return joined


def short(text: str, width: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 3] + "..."
