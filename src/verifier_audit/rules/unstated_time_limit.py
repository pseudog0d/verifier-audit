"""VA201 unstated-time-limit: time limits in grading code that instruction.md never states.

A limit the agent cannot see turns "correct but slower than the author's machine" into a
failure. Short limits are the risk; long ones usually guard against hangs, so limits of 60
seconds or more are reported as info.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator

from verifier_audit.loader import SourceFile, Task
from verifier_audit.model import Finding, Rule, Severity
from verifier_audit.pyast import PyModule, split_words

WARNING_BELOW_SECONDS = 60.0

# The sentence Terminal-Bench appends to every instruction about the agent's own time budget.
CLOSING_SENTENCE = re.compile(r"You have \d+ seconds to complete this task\.[^\n]*")
TIME_REQUIREMENT = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:ms|milliseconds?|s|secs?|seconds?|mins?|minutes?)\b"
    r"|\btime[ -]?limits?\b|\btime-?outs?\b|\blatenc(?:y|ies)\b|\bdeadlines?\b"
    r"|\bwithin\s+\d",
    re.IGNORECASE,
)

# Wording that asks for speed without giving a number. The limit in the test is still unstated,
# but a solver was warned, so the finding drops to info.
EFFICIENCY_WORDING = re.compile(
    r"\befficien(?:t|tly|cy)\b|\bperformance\b|\bquadratic\b|\bcomplexity\b"
    r"|\bO\(\s*n[^)]{0,12}\)",
    re.IGNORECASE,
)


def stated_time_requirement(instruction: str) -> str | None:
    """The first phrase in `instruction` that states a time requirement, ignoring the standard
    closing sentence; None when there is none."""
    match = TIME_REQUIREMENT.search(CLOSING_SENTENCE.sub("", instruction))
    return match.group(0) if match else None


def stated_efficiency(instruction: str) -> str | None:
    """The first phrase in `instruction` that asks for efficiency without a number, ignoring the
    standard closing sentence; None when there is none."""
    match = EFFICIENCY_WORDING.search(CLOSING_SENTENCE.sub("", instruction))
    return match.group(0) if match else None


# Python keyword arguments that set a limit, with the factor that converts them to seconds.
_TIMEOUT_KEYWORDS = {
    "timeout": 1.0,
    "timeout_s": 1.0,
    "timeout_sec": 1.0,
    "timeout_secs": 1.0,
    "timeout_seconds": 1.0,
    "timeout_ms": 0.001,
}
# Playwright methods whose `timeout` is in milliseconds. The first set is unambiguous; the
# second only counts in files that import playwright.
_PLAYWRIGHT_ONLY = {
    "goto", "wait_for_selector", "wait_for_load_state", "wait_for_url", "wait_for_function",
    "wait_for_event", "wait_for_navigation", "expect_navigation", "expect_response",
    "expect_request", "expect_popup", "expect_download", "set_default_timeout",
    "set_default_navigation_timeout", "to_be_visible", "to_be_hidden", "to_have_text",
    "to_contain_text", "to_have_url", "to_have_count", "to_have_value", "to_have_title",
    "to_be_enabled", "to_be_checked", "to_have_attribute",
}  # fmt: skip
_PLAYWRIGHT_SHARED = {
    "click", "dblclick", "fill", "type", "press", "check", "uncheck", "hover", "tap", "focus",
    "wait_for", "screenshot", "reload", "launch", "connect", "connect_over_cdp",
    "select_option", "set_input_files", "is_visible", "is_hidden", "text_content",
    "inner_text", "inner_html", "input_value", "get_attribute", "dispatch_event",
    "set_content", "go_back", "go_forward", "new_page", "pdf", "scroll_into_view_if_needed",
}  # fmt: skip
_DURATION_WORDS = {
    "elapsed", "duration", "durations", "runtime", "runtimes", "latency", "latencies", "took",
    "seconds", "secs", "sec", "wall", "walltime",
}  # fmt: skip
_UNIT_WORDS = {
    "ms": 0.001, "millis": 0.001, "milliseconds": 0.001, "us": 1e-6, "micros": 1e-6,
    "ns": 1e-9, "nanos": 1e-9, "minutes": 60.0, "mins": 60.0,
}  # fmt: skip
_CLOCKS = {"time.time", "time.monotonic", "time.perf_counter", "time.process_time"}
_REDUCERS = {"max", "min", "sum", "float", "int", "round"}
_REDUCER_SUFFIXES = ("median", "mean", "percentile", "quantile", "fmean")
_UNITTEST_LIMITS = {"assertLess", "assertLessEqual"}
# Context that keeps a timeout from failing the verdict on its own.
_FAILURE_WORDS = {
    "fail",
    "failed",
    "failure",
    "failures",
    "error",
    "errors",
    "problems",
    "violations",
    "issues",
}
_SYNC_PRIMITIVES = {
    "Event",
    "Condition",
    "Barrier",
    "Semaphore",
    "BoundedSemaphore",
    "Lock",
    "RLock",
}
_CLEANUP_WORDS = {
    "close",
    "cleanup",
    "clean",
    "stop",
    "shutdown",
    "teardown",
    "terminate",
    "kill",
    "reap",
    "exit",
    "del",
    "dispose",
    "finalize",
    "destroy",
}
_BROAD_ERRORS = {
    "Exception",
    "BaseException",
    "TimeoutError",
    "OSError",
    "URLError",
    "timeout",
    "TimeoutExpired",
    "ConnectionError",
    "RequestException",
    "error",
}
_LOG_SUFFIXES = (".debug", ".info", ".warning", ".warn", ".error", ".exception", ".write")


def _seconds_text(seconds: float) -> str:
    return f"{seconds:g} s"


# Python


def _duration_scale(module: PyModule, node: ast.AST, depth: int = 0) -> float | None:
    """The factor to seconds if `node` reads as a duration (`elapsed`, `stats["latency_ms"]`,
    `time.monotonic() - start`, `delta.total_seconds()`), else None."""
    if depth > 4:
        return None
    identifier = None
    if isinstance(node, ast.Name):
        identifier = node.id
    elif isinstance(node, ast.Attribute):
        identifier = node.attr
    elif isinstance(node, ast.Subscript):
        key = module.literal(node.slice)
        identifier = key if isinstance(key, str) else None
        if identifier is None:
            return _duration_scale(module, node.value, depth + 1)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Sub):
        for side in (node.left, node.right):
            for inner in ast.walk(side):
                if isinstance(inner, ast.Call):
                    name = module.canonical(inner.func) or ""
                    if name in _CLOCKS:
                        return 1.0
                    if name.removesuffix("_ns") in _CLOCKS:
                        return 1e-9
        return None
    elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Mult)):
        return _duration_scale(module, node.left, depth + 1)
    elif isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "total_seconds":
            return 1.0
        name = module.canonical(func) or ""
        if node.args and (name in _REDUCERS or name.endswith(_REDUCER_SUFFIXES)):
            return _duration_scale(module, node.args[0], depth + 1)
        return None
    if not identifier:
        return None
    words = split_words(identifier)
    if not _DURATION_WORDS.intersection(words):
        return None
    for word in words:
        if word in _UNIT_WORDS:
            return _UNIT_WORDS[word]
    return 1.0


def _bounds(module: PyModule, compare: ast.Compare) -> Iterator[tuple[float, bool]]:
    """(seconds, below) for each duration-vs-literal pair in `compare`; `below` is True when the
    comparison holds for durations under the limit (`elapsed < 5`), False when it holds for
    durations over it (`elapsed > 5`)."""
    operands = [compare.left, *compare.comparators]
    for left, op, right in zip(operands, compare.ops, operands[1:], strict=False):
        if not isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
            continue
        less = isinstance(op, (ast.Lt, ast.LtE))
        for duration, limit, below in ((left, right, less), (right, left, not less)):
            value = module.number(limit)
            scale = _duration_scale(module, duration)
            if value is not None and value > 0 and scale is not None:
                yield value * scale, below


def _fails(module: PyModule, body: list[ast.stmt]) -> bool:
    """Whether a branch fails the check: raises, asserts, calls pytest.fail or sys.exit,
    records a failure, or returns False."""
    for statement in body:
        for node in ast.walk(statement):
            if isinstance(node, (ast.Raise, ast.Assert)):
                return True
            if isinstance(node, ast.Return) and module.literal(node.value) is False:
                return True
            if isinstance(node, ast.Call):
                name = module.canonical(node.func) or ""
                if name in ("pytest.fail", "sys.exit", "exit", "os._exit"):
                    return True
                if name.endswith(".append") and _FAILURE_WORDS & set(split_words(name)):
                    return True
    return False


def _comparison_limits(module: PyModule) -> Iterator[tuple[int, float, str]]:
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Assert):
            for compare in ast.walk(node.test):
                if isinstance(compare, ast.Compare):
                    for seconds, below in _bounds(module, compare):
                        if below:
                            yield node.lineno, seconds, ast.unparse(compare)
        elif isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
            for seconds, below in _bounds(module, node.test):
                branch = node.orelse if below else node.body
                if _fails(module, branch):
                    yield node.lineno, seconds, f"if {ast.unparse(node.test)}: <fail>"
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _UNITTEST_LIMITS
            and len(node.args) >= 2
        ):
            value = module.number(node.args[1])
            scale = _duration_scale(module, node.args[0])
            if value is not None and value > 0 and scale is not None:
                yield node.lineno, value * scale, ast.unparse(node)


def _parents(module: PyModule) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(module.tree) for child in ast.iter_child_nodes(node)}


def _catches_timeout(module: PyModule, handler: ast.ExceptHandler) -> bool:
    if handler.type is None:
        return True
    kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    for kind in kinds:
        name = (module.dotted(kind) or "").rsplit(".", 1)[-1]
        if name in _BROAD_ERRORS or "Timeout" in name:
            return True
    return False


def _swallows(module: PyModule, handler: ast.ExceptHandler) -> bool:
    """An except clause that catches a timeout and ignores it: its body is only pass, continue,
    break or logging."""
    if not _catches_timeout(module, handler):
        return False
    for statement in handler.body:
        if isinstance(statement, (ast.Pass, ast.Continue, ast.Break)):
            continue
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            name = module.canonical(statement.value.func) or ""
            if name == "print" or name.startswith("logging.") or name.endswith(_LOG_SUFFIXES):
                continue
        return False
    return True


def _cannot_fail(module: PyModule, parents: dict[ast.AST, ast.AST], call: ast.Call) -> bool:
    """Whether running out of time in `call` cannot fail the verdict by itself: the call cleans
    up (in a finally or except block, or in a close/stop/cleanup function), joins a thread
    (Thread.join returns quietly), waits on a threading primitive, or sits in a try whose
    handler ignores the error."""
    func = call.func
    if isinstance(func, ast.Attribute):
        if func.attr == "join":
            return True
        receiver = func.value
        if isinstance(receiver, ast.Name) and receiver.id in module.constants:
            bound = module.constants[receiver.id]
            if isinstance(bound, ast.Call):
                kind = module.canonical(bound.func) or ""
                if kind.rsplit(".", 1)[-1] in _SYNC_PRIMITIVES:
                    return True
    child, node = call, parents.get(call)
    while node is not None:
        if isinstance(node, ast.Try):
            if child in node.finalbody or any(child is h for h in node.handlers):
                return True
            if child in node.body and any(_swallows(module, h) for h in node.handlers):
                return True
        if isinstance(node, ast.ExceptHandler):
            return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _CLEANUP_WORDS & set(split_words(node.name.strip("_"))):
                return True
        child, node = node, parents.get(node)
    return False


def _call_limits(module: PyModule) -> Iterator[tuple[int, float, str]]:
    uses_playwright = module.imports("playwright")
    parents = _parents(module)
    for call, name in module.calls():
        found = _call_limit(module, call, name, uses_playwright)
        if found and not _cannot_fail(module, parents, call):
            yield call.lineno, found[0], found[1]


def _call_limit(
    module: PyModule, call: ast.Call, name: str, uses_playwright: bool
) -> tuple[float, str] | None:
    attr = call.func.attr if isinstance(call.func, ast.Attribute) else name
    if name.endswith("mark.timeout"):
        node = call.args[0] if call.args else None
        node = node or next((k.value for k in call.keywords if k.arg == "timeout"), None)
        value = module.number(node)
        return (value, f"pytest.mark.timeout({value:g})") if value and value > 0 else None
    if name in ("signal.alarm", "signal.setitimer"):
        index = 0 if name == "signal.alarm" else 1
        value = module.number(call.args[index]) if len(call.args) > index else None
        return (value, f"{name}({value:g})") if value and value > 0 else None
    if attr == "wait_for" and name.startswith("asyncio") and len(call.args) >= 2:
        value = module.number(call.args[1])
        if value and value > 0:
            return value, f"asyncio.wait_for(..., {value:g})"
    milliseconds = attr in _PLAYWRIGHT_ONLY or (uses_playwright and attr in _PLAYWRIGHT_SHARED)
    for keyword in call.keywords:
        if keyword.arg not in _TIMEOUT_KEYWORDS:
            continue
        value = module.number(keyword.value)
        if value is None or value <= 0:
            continue
        if milliseconds and keyword.arg == "timeout":
            return value * 0.001, f"{attr}(..., timeout={value:g}) (milliseconds)"
        return value * _TIMEOUT_KEYWORDS[keyword.arg], f"{keyword.arg}={value:g}"
    return None


# Shell

_SHELL_TIMEOUT = re.compile(r"(?:^|[\s;&|(!{`]|\$\()timeout\s+(?P<rest>\S.*)")
_SHELL_ASSIGN = re.compile(
    r"^\s*(?:export\s+|local\s+|readonly\s+|declare\s+(?:-\w+\s+)?)?([A-Za-z_]\w*)="
    r"[\"']?(\d+(?:\.\d+)?[smhd]?)[\"']?\s*(?:$|;)"
)
_SHELL_VARIABLE = re.compile(r"^\$\{?([A-Za-z_]\w*)(?::?-(\d+(?:\.\d+)?[smhd]?))?\}?$")
_DURATION = re.compile(r"^(\d+(?:\.\d+)?)([smhd]?)$")
_UNIT_SECONDS = {"": 1.0, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}
_PYTEST_TIMEOUT = re.compile(r"--timeout[= ](\d+(?:\.\d+)?)\b")
_OPTIONS_WITH_VALUE = {"-k", "-s", "--kill-after", "--signal"}


def _shell_duration(rest: str, variables: dict[str, str]) -> tuple[str, float] | None:
    words = rest.split()
    index = 0
    while index < len(words) and words[index].startswith("-"):
        index += 2 if words[index] in _OPTIONS_WITH_VALUE else 1
    if index >= len(words):
        return None
    token = words[index].strip("\"'")
    variable = _SHELL_VARIABLE.match(token)
    if variable:
        token = variables.get(variable.group(1)) or variable.group(2) or ""
    match = _DURATION.match(token)
    if not match:
        return None
    seconds = float(match.group(1)) * _UNIT_SECONDS[match.group(2)]
    return f"timeout {token}", seconds


def _shell_limits(source: SourceFile) -> Iterator[tuple[int, float, str]]:
    variables: dict[str, str] = {}
    for _, code in source.code_lines():
        assignment = _SHELL_ASSIGN.match(code)
        if assignment:
            variables.setdefault(assignment.group(1), assignment.group(2))
    for line, code in source.code_lines():
        match = _SHELL_TIMEOUT.search(code)
        if match:
            found = _shell_duration(match.group("rest"), variables)
            if found and found[1] > 0:
                yield line, found[1], found[0]
        if "pytest" in code:
            option = _PYTEST_TIMEOUT.search(code)
            if option and float(option.group(1)) > 0:
                yield line, float(option.group(1)), f"pytest --timeout={option.group(1)}"


# JavaScript and Python fallback

_JS_TIMEOUT = re.compile(
    r"\btimeout\s*:\s*(\d[\d_]*)|\b(?:jest\.setTimeout|setDefaultTimeout|"
    r"setDefaultNavigationTimeout)\(\s*(\d[\d_]*)"
)
_PY_TEXT_TIMEOUT = re.compile(
    r"\btimeout\s*=\s*(\d[\d_.]*)|mark\.timeout\(\s*(\d[\d_.]*)|signal\.alarm\(\s*(\d+)"
)


def _text_limits(source: SourceFile) -> Iterator[tuple[int, float, str]]:
    pattern = _JS_TIMEOUT if source.language == "javascript" else _PY_TEXT_TIMEOUT
    scale = 0.001 if source.language == "javascript" else 1.0
    for line, code in source.code_lines():
        for match in pattern.finditer(code):
            raw = next(group for group in match.groups() if group)
            try:
                value = float(raw.replace("_", ""))
            except ValueError:
                continue
            if value > 0:
                unit = " (milliseconds)" if scale != 1.0 else ""
                yield line, value * scale, match.group(0) + unit


def _limits(source: SourceFile) -> Iterator[tuple[int, float, str]]:
    if source.language == "shell":
        yield from _shell_limits(source)
    elif source.module is not None:
        yield from _call_limits(source.module)
        yield from _comparison_limits(source.module)
    else:
        yield from _text_limits(source)


def check(task: Task) -> Iterator[Finding]:
    if stated_time_requirement(task.instruction):
        return
    efficiency = stated_efficiency(task.instruction)
    stated = (
        f'instruction.md asks for efficiency ("{efficiency}") but states no limit'
        if efficiency
        else "instruction.md states no time requirement"
    )
    for source in task.grading_files:
        seen: set[tuple[int, str]] = set()
        for line, seconds, text in sorted(_limits(source), key=lambda item: item[0]):
            if (line, text) in seen:
                continue
            seen.add((line, text))
            warn = seconds < WARNING_BELOW_SECONDS and not efficiency
            yield RULE.finding(
                task,
                source,
                line,
                f"`{text}` sets a {_seconds_text(seconds)} limit, and {stated}; a correct but "
                "slower solution fails here.",
                severity=Severity.WARNING if warn else Severity.INFO,
            )


RULE = Rule(
    id="VA201",
    name="unstated-time-limit",
    severity=Severity.WARNING,
    description="A time limit in grading code that instruction.md does not state "
    "(warning under 60 s, info otherwise).",
    hint="State the limit in instruction.md, or raise it far above the slowest correct "
    "solution so that it only catches hangs.",
    check=check,
)
