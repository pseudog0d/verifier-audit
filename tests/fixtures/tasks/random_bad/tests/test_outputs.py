import json
import random
from pathlib import Path

import numpy as np


def test_random_cases():
    values = [random.randint(0, 100) for _ in range(10)]
    Path("/tmp/in.json").write_text(json.dumps(values))
    noise = np.random.rand(3)
    rng = np.random.default_rng()
    assert rng.integers(0, 5) >= 0 and len(noise) == 3
