import json
import subprocess
import time
from pathlib import Path

ANSWER = Path("/app/answer.json")


def test_answer_is_exact():
    assert json.loads(ANSWER.read_text()) == {"total": 42}


def test_solution_runs():
    start = time.monotonic()
    result = subprocess.run(["python3", "/app/solve.py"], capture_output=True, text=True)
    assert result.returncode == 0
    print(f"took {time.monotonic() - start:.2f}s")
