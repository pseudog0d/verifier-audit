import random

import numpy as np


def test_insertion_index():
    random.seed(7)
    target = random.choice([0.25, 0.5, 0.75])
    values = np.sort(np.random.rand(3))
    assert np.searchsorted(values, target) == np.count_nonzero(values < target)
