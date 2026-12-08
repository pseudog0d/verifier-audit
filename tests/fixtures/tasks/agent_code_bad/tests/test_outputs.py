import importlib.util
import subprocess
import sys
from pathlib import Path

APP = Path("/app")
sys.path.insert(0, str(APP))

RUNNER = """
import sys
sys.path.insert(0, '/app')
import solution
print(solution.answer())
"""


def load(name):
    spec = importlib.util.spec_from_file_location(name, APP / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_in_process():
    exec(open("/app/setup_hook.py").read())
    assert load("solution").answer() == 42


def test_subprocess():
    out = subprocess.run([sys.executable, "-c", RUNNER], capture_output=True, text=True).stdout
    assert out.strip() == "42"
