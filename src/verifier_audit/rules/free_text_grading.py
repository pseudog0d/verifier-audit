"""VA501 free-text-grading: regexes and keyword checks over agent-produced free text.

A test that searches prose for a word or pattern grades wording, not behaviour. It is fair
only when the instruction fixes the exact form of that output.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from verifier_audit.loader import Task
from verifier_audit.model import Finding, Rule, Severity
from verifier_audit.pyast import PyModule, split_words

_SUBJECT_WORDS = {
    "output", "outputs", "stdout", "stderr", "report", "answer", "answers", "log", "logs",
    "text", "response", "responses", "content", "message", "messages",
}  # fmt: skip
_RE_FUNCTIONS = {"re.search", "re.match", "re.fullmatch", "re.findall", "re.finditer"}
_COMPILED_METHODS = {"search", "match", "fullmatch", "findall", "finditer"}
_CASE_METHODS = {"lower", "casefold", "upper"}


def _subject_name(module: PyModule, node: ast.AST, depth: int = 0) -> str | None:
    """The identifier that names the text in `node`, if it names free text: `result.stdout`,
    `report.lower()`, `data["answer"]`."""
    if depth > 4:
        return None
    identifier = None
    if isinstance(node, ast.Name):
        identifier = node.id
    elif isinstance(node, ast.Attribute):
        identifier = node.attr
    elif isinstance(node, ast.Subscript):
        key = module.literal(node.slice)
        if isinstance(key, str):
            identifier = key
        else:
            return _subject_name(module, node.value, depth + 1)
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr in _CASE_METHODS | {"strip", "decode", "read_text", "read"}:
            return _subject_name(module, node.func.value, depth + 1)
    if identifier and _SUBJECT_WORDS.intersection(split_words(identifier)):
        return identifier
    return None


def _compiled_patterns(module: PyModule) -> set[str]:
    return {
        name
        for name, value in module.constants.items()
        if isinstance(value, ast.Call) and module.canonical(value.func) == "re.compile"
    }


def _keyword_subject(module: PyModule, compare: ast.Compare) -> str | None:
    """`k in text.lower()` style membership: the subject name, if any."""
    for op, right in zip(compare.ops, compare.comparators, strict=False):
        if isinstance(op, (ast.In, ast.NotIn)):
            return _subject_name(module, right)
    return None


def _hits(module: PyModule) -> Iterator[tuple[int, str]]:
    compiled = _compiled_patterns(module)
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Call):
            name = module.canonical(node.func) or ""
            subject = None
            if name in _RE_FUNCTIONS and len(node.args) >= 2:
                subject = _subject_name(module, node.args[1])
            elif (
                isinstance(node.func, ast.Attribute)
                and node.func.attr in _COMPILED_METHODS
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in compiled
                and node.args
            ):
                subject = _subject_name(module, node.args[0])
            elif name in ("any", "all") and node.args:
                generator = node.args[0]
                if isinstance(generator, (ast.GeneratorExp, ast.ListComp)) and isinstance(
                    generator.elt, ast.Compare
                ):
                    subject = _keyword_subject(module, generator.elt)
                    if subject:
                        yield node.lineno, f"{name}(... in {subject} ...)"
                continue
            if subject:
                yield node.lineno, f"{name or node.func.attr}(..., {subject})"
        elif isinstance(node, ast.Compare):
            for op, right in zip(node.ops, node.comparators, strict=False):
                if (
                    isinstance(op, (ast.In, ast.NotIn))
                    and isinstance(right, ast.Call)
                    and isinstance(right.func, ast.Attribute)
                    and right.func.attr in _CASE_METHODS
                ):
                    subject = _subject_name(module, right)
                    if subject:
                        yield node.lineno, f"... in {subject}.{right.func.attr}()"


def check(task: Task) -> Iterator[Finding]:
    for source in task.grading_files:
        module = source.module
        if module is None:
            continue
        reported: set[int] = set()
        for line, text in sorted(_hits(module)):
            if line in reported:
                continue
            reported.add(line)
            yield RULE.finding(
                task,
                source,
                line,
                f"`{text}` grades agent-produced free text by pattern or keyword; the "
                "instruction must fix the exact form of this output, or the test should not "
                "grade it.",
            )


RULE = Rule(
    id="VA501",
    name="free-text-grading",
    severity=Severity.INFO,
    description="Regexes or keyword membership applied to agent-produced free text.",
    hint="Ask for a structured output (JSON, a fixed line format) and compare it exactly, or "
    "state the exact required wording in instruction.md.",
    check=check,
)
