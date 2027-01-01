"""VA401 verify-time-network: the verifier downloads or installs while it grades.

A fetch at verify time makes the verdict depend on a package index, a mirror or a web site
being up and unchanged, and it fails outright when the verifier runs without network.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator

from verifier_audit.loader import SourceFile, Task
from verifier_audit.model import Finding, Rule, Severity
from verifier_audit.rules._common import (
    external_urls,
    is_external_host,
    shell_logical_lines,
    url_host,
)

_SEP = r"(?:^|[\s;&|(`!]|\$\()"
# Install and fetch commands. Each is reported unless an offline flag is on the same line.
_INSTALLS = [
    re.compile(_SEP + r"(?:sudo\s+)?(?:pip(?:3(?:\.\d+)?)?|python3?(?:\.\d+)?\s+-m\s+pip)"
               r"\s+(?:install|download)\b"),
    re.compile(_SEP + r"uv\s+(?:pip\s+install|add|sync|tool\s+install)\b"),
    re.compile(_SEP + r"uv\s+run\b[^;&|]*\s--with\b"),
    re.compile(_SEP + r"uvx\s"),
    re.compile(_SEP + r"(?:npm\s+(?:install|i|ci|add)|(?:yarn|pnpm)\s+(?:install|add))\b"),
    re.compile(_SEP + r"(?:sudo\s+)?apt(?:-get)?\s+(?:-\S+\s+)*(?:install|update)\b"),
    re.compile(_SEP + r"(?:apk\s+add|(?:conda|mamba|micromamba)\s+install|gem\s+install)\b"),
    re.compile(_SEP + r"(?:cargo\s+install|go\s+(?:install|get)|go\s+mod\s+download)\b"),
]  # fmt: skip
_OFFLINE = re.compile(r"--no-index\b|--offline\b|--frozen-lockfile\s+--offline|UV_OFFLINE=1")
_FETCH = re.compile(_SEP + r"(?P<tool>curl|wget|git\s+clone)\b")
_PIPE_TO_SHELL = re.compile(r"\|\s*(?:sudo\s+)?(?:ba|z)?sh\b")
# `echo "running pnpm install"` prints a message; it does not install anything.
_MESSAGE = re.compile(r"^\s*(?:echo|printf|log|info|warn|die|fail)\b")
_SUBSHELL = re.compile(r"\$\(|`")
# The same commands written as Python subprocess argument lists.
_LIST_INSTALL = re.compile(
    r"[\"'](?:pip3?|uv|npm|apt-get|apt)[\"']\s*,\s*(?:[\"'](?:-m|pip)[\"']\s*,\s*)*"
    r"[\"'](?:install|ci|add)[\"']"
    r"|[\"']\s*(?:pip3?|uv\s+pip|npm|apt-get|apt)\s+(?:install|ci)\b"
)
_LIST_FETCH = re.compile(r"[\"'](?:curl|wget)[\"']")

_HTTP_VERBS = {
    "get", "post", "put", "patch", "delete", "head", "options", "request", "stream",
    "urlopen", "Request", "urlretrieve", "fetch", "goto",
}  # fmt: skip


def _shell_hits(source: SourceFile) -> Iterator[tuple[int, str]]:
    for line, code in shell_logical_lines(list(source.code_lines())):
        if _OFFLINE.search(code) or (_MESSAGE.match(code) and not _SUBSHELL.search(code)):
            continue
        hit = None
        for pattern in _INSTALLS:
            match = pattern.search(code)
            if match:
                hit = match.group(0)
                break
        if hit is None:
            fetch = _FETCH.search(code)
            if fetch:
                urls = external_urls(code[fetch.start() :])
                if urls:
                    hit = f"{fetch.group('tool')} {urls[0]}"
                elif _PIPE_TO_SHELL.search(code[fetch.end() :]):
                    hit = f"{fetch.group('tool')} ... | sh"
        if hit:
            yield line, " ".join(hit.strip(" \t;&|(`!$").split())


def _http_call(call: ast.Call, name: str) -> bool:
    last = call.func.attr if isinstance(call.func, ast.Attribute) else name.rsplit(".", 1)[-1]
    return last in _HTTP_VERBS


def _python_hits(source: SourceFile) -> Iterator[tuple[int, str]]:
    module = source.module
    if module is not None:
        for call, name in module.calls():
            if not _http_call(call, name):
                continue
            candidates = list(call.args[:2]) + [k.value for k in call.keywords if k.arg == "url"]
            for node in candidates:
                prefix = module.text_prefix(node)
                if prefix and is_external_host(url_host(prefix)):
                    yield call.lineno, f"{name or 'call'}({prefix!r})"
                    break
    for line, code in source.code_lines():
        match = _LIST_INSTALL.search(code)
        if match:
            yield line, match.group(0)
        elif _LIST_FETCH.search(code):
            urls = external_urls(code)
            if urls:
                yield line, f"curl/wget {urls[0]}"


def _javascript_hits(source: SourceFile) -> Iterator[tuple[int, str]]:
    for line, code in source.code_lines():
        if re.search(r"\b(?:fetch|axios\.\w+|https?\.(?:get|request))\s*\(", code):
            urls = external_urls(code)
            if urls:
                yield line, f"fetch {urls[0]}"


def check(task: Task) -> Iterator[Finding]:
    for source in task.grading_files:
        if source.language == "shell":
            hits = _shell_hits(source)
        elif source.language == "python":
            hits = _python_hits(source)
        else:
            hits = _javascript_hits(source)
        reported: set[int] = set()
        for line, text in hits:
            if line in reported:
                continue
            reported.add(line)
            yield RULE.finding(
                task,
                source,
                line,
                f"`{text}` reaches the network while grading; the verdict then depends on a "
                "remote service, and it fails when the verifier has no network.",
            )


RULE = Rule(
    id="VA401",
    name="verify-time-network",
    severity=Severity.WARNING,
    description="Grading code downloads, installs or calls a remote host at verify time.",
    hint="Bake dependencies and data into tests/Dockerfile (or the environment image) at build "
    "time.",
    check=check,
)
