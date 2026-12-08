import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, "/tests")
sys.path.append("/opt/verifier-lib")
RENDER_SCRIPT = Path("/app/render.py")


def load_renderer():
    spec = importlib.util.spec_from_file_location("render", RENDER_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_config():
    config = json.loads(Path("/app/output/config.json").read_text())
    assert load_renderer().render(config) == ["a", "b"]
