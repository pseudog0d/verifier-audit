"""VA103 nondeterministic-ids: random identifiers and bytes in grading code."""

from __future__ import annotations

import re
from collections.abc import Iterator

from verifier_audit.loader import SourceFile, Task
from verifier_audit.model import Finding, Rule, Severity

# Canonical Python names, matched after import aliases are resolved, so that
# `from secrets import token_hex` is caught and `tokenizer.token_bytes(...)` is not.
_PY_NAMES = {
    "uuid.uuid1", "uuid.uuid4", "secrets.token_bytes", "secrets.token_hex",
    "secrets.token_urlsafe", "secrets.choice", "secrets.randbelow", "secrets.randbits",
    "os.urandom", "os.getrandom", "random.SystemRandom().getrandbits",
}  # fmt: skip
_PYTHON_TEXT = re.compile(
    r"\buuid\.uuid[14]\s*\(|\bsecrets\.(?:token_\w+|choice|randbelow|randbits)\s*\("
    r"|\bos\.urandom\s*\("
)
_JAVASCRIPT = re.compile(r"\b(?:crypto\.)?random(?:UUID|Bytes)\s*\(|\bgetRandomValues\s*\(")
_SHELL = re.compile(r"(?:^|[\s;&|(`]|\$\()(?:uuidgen\b|openssl\s+rand\b)|/dev/u?random\b")

_PATTERNS = {
    "python": (_PYTHON_TEXT,),
    "shell": (_PYTHON_TEXT, _JAVASCRIPT, _SHELL),
    "javascript": (_JAVASCRIPT,),
}


def _hits(source: SourceFile) -> dict[int, str]:
    hits: dict[int, str] = {}
    module = source.module
    if module is not None:
        for call, name in module.calls():
            if name in _PY_NAMES:
                hits.setdefault(call.lineno, f"{name}()")
        return hits
    for line, code in source.code_lines():
        for pattern in _PATTERNS[source.language]:
            match = pattern.search(code)
            if match:
                hits[line] = match.group(0).strip(" \t;&|(`$")
                break
    return hits


def check(task: Task) -> Iterator[Finding]:
    for source in task.grading_files:
        hits = _hits(source)
        for line in sorted(hits):
            yield RULE.finding(
                task,
                source,
                line,
                f"`{hits[line]}` produces a different value on every run: fine for unique "
                "names, not for test inputs or expected values.",
            )


RULE = Rule(
    id="VA103",
    name="nondeterministic-ids",
    severity=Severity.INFO,
    description="uuid4, secrets.token_* or os.urandom in grading code.",
    hint="Keep random identifiers to temporary names and nonces; derive test inputs and "
    "expected values from fixed data.",
    check=check,
)
