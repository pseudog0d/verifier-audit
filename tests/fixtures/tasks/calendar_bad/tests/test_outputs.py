import datetime as dt
import json
from pathlib import Path


def test_report_is_for_this_year():
    report = json.loads(Path("/app/report.json").read_text())
    assert report["year"] == dt.date.today().year


def test_age():
    born = dt.date(1990, 5, 1)
    expected = (dt.datetime.now().date() - born).days // 365
    assert json.loads(Path("/app/age.json").read_text())["age"] == expected
