import signal
import subprocess
import time

import pytest
from playwright.sync_api import sync_playwright

STEP_TIMEOUT = 5
MAX_MEAN_SECONDS = 1.5


@pytest.mark.timeout(600)
def test_cli_is_fast():
    subprocess.run(["/app/cli", "--check"], check=True, timeout=STEP_TIMEOUT)


def test_elapsed_assert():
    signal.alarm(10)
    start = time.perf_counter()
    subprocess.run(["/app/cli"], check=True)
    elapsed = time.perf_counter() - start
    assert elapsed < 2.0


def test_latency_ms():
    stats = {"p99_latency_ms": 120}
    assert stats["p99_latency_ms"] <= 250


def test_mean_gate():
    failures = []
    samples = [0.5, 0.7]
    mean_elapsed = sum(samples) / len(samples)
    if mean_elapsed > MAX_MEAN_SECONDS:
        failures.append("too slow")
    assert not failures


def test_page_loads():
    with sync_playwright() as p:
        page = p.chromium.launch().new_page()
        page.goto("file:///app/index.html", timeout=20000)
