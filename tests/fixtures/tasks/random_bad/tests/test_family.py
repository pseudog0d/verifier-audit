import random

import numpy as np

random.seed(7)


def test_seeded_stdlib_but_not_numpy():
    assert random.choice([1, 2]) in (1, 2)
    assert np.random.permutation(4).size == 4
