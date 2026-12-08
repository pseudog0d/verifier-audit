import os
import uuid
from secrets import token_hex
from pathlib import Path


def test_unique_inputs():
    name = f"case-{uuid.uuid4().hex}"
    payload = os.urandom(16)
    Path(f"/tmp/{name}").write_bytes(payload)
    assert token_hex(8)
