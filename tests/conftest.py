from pathlib import Path

import pytest

from verifier_audit.engine import audit_task, select_rules
from verifier_audit.loader import load_task

FIXTURES = Path(__file__).parent / "fixtures" / "tasks"


def run(name: str, *rule_ids: str):
    """Findings for one fixture task, limited to `rule_ids` when given."""
    rules = select_rules(rule_ids) if rule_ids else select_rules()
    return audit_task(load_task(FIXTURES / name), rules)


def hits(name: str, rule_id: str) -> set[tuple[str, int, str]]:
    """(file, line, severity) for each finding of one rule on one fixture task."""
    return {(f.file, f.line, f.severity.value) for f in run(name, rule_id)}


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES
