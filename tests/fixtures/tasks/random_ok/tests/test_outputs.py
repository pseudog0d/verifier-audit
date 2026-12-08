import random
import secrets

import numpy as np
import torch
from config import GLOBAL_SEED

SEED = 7
random.seed(SEED)
np.random.seed(1234)


def test_seeded_draws():
    assert random.choice([1, 2, 3]) in (1, 2, 3)
    assert np.random.rand(2).shape == (2,)
    rng = np.random.default_rng(0)
    assert rng.integers(0, 10) < 10
    local = random.Random(42)
    assert local.random() < 1
    assert secrets.compare_digest("a", "a")


def test_generator_from_imported_seed():
    g = torch.Generator().manual_seed(GLOBAL_SEED)
    assert torch.randint(0, 10, (4,), generator=g).shape == (4,)
