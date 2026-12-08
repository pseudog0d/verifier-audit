"""VA101 calendar-as-data: grading code reads the current date or time as data."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator

from verifier_audit.loader import SourceFile, Task
from verifier_audit.model import Finding, Rule, Severity
from verifier_audit.pyast import PyModule, split_words

# Canonical Python names (after import aliases are resolved) that read the calendar whether
# or not they are called with arguments.
_PY_ALWAYS = (
    "datetime.now",
    "datetime.utcnow",
    "datetime.today",
    "date.today",
    "Timestamp.now",
    "Timestamp.today",
    "Timestamp.utcnow",
)
# Names that read the calendar only when called without arguments.
_PY_NO_ARGS = {"time.localtime", "time.gmtime", "time.ctime", "time.asctime"}
# Names that read the calendar when given the string "now" or "today".
_PY_NOW_STRING = ("datetime64", "Timestamp", "to_datetime")

_PY_REGEX = re.compile(
    r"\bdatetime\.(?:now|utcnow|today)\b"
    r"|\bdate\.today\b"
    r"|\btime\.(?:localtime|gmtime|ctime|asctime)\(\s*\)"
    r"|\bTimestamp\.(?:now|today|utcnow)\b"
    r"|\b(?:datetime64|Timestamp|to_datetime)\(\s*['\"](?:now|today)['\"]"
)
_JS_REGEX = re.compile(r"\bDate\.now\(\s*\)|\bnew\s+Date\s*\(\s*\)")
_SHELL_REGEX = re.compile(r"\$\(\s*date\b[^)]*\)?|`\s*date\b[^`]*`?")


# A calendar read whose value only becomes a timestamp field or a log line is reported as info:
# it is a defect only if some check later compares that field.
_STAMP_WORDS = {
    "ts", "timestamp", "timestamps", "stamp", "created", "updated", "modified", "generated",
    "logged", "recorded", "started", "finished", "at", "start", "began",
}  # fmt: skip
_LOG_SUFFIXES = (".debug", ".info", ".warning", ".warn", ".error", ".exception", ".write")
# `now() - start` measures a duration; `date.today() - birthday` is calendar data.
_START_WORDS = {"start", "started", "begin", "began", "before", "t0", "tic", "then"}
_CHAIN = (ast.Call, ast.Attribute, ast.FormattedValue, ast.JoinedStr, ast.BinOp)


def _identifier_words(module: PyModule, node: ast.AST | None) -> set[str]:
    """The words of the name in `node`, plus the whole name lower-cased (`t0`, `startTime`)."""
    name = None
    if isinstance(node, ast.Name):
        name = node.id
    elif isinstance(node, ast.Attribute):
        name = node.attr
    elif isinstance(node, ast.Subscript):
        key = module.literal(node.slice)
        name = key if isinstance(key, str) else None
    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
        name = node.value
    return {*split_words(name), name.lower()} if name else set()


def _is_clock_read(module: PyModule, node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    name = module.canonical(node.func) or ""
    return name in _PY_NO_ARGS or any(name == n or name.endswith("." + n) for n in _PY_ALWAYS)


def _sink(module: PyModule, parents: dict[ast.AST, ast.AST], node: ast.AST) -> str | None:
    """'a log line' or 'the `ts` field' when the value of `node` only goes there."""
    child, parent = node, parents.get(node)
    while isinstance(parent, _CHAIN):
        if isinstance(parent, ast.Call) and child is not parent.func:
            name = module.canonical(parent.func) or ""
            if name == "print" or name.startswith("logging.") or name.endswith(_LOG_SUFFIXES):
                return "a log line"
            return None
        if isinstance(parent, ast.BinOp) and isinstance(parent.op, ast.Sub):
            other = parent.right if child is parent.left else parent.left
            if _START_WORDS & _identifier_words(module, other) or _is_clock_read(module, other):
                return "a duration (time.monotonic() is the safer clock for that)"
            return None
        child, parent = parent, parents.get(parent)
    targets: list[ast.AST | None] = []
    if isinstance(parent, ast.Dict):
        pairs = zip(parent.keys, parent.values, strict=True)
        targets = [key for key, value in pairs if value is child]
    elif isinstance(parent, ast.keyword):
        if _STAMP_WORDS & set(split_words(parent.arg or "")):
            return f"the `{parent.arg}` argument"
        return None
    elif isinstance(parent, ast.Assign):
        targets = list(parent.targets)
    elif isinstance(parent, ast.AnnAssign):
        targets = [parent.target]
    for target in targets:
        if _STAMP_WORDS & _identifier_words(module, target):
            label = ast.unparse(target) if target is not None else ""
            return f"the `{label}` field"
    return None


def _python_hits(source: SourceFile) -> Iterator[tuple[int, str, str | None]]:
    module = source.module
    if module is None:
        return
    parents = {
        child: node for node in ast.walk(module.tree) for child in ast.iter_child_nodes(node)
    }
    for node in ast.walk(module.tree):
        text = None
        if isinstance(node, ast.Call):
            name = module.canonical(node.func) or ""
            if name in _PY_NO_ARGS and not node.args and not node.keywords:
                text = f"{name}()"
            elif name.endswith(_PY_NOW_STRING) and node.args:
                value = module.literal(node.args[0])
                if value in ("now", "today"):
                    text = f"{name.rsplit('.', 1)[-1]}({value!r})"
        elif isinstance(node, ast.Attribute):
            name = module.canonical(node) or ""
            if any(name == n or name.endswith("." + n) for n in _PY_ALWAYS):
                text = name.split(".", name.count(".") - 1)[-1]
        if text:
            yield node.lineno, text, _sink(module, parents, node)


def check(task: Task) -> Iterator[Finding]:
    for source in task.grading_files:
        hits: dict[int, tuple[str, str | None]] = {}
        if source.language == "python":
            for line, text, sink in _python_hits(source):
                hits.setdefault(line, (text, sink))
        patterns = {
            "python": (_PY_REGEX,),
            "shell": (_PY_REGEX, _JS_REGEX, _SHELL_REGEX),
            "javascript": (_JS_REGEX,),
        }[source.language]
        for line, code in source.code_lines():
            if line in hits:
                continue
            for pattern in patterns:
                match = pattern.search(code)
                if match:
                    hits[line] = (match.group(0).strip(), None)
                    break
        for line in sorted(hits):
            text, sink = hits[line]
            if sink:
                yield RULE.finding(
                    task,
                    source,
                    line,
                    f"`{text}` reads the current date or time but only feeds {sink}; fine if "
                    "no check compares it, a defect if one does.",
                    severity=Severity.INFO,
                )
            else:
                yield RULE.finding(
                    task,
                    source,
                    line,
                    f"`{text}` reads the current date or time; a verdict that depends on it "
                    "can change from one run to the next.",
                )


RULE = Rule(
    id="VA101",
    name="calendar-as-data",
    severity=Severity.WARNING,
    description="Grading code reads the current date or time as data.",
    hint="Compare against fixed values written into the test; measure durations with "
    "time.monotonic() or time.perf_counter().",
    check=check,
)
