import json
import re
import subprocess


def test_structured_output():
    result = subprocess.run(["/app/explain", "--json"], capture_output=True, text=True)
    assert json.loads(result.stdout) == {"cause": "lock-order"}
    assert re.fullmatch(r"[a-z-]+", "lock-order")
