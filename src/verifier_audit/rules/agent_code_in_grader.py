"""VA302 agent-code-in-grader: grading code loads agent-writable code into its own process.

Once code from /app (or another directory the agent could write) is imported into the
verifier's Python, it runs with the verifier's privileges and can patch the checks, write the
reward file, or exit early with success.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator

from verifier_audit.loader import SourceFile, Task
from verifier_audit.model import Finding, Rule, Severity
from verifier_audit.pyast import PyModule
from verifier_audit.rules._common import agent_writable, shell_logical_lines, short

# Canonical call name -> index of the path argument and its keyword name.
_LOADERS = {
    "sys.path.insert": (1, None),
    "sys.path.append": (0, None),
    "site.addsitedir": (0, "sitedir"),
    "importlib.util.spec_from_file_location": (1, "location"),
    "importlib.machinery.SourceFileLoader": (1, "path"),
    "runpy.run_path": (0, "path_name"),
}
_READERS = {"open", "io.open", "builtins.open"}
_READ_METHODS = {"read_text", "read_bytes", "open"}

# Text forms, for code embedded in strings and shell scripts. The one group that matches holds
# the loaded path.
_PATH = r"(?:str\()?(?:Path\()?\s*[\"'](/[^\"'\s)]*)"
_TEXT_LOADS = re.compile(
    r"sys\.path\.(?:insert\(\s*-?\d+\s*,|append\()\s*" + _PATH
    + r"|spec_from_file_location\([^)]*?,\s*" + _PATH
    + r"|SourceFileLoader\([^)]*?,\s*" + _PATH
    + r"|run_path\(\s*" + _PATH
    + r"|site\.addsitedir\(\s*" + _PATH
    + r"|\bexec\(\s*(?:compile\(\s*)?(?:open\(|Path\()\s*[\"'](/[^\"'\s)]*)"
)  # fmt: skip
_PIP_INSTALL = re.compile(
    r"(?P<pip>(?:\S*/)?(?:pip3?|python3?(?:\.\d+)?\s+-m\s+pip)|\buv\s+pip)\s+install\b"
    r"(?P<args>[^;&|]*)"
)
_SYSTEM_PREFIXES = {"", "/usr", "/usr/local", "/bin", "/usr/bin", "/usr/local/bin"}
_ISOLATED_INSTALL = re.compile(r"(?:^|\s)(?:--target|-t|--prefix|--root)(?:[=\s]|$)")
_PYTHONPATH = re.compile(r"\bPYTHONPATH=(?P<value>\"[^\"]*\"|'[^']*'|\S*)")


def _path_argument(call: ast.Call, name: str) -> ast.expr | None:
    index, keyword = _LOADERS[name]
    if len(call.args) > index:
        return call.args[index]
    return next((k.value for k in call.keywords if keyword and k.arg == keyword), None)


def _exec_source(module: PyModule, call: ast.Call) -> ast.expr | None:
    """For exec(open(P).read()), exec(compile(open(P).read(), ...)) or
    exec(Path(P).read_text()), the expression P."""
    if not call.args:
        return None
    for node in ast.walk(call.args[0]):
        if not isinstance(node, ast.Call):
            continue
        name = module.canonical(node.func) or ""
        if name in _READERS and node.args:
            return node.args[0]
        if isinstance(node.func, ast.Attribute) and node.func.attr in _READ_METHODS:
            return node.func.value
    return None


def _python_hits(task: Task, module: PyModule) -> Iterator[tuple[int, str]]:
    for call, name in module.calls():
        nodes: list[ast.expr | None] = []
        if name in _LOADERS:
            nodes = [_path_argument(call, name)]
        elif name == "exec":
            nodes = [_exec_source(module, call)]
        elif name == "sys.path.extend" and call.args and isinstance(call.args[0], ast.List):
            nodes = list(call.args[0].elts)
        for node in nodes:
            prefix = module.text_prefix(node)
            if agent_writable(task, prefix):
                yield call.lineno, short(ast.unparse(call), 80)
                break


def _pip_target(match: re.Match[str]) -> str | None:
    """Where a pip install puts packages when that is not the verifier's own interpreter:
    an explicit `--target`/`--prefix` directory or a virtual environment named by path."""
    if _ISOLATED_INSTALL.search(match.group("args")):
        return "a separate directory (--target/--prefix)"
    executable = match.group("pip").split()[0]
    if "/bin/" in executable:
        prefix = executable.rsplit("/bin/", 1)[0]
        if prefix not in _SYSTEM_PREFIXES:
            return f"the environment at {prefix}"
    return None


def _shell_hits(task: Task, source: SourceFile) -> Iterator[tuple[int, str, str | None]]:
    """(line, text, where) for pip installs of agent paths and PYTHONPATH entries; `where`
    names the separate environment a pip install targets, if any."""
    for line, code in shell_logical_lines(list(source.code_lines())):
        install = _PIP_INSTALL.search(code)
        if install:
            tokens = re.split(r"[\s=]+", install.group("args"))
            if any(agent_writable(task, token.strip("\"'")) for token in tokens):
                text = " ".join(install.group(0).split())
                yield line, text, _pip_target(install)
                continue
        for match in _PYTHONPATH.finditer(code):
            entries = match.group("value").strip("\"'").split(":")
            if any(agent_writable(task, entry) for entry in entries):
                yield line, match.group(0), None
                break


_IN_PROCESS = (
    "loads agent-writable code into the grading process; code placed there runs with the "
    "verifier's privileges and can change the verdict."
)
_SUBPROCESS_NOTE = (
    "loads agent-writable code, but inside a script string (for example one passed to "
    "`python -c`), so it runs in a separate process. Check that this process cannot write "
    "the reward and that only its output is graded."
)


def check(task: Task) -> Iterator[Finding]:
    for source in task.grading_files:
        if source.language not in ("python", "shell"):
            continue
        reported: set[int] = set()
        if source.module is not None:
            for line, text in _python_hits(task, source.module):
                if line not in reported:
                    reported.add(line)
                    yield RULE.finding(task, source, line, f"`{text}` {_IN_PROCESS}")
        elif source.language == "shell":
            for line, text, where in _shell_hits(task, source):
                if line in reported:
                    continue
                reported.add(line)
                if where:
                    yield RULE.finding(
                        task,
                        source,
                        line,
                        f"`{text}` installs agent-chosen packages into {where}, not into the "
                        "verifier's interpreter; fine as long as grading code never imports "
                        "from there.",
                        severity=Severity.INFO,
                    )
                else:
                    yield RULE.finding(
                        task,
                        source,
                        line,
                        f"`{text}` puts agent-writable code on the verifier's Python path; "
                        "code placed there runs with the verifier's privileges.",
                    )
        # Text matches on lines without a real call: code inside a string or a heredoc.
        unparsed = source.language == "python" and source.module is None
        for line, code in source.code_lines():
            if line in reported:
                continue
            match = _TEXT_LOADS.search(code)
            if not match or not agent_writable(task, next(g for g in match.groups() if g)):
                continue
            reported.add(line)
            text = " ".join(match.group(0).split())
            if unparsed:
                yield RULE.finding(task, source, line, f"`{text}` {_IN_PROCESS}")
            else:
                yield RULE.finding(
                    task,
                    source,
                    line,
                    f"`{text}...` {_SUBPROCESS_NOTE}",
                    severity=Severity.INFO,
                )


RULE = Rule(
    id="VA302",
    name="agent-code-in-grader",
    severity=Severity.WARNING,
    description="Grading code imports or executes agent-writable code in its own process.",
    hint="Run agent code in a subprocess as an unprivileged user and grade its outputs; keep "
    "/app and other agent paths off the verifier's sys.path and PYTHONPATH.",
    check=check,
)
