from hypothesis import given
from hypothesis import strategies as st


@given(st.integers())
def test_roundtrip(n):
    assert int(str(n)) == n
