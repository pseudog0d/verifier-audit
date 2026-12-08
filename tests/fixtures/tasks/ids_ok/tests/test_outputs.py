import uuid


class Tokenizer:
    def token_bytes(self, token_id):
        return bytes([token_id])


def test_fixed_ids():
    tokenizer = Tokenizer()
    assert tokenizer.token_bytes(65) == b"A"
    assert uuid.uuid5(uuid.NAMESPACE_DNS, "example.org")
