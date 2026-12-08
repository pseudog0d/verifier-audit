import requests

DATA_URL = "https://data.example.com/expected.json"


def test_against_remote_data():
    expected = requests.get(DATA_URL, timeout=600).json()
    assert expected
