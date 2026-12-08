import json
from pathlib import Path


def test_answer():
    assert json.loads(Path("/app/answer.json").read_text()) == {"total": 42}
