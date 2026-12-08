"""Data types shared by the loader, the rules and the reports."""

from __future__ import annotations

import enum
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from verifier_audit.loader import SourceFile, Task


class Severity(enum.StrEnum):
    """How much a finding matters. Ordered: INFO < WARNING."""

    INFO = "info"
    WARNING = "warning"

    @property
    def rank(self) -> int:
        return 0 if self is Severity.INFO else 1


@dataclass(frozen=True)
class Finding:
    """One reported defect: where it is, what it is, and how to fix it."""

    rule_id: str
    rule_name: str
    severity: Severity
    task: Path
    file: str
    line: int
    message: str
    hint: str
    code: str = ""

    @property
    def path(self) -> str:
        """The file as the user named it: the task path joined with the file inside it."""
        return str(self.task / self.file)

    def sort_key(self) -> tuple[str, str, int, str]:
        return (str(self.task), self.file, self.line, self.rule_id)

    def to_dict(self) -> dict[str, object]:
        return {
            "rule": self.rule_id,
            "name": self.rule_name,
            "severity": self.severity.value,
            "task": str(self.task),
            "file": self.file,
            "line": self.line,
            "message": self.message,
            "hint": self.hint,
            "code": self.code,
        }


@dataclass(frozen=True)
class Rule:
    """A check over one task. `check` yields findings built with `Rule.finding`."""

    id: str
    name: str
    severity: Severity
    description: str
    hint: str
    check: Callable[[Task], Iterable[Finding]] = field(repr=False, compare=False)

    def finding(
        self,
        task: Task,
        source: SourceFile,
        line: int,
        message: str,
        *,
        severity: Severity | None = None,
        hint: str | None = None,
    ) -> Finding:
        return Finding(
            rule_id=self.id,
            rule_name=self.name,
            severity=severity or self.severity,
            task=task.root,
            file=source.rel,
            line=line,
            message=message,
            hint=hint or self.hint,
            code=source.line_text(line),
        )
