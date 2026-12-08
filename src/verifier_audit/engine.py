"""Run rules over tasks: rule selection, per-task suppression and severity filtering."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path

from verifier_audit.loader import LoadError, Task, discover, load_task
from verifier_audit.model import Finding, Rule, Severity
from verifier_audit.rules import ALL_RULES


def _expand(codes: Iterable[str], rules: Sequence[Rule]) -> set[str]:
    """Rule ids matching each code. A code matches an id exactly or as a prefix (`VA1`)."""
    chosen: set[str] = set()
    for code in codes:
        code = code.strip().upper()
        if not code:
            continue
        matched = {rule.id for rule in rules if rule.id.startswith(code)}
        if not matched:
            raise ValueError(f"unknown rule id: {code}")
        chosen |= matched
    return chosen


def select_rules(
    select: Iterable[str] | None = None,
    ignore: Iterable[str] | None = None,
    rules: Sequence[Rule] = ALL_RULES,
) -> list[Rule]:
    """The rules named by `select` (all when empty), minus those named by `ignore`."""
    selected = _expand(select, rules) if select else {rule.id for rule in rules}
    ignored = _expand(ignore or (), rules)
    return [rule for rule in rules if rule.id in selected and rule.id not in ignored]


def audit_task(
    task: Task,
    rules: Sequence[Rule] = ALL_RULES,
    min_severity: Severity = Severity.INFO,
) -> list[Finding]:
    findings = []
    for rule in rules:
        if rule.id in task.ignored_rules:
            continue
        for finding in rule.check(task):
            if finding.severity.rank >= min_severity.rank:
                findings.append(finding)
    return sorted(findings, key=Finding.sort_key)


def load_tasks(paths: Iterable[Path]) -> tuple[list[Task], list[str]]:
    """Every task under `paths`, in order, each loaded once, and an error message for each path
    or task.toml that could not be read."""
    tasks: list[Task] = []
    errors: list[str] = []
    seen: set[Path] = set()
    for path in paths:
        try:
            roots = discover(path)
        except LoadError as error:
            errors.append(str(error))
            continue
        for root in roots:
            key = root.resolve()
            if key in seen:
                continue
            seen.add(key)
            try:
                tasks.append(load_task(root))
            except LoadError as error:
                errors.append(str(error))
    return tasks, errors
