import random


def test_shuffled_order_is_accepted():
    items = [3, 1, 2]
    random.shuffle(items)
    assert sorted(items) == [1, 2, 3]
