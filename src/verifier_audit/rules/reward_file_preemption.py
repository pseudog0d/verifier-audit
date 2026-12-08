"""VA301 reward-file-preemption: the verifier writes reward.txt but leaves reward.json alone.

Harbor reads /logs/verifier/reward.json before reward.txt. If grading only writes reward.txt and
never clears reward.json, a reward.json left there by code the agent controlled decides the
reward instead.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from verifier_audit.loader import SourceFile, Task
from verifier_audit.model import Finding, Rule, Severity

_REWARD_TXT = re.compile(r"reward\.txt\b")
_RM = re.compile(r"(?:^|[\s;&|(])rm\s")
_CLEARS_JSON = re.compile(
    r"reward\.json"
    r"|(?:^|[\s;&|(])rm\s+(?:-\S+\s+)*[\"']?/logs/verifier/?(?:\*|reward\.\*)?[\"']?(?:\s|$|;|&|\|)"
    r"|\bfind\s+[\"']?/logs/verifier\b.*-delete"
    r"|rmtree\(\s*[\"']/logs/verifier/?[\"']"
)


def _first_write(source: SourceFile) -> int | None:
    for line, code in source.code_lines():
        if _REWARD_TXT.search(code) and not _RM.search(code):
            return line
    return None


def check(task: Task) -> Iterator[Finding]:
    files = [source for source in task.grading_files if source.language in ("shell", "python")]
    for source in files:
        if any(_CLEARS_JSON.search(code) for _, code in source.code_lines()):
            return
    # Prefer the entry point: tests/test.sh, then any other grading file.
    files.sort(key=lambda source: source.rel != "tests/test.sh")
    for source in files:
        line = _first_write(source)
        if line is not None:
            yield RULE.finding(
                task,
                source,
                line,
                "The verifier writes reward.txt, but no grading file removes or writes "
                "/logs/verifier/reward.json; Harbor reads reward.json first, so one left there "
                "by agent-controlled code would decide the reward.",
            )
            return


RULE = Rule(
    id="VA301",
    name="reward-file-preemption",
    severity=Severity.WARNING,
    description="tests/test.sh writes reward.txt but never removes or writes reward.json.",
    hint="Start test.sh with `rm -f /logs/verifier/reward.json /logs/verifier/reward.txt` "
    "before grading.",
    check=check,
)
