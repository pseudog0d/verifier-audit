"""Command line: `verifier-audit check PATH...` and `verifier-audit rules`."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from verifier_audit import __version__
from verifier_audit.engine import audit_task, load_tasks, select_rules
from verifier_audit.model import Severity
from verifier_audit.report import render_json, render_markdown, render_text
from verifier_audit.rules import ALL_RULES

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2


def _codes(values: Sequence[str] | None) -> list[str]:
    """`--select VA101,VA102 --select VA2` -> ['VA101', 'VA102', 'VA2']."""
    return [code for value in values or () for code in value.split(",") if code.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="verifier-audit",
        description="Static auditor for the verifiers of Harbor-format task directories.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser(
        "check",
        help="audit task directories",
        description="Audit task directories (with task.toml) or dataset directories "
        "(whose subdirectories hold task.toml).",
    )
    check.add_argument("paths", nargs="+", type=Path, metavar="PATH")
    check.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    check.add_argument(
        "--min-severity",
        choices=[severity.value for severity in Severity],
        default="info",
        help="hide findings below this severity (default: info)",
    )
    check.add_argument(
        "--select",
        action="append",
        metavar="IDS",
        help="comma-separated rule ids or prefixes to run (default: all)",
    )
    check.add_argument(
        "--ignore",
        action="append",
        metavar="IDS",
        help="comma-separated rule ids or prefixes to skip",
    )
    check.add_argument(
        "--fail-on",
        choices=("warning", "info", "never"),
        default="warning",
        help="exit 1 when a reported finding is at or above this severity (default: warning)",
    )

    commands.add_parser("rules", help="list the rules")
    return parser


def _rules_table() -> str:
    rows = [("ID", "NAME", "SEVERITY", "DESCRIPTION")]
    rows += [(r.id, r.name, r.severity.value, r.description) for r in ALL_RULES]
    widths = [max(len(row[i]) for row in rows) for i in range(3)]
    lines = [
        "  ".join(cell.ljust(width) for cell, width in zip(row[:3], widths, strict=True))
        + "  "
        + row[3]
        for row in rows
    ]
    return "\n".join(lines) + "\n"


def _check(args: argparse.Namespace) -> int:
    try:
        rules = select_rules(_codes(args.select), _codes(args.ignore))
    except ValueError as error:
        print(f"verifier-audit: error: {error}", file=sys.stderr)
        return EXIT_ERROR
    tasks, errors = load_tasks(args.paths)
    for error in errors:
        print(f"verifier-audit: error: {error}", file=sys.stderr)
    min_severity = Severity(args.min_severity)
    findings = [finding for task in tasks for finding in audit_task(task, rules, min_severity)]

    if args.format == "json":
        output = render_json(findings, len(tasks))
    elif args.format == "markdown":
        output = render_markdown(findings, len(tasks), rules)
    else:
        output = render_text(findings, len(tasks))
    sys.stdout.write(output)

    if errors:
        return EXIT_ERROR
    if args.fail_on != "never":
        threshold = Severity(args.fail_on)
        if any(finding.severity.rank >= threshold.rank for finding in findings):
            return EXIT_FINDINGS
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "rules":
        sys.stdout.write(_rules_table())
        return EXIT_OK
    return _check(args)


if __name__ == "__main__":
    sys.exit(main())
