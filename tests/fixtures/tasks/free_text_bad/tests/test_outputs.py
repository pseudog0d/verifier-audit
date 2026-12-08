import re
import subprocess

KEYWORDS = ["deadlock", "race"]
VERDICT = re.compile(r"root cause:\s*(\w+)")


def test_explanation_mentions_cause():
    result = subprocess.run(["/app/explain"], capture_output=True, text=True)
    assert re.search(r"lock order", result.stdout)
    report = open("/app/report.md").read()
    assert "deadlock" in report.lower()
    assert any(k in report for k in KEYWORDS)
    assert VERDICT.search(report)
