import json
import shutil

import pytest

from verifier_audit.cli import main
from verifier_audit.rules import ALL_RULES


def test_clean_task_exits_zero(fixtures_dir, capsys):
    assert main(["check", str(fixtures_dir / "clean")]) == 0
    assert "0 finding(s)" in capsys.readouterr().out


def test_warning_exits_one(fixtures_dir):
    assert main(["check", str(fixtures_dir / "reward_bad")]) == 1


def test_fail_on_never_and_info(fixtures_dir):
    info_only = str(fixtures_dir / "ids_bad")
    assert main(["check", info_only]) == 0
    assert main(["check", info_only, "--fail-on", "info"]) == 1
    assert main(["check", str(fixtures_dir / "reward_bad"), "--fail-on", "never"]) == 0


def test_min_severity_hides_info(fixtures_dir, capsys):
    main(["check", str(fixtures_dir / "ids_bad"), "--min-severity", "warning"])
    assert "VA103" not in capsys.readouterr().out


def test_json_schema(fixtures_dir, capsys):
    main(["check", str(fixtures_dir / "random_bad"), "--format", "json"])
    document = json.loads(capsys.readouterr().out)
    assert document["tool"] == "verifier-audit"
    assert document["tasks_scanned"] == 1
    assert document["summary"]["warning"] == len(document["findings"])
    assert document["summary"]["by_rule"] == {"VA102": 7}
    finding = document["findings"][0]
    assert set(finding) == {
        "rule", "name", "severity", "task", "file", "line", "message", "hint", "code",
    }  # fmt: skip
    assert finding["rule"] == "VA102"
    assert finding["name"] == "unseeded-randomness"
    assert finding["severity"] == "warning"
    assert isinstance(finding["line"], int)


def test_select_and_ignore(fixtures_dir, capsys):
    path = str(fixtures_dir / "agent_code_bad")
    main(["check", path, "--format", "json", "--select", "VA401"])
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"VA401"}
    main(["check", path, "--format", "json", "--ignore", "VA401,VA3"])
    assert json.loads(capsys.readouterr().out)["findings"] == []


def test_unknown_rule_id_is_an_error(fixtures_dir, capsys):
    assert main(["check", str(fixtures_dir / "clean"), "--select", "VA999"]) == 2
    assert "unknown rule id" in capsys.readouterr().err


def test_suppression_in_task_toml(fixtures_dir, capsys):
    assert main(["check", str(fixtures_dir / "suppressed"), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["findings"] == []


def test_dataset_directory(fixtures_dir, capsys):
    main(["check", str(fixtures_dir), "--format", "json", "--fail-on", "never"])
    document = json.loads(capsys.readouterr().out)
    assert document["tasks_scanned"] == len(list(fixtures_dir.glob("*/task.toml")))


def test_overlapping_scan_paths_count_task_once(fixtures_dir, tmp_path, capsys):
    task = shutil.copytree(fixtures_dir / "reward_bad", tmp_path / "reward_bad")

    def scan(*paths):
        assert main(["check", *map(str, paths), "--format", "json"]) == 1
        return json.loads(capsys.readouterr().out)

    expected = scan(task)
    assert expected["tasks_scanned"] == 1
    assert expected["summary"]["warning"] == 1
    assert [f["rule"] for f in expected["findings"]] == ["VA301"]
    assert scan(tmp_path, task) == expected
    assert scan(task, tmp_path) == expected


def test_markdown_report(fixtures_dir, capsys):
    main(["check", str(fixtures_dir / "reward_bad"), "--format", "markdown"])
    out = capsys.readouterr().out
    assert out.startswith("# verifier-audit report")
    assert "| VA301 | reward-file-preemption | 1 | 1 | 1 |" in out
    assert "## reward_bad" in out


def test_missing_path_and_bad_toml(tmp_path, capsys):
    assert main(["check", str(tmp_path / "missing")]) == 2
    (tmp_path / "task.toml").write_text("not = [valid")
    assert main(["check", str(tmp_path)]) == 2
    assert "cannot read task.toml" in capsys.readouterr().err


def test_partial_scan_errors_with_fail_on_never(fixtures_dir, tmp_path, capsys):
    bad_toml = tmp_path / "task.toml"
    bad_toml.write_text("not = [valid")
    valid = str(fixtures_dir / "reward_bad")
    flags = ["--format", "json", "--fail-on", "never"]

    assert main(["check", str(tmp_path), valid, *flags]) == 2
    captured = capsys.readouterr()
    assert str(bad_toml) in captured.err
    document = json.loads(captured.out)
    assert document["tasks_scanned"] == 1
    assert document["summary"]["by_rule"] == {"VA301": 1}

    assert main(["check", valid, *flags]) == 0


def test_rules_command(capsys):
    assert main(["rules"]) == 0
    out = capsys.readouterr().out
    for rule in ALL_RULES:
        assert rule.id in out and rule.name in out


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert "0.1.0" in capsys.readouterr().out
