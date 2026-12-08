import subprocess
from pathlib import Path

passed = subprocess.run(["python3", "-m", "pytest", "-q", "/tests/test_outputs.py"]).returncode == 0
Path("/logs/verifier/reward.txt").write_text("1" if passed else "0")
