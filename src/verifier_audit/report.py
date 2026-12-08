"""Text, JSON and Markdown renderings of a list of findings."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence

from verifier_audit import __version__
from verifier_audit.model import Finding, Rule, Severity


def _counts(findings: Sequence[Finding]) -> Counter[Severity]:
    return Counter(finding.severity for finding in findings)


def _summary_line(findings: Sequence[Finding], tasks: int) -> str:
    counts = _counts(findings)
    affected = len({finding.task for finding in findings})
    return (
        f"{len(findings)} finding(s): {counts[Severity.WARNING]} warning, "
        f"{counts[Severity.INFO]} info, in {affected} of {tasks} task(s)."
    )


def render_text(findings: Sequence[Finding], tasks: int) -> str:
    lines = []
    for finding in findings:
        lines.append(
            f"{finding.path}:{finding.line}: {finding.rule_id} [{finding.severity}] "
            f"{finding.message}"
        )
        if finding.code:
            lines.append(f"    | {finding.code}")
        lines.append(f"    hint: {finding.hint}")
    if lines:
        lines.append("")
    lines.append(_summary_line(findings, tasks))
    return "\n".join(lines) + "\n"


def render_json(findings: Sequence[Finding], tasks: int) -> str:
    counts = _counts(findings)
    document = {
        "tool": "verifier-audit",
        "version": __version__,
        "tasks_scanned": tasks,
        "summary": {
            "findings": len(findings),
            "warning": counts[Severity.WARNING],
            "info": counts[Severity.INFO],
            "by_rule": dict(sorted(Counter(f.rule_id for f in findings).items())),
        },
        "findings": [finding.to_dict() for finding in findings],
    }
    return json.dumps(document, indent=2) + "\n"


def _cell(text: str, width: int = 120) -> str:
    text = " ".join(text.split()).replace("|", "\\|").replace("`", "'")
    return text if len(text) <= width else text[: width - 3] + "..."


def render_markdown(findings: Sequence[Finding], tasks: int, rules: Sequence[Rule]) -> str:
    out = ["# verifier-audit report", ""]
    out.append(f"verifier-audit {__version__}. {_summary_line(findings, tasks)}")
    out.append("")
    out.append("Static heuristics: every row is a lead to read in the file, not a verdict.")
    out.append("")
    by_rule = Counter(f.rule_id for f in findings)
    warnings_by_rule = Counter(f.rule_id for f in findings if f.severity is Severity.WARNING)
    tasks_by_rule = {r.id: len({f.task for f in findings if f.rule_id == r.id}) for r in rules}
    out += ["| Rule | Name | Findings | Warnings | Tasks |", "|---|---|---|---|---|"]
    for rule in rules:
        out.append(
            f"| {rule.id} | {rule.name} | {by_rule[rule.id]} | {warnings_by_rule[rule.id]} "
            f"| {tasks_by_rule[rule.id]} |"
        )
    out.append("")
    current = None
    for finding in findings:
        if finding.task != current:
            if current is not None:
                out.append("")
            current = finding.task
            out += [f"## {finding.task.name}", ""]
            out += ["| File | Rule | Severity | Code | Message |", "|---|---|---|---|---|"]
        out.append(
            f"| `{finding.file}:{finding.line}` | {finding.rule_id} | {finding.severity} "
            f"| `{_cell(finding.code, 90)}` | {_cell(finding.message, 400)} |"
        )
    if findings:
        out.append("")
    used = [rule for rule in rules if by_rule[rule.id]]
    if used:
        out += ["## Fix hints", ""]
        for rule in used:
            out.append(f"- {rule.id} {rule.name}: {rule.hint}")
        out.append("")
    return "\n".join(out)
