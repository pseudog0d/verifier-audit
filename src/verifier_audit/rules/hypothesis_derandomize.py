"""VA104 hypothesis-not-derandomized: property-based tests that draw new examples every run."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator

from verifier_audit.loader import SourceFile, Task
from verifier_audit.model import Finding, Rule, Severity

_IMPORT = re.compile(r"^\s*(?:from|import)\s+hypothesis\b", re.M)
# Any of these anywhere under tests/ fixes Hypothesis's examples: a derandomized settings
# profile, an explicit @seed, or a seed passed on the pytest command line or in its config.
_FIXED = re.compile(
    r"derandomize\s*=\s*(?:True|true|1)\b|@(?:hypothesis\.)?seed\s*\(|--hypothesis-seed\b"
)
_CONFIG_SUFFIXES = {".py", ".sh", ".bash", ".ini", ".cfg", ".toml", ".yaml", ".yml", ".json"}


def _import_line(source: SourceFile) -> int | None:
    module = source.module
    if module is not None:
        for node in ast.walk(module.tree):
            if isinstance(node, ast.Import) and any(
                alias.name.split(".")[0] == "hypothesis" for alias in node.names
            ):
                return node.lineno
            if (
                isinstance(node, ast.ImportFrom)
                and node.level == 0
                and (node.module or "").split(".")[0] == "hypothesis"
            ):
                return node.lineno
        return None
    for line, code in source.code_lines():
        if _IMPORT.search(code):
            return line
    return None


def _derandomized(task: Task) -> bool:
    sources = {source.path: source for source in task.grading_files}
    for path in task.test_paths:
        if path in sources:
            text = "\n".join(sources[path].code)
        elif path.suffix.lower() in _CONFIG_SUFFIXES or path.name == "pytest.ini":
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
        else:
            continue
        if _FIXED.search(text):
            return True
    return False


def check(task: Task) -> Iterator[Finding]:
    importing = [
        (source, line)
        for source in task.grading_files
        if source.language == "python"
        for line in [_import_line(source)]
        if line is not None
    ]
    if not importing or _derandomized(task):
        return
    for source, line in importing:
        yield RULE.finding(
            task,
            source,
            line,
            "This file imports hypothesis, and nothing under tests/ sets derandomize=True or "
            "@seed(...); each run draws new examples, so one run can fail where the next passes.",
        )


RULE = Rule(
    id="VA104",
    name="hypothesis-not-derandomized",
    severity=Severity.WARNING,
    description="A grading file imports hypothesis and its examples are not derandomized.",
    hint="Register a settings profile with derandomize=True (and database=None) in conftest.py, "
    "or pin examples with @seed(...).",
    check=check,
)
