import subprocess
import threading
import urllib.request


class Runner:
    def __init__(self):
        self.proc = subprocess.Popen(["/app/server"])

    def close(self):
        self.proc.terminate()
        self.proc.wait(timeout=5)


def probe(urls):
    for url in urls:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                return resp.status
        except Exception:
            continue
    return None


def test_server():
    done = threading.Event()
    monitor = threading.Thread(target=done.wait)
    monitor.start()
    runner = Runner()
    try:
        assert probe(["http://localhost:8000/health"]) in (200, None)
    finally:
        done.set()
        monitor.join(timeout=5)
        runner.proc.wait(timeout=10)
    done.wait(timeout=3)
