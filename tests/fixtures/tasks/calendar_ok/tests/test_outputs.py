import datetime
import json
import logging
import time
from pathlib import Path

LOG = logging.getLogger(__name__)
# datetime.now() in a comment is not code.
FIXED_DAY = datetime.date(2024, 1, 15)


def test_report_uses_fixed_day():
    report = json.loads(Path("/app/report.json").read_text())
    assert report["day"] == FIXED_DAY.isoformat()


def test_duration_uses_monotonic():
    start = time.monotonic()
    Path("/app/answer.json").read_text()
    assert time.monotonic() - start >= 0


def test_audit_record_timestamp_is_not_compared():
    record = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(), "ok": True}
    Path("/tmp/audit.log").write_text(json.dumps(record))
    print("checked at", datetime.datetime.now())
    LOG.info("done at %s", datetime.datetime.now())
    assert record["ok"]
