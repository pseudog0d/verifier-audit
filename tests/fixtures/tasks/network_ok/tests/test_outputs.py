import urllib.request

import requests

BASE = "http://127.0.0.1:5000"


def test_local_service():
    assert requests.get(f"{BASE}/items", timeout=600).status_code == 200
    with urllib.request.urlopen("http://localhost:5000/health", timeout=600) as resp:
        assert resp.status == 200
    assert requests.post("http://api/submit", json={}, timeout=600).ok
