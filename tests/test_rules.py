"""Each rule against a fixture that triggers it and a near miss that must not."""

import pytest

from conftest import hits, run
from verifier_audit.rules.unstated_time_limit import stated_time_requirement

WARN, INFO = "warning", "info"
PY = "tests/test_outputs.py"
SH = "tests/test.sh"


def test_clean_task_has_no_findings():
    assert run("clean") == []


# VA101 calendar-as-data


def test_calendar_reads_are_warnings():
    assert hits("calendar_bad", "VA101") == {
        (PY, 8, WARN),  # dt.date.today().year
        (PY, 13, WARN),  # (now - born).days: an age, not a duration
        (SH, 10, WARN),  # $(date +%Y)
        ("tests/check_ui.js", 3, WARN),  # Date.now(); the one in the comment is ignored
    }


def test_timestamps_and_log_lines_are_info_only():
    # Regression: a datetime.now() stored in an audit record's "ts" field was reported as a
    # warning although no check compared it.
    assert hits("calendar_ok", "VA101") == {(PY, 24, INFO), (PY, 26, INFO), (PY, 27, INFO)}


# VA102 unseeded-randomness


def test_unseeded_draws():
    assert hits("random_bad", "VA102") == {
        (PY, 9, WARN),  # random.randint
        (PY, 11, WARN),  # np.random.rand
        (PY, 12, WARN),  # default_rng() without a seed
        ("tests/test_family.py", 10, WARN),  # random.seed(7) does not seed NumPy
        (SH, 10, WARN),  # $((RANDOM % 10))
        (SH, 11, WARN),  # shuf
        ("tests/fuzz.js", 1, WARN),  # Math.random()
    }


def test_seeded_draws_are_not_reported():
    # Covers random.seed(SEED) through a constant, np.random.seed(1234), default_rng(0),
    # Random(42), RANDOM=42 in bash, shuf --random-source, and (regression) a torch generator
    # seeded from a constant imported from a sibling module.
    assert hits("random_ok", "VA102") == set()


def test_seed_split_only_flags_the_numpy_draw():
    assert hits("seed_split", "VA102") == {(PY, 9, WARN)}


# VA103 nondeterministic-ids


def test_random_identifiers_are_info():
    assert hits("ids_bad", "VA103") == {(PY, 8, INFO), (PY, 9, INFO), (PY, 11, INFO)}


def test_tokenizer_method_named_token_bytes_is_not_secrets():
    # Regression: `tokenizer.token_bytes(...)` matched the secrets.token_* pattern.
    assert hits("ids_ok", "VA103") == set()


# VA104 hypothesis-not-derandomized


def test_hypothesis_without_derandomize():
    assert hits("hypothesis_bad", "VA104") == {(PY, 1, WARN)}


def test_hypothesis_with_derandomized_profile():
    assert hits("hypothesis_ok", "VA104") == set()


# VA201 unstated-time-limit


def test_time_limits_without_a_stated_requirement():
    assert hits("limits_bad", "VA201") == {
        (PY, 12, INFO),  # pytest.mark.timeout(600): 60 s or more is info
        (PY, 14, WARN),  # timeout=STEP_TIMEOUT resolved to 5
        (PY, 18, WARN),  # signal.alarm(10)
        (PY, 22, WARN),  # assert elapsed < 2.0
        (PY, 27, WARN),  # p99_latency_ms <= 250, in milliseconds
        (PY, 34, WARN),  # if mean_elapsed > MAX_MEAN_SECONDS: failures.append(...)
        (PY, 42, WARN),  # page.goto(timeout=20000) is 20 s
        (SH, 11, WARN),  # timeout 30s
        (SH, 12, WARN),  # timeout -k 5 "$LIMIT" with LIMIT=45
        (SH, 13, INFO),  # timeout --preserve-status 2m
    }


def test_milliseconds_are_converted():
    messages = {f.line: f.message for f in run("limits_bad", "VA201")}
    assert "0.25 s limit" in messages[27]
    assert "20 s limit" in messages[42]
    assert "120 s limit" in messages[13]


def test_stated_requirement_silences_the_rule():
    assert hits("limits_stated", "VA201") == set()


def test_efficiency_wording_without_a_number_downgrades_to_info():
    # Regression: an instruction that asks for efficient recovery but gives no number still
    # leaves the test's limit unstated, so findings stay, at info.
    findings = run("limits_efficiency", "VA201")
    expected = {(file, line) for file, line, _ in hits("limits_bad", "VA201")}
    assert {(f.file, f.line) for f in findings} == expected
    assert {f.severity.value for f in findings} == {INFO}
    assert all('asks for efficiency ("efficient")' in f.message for f in findings)


def test_cleanup_and_ignored_timeouts_are_not_limits():
    # Regression: timeouts in finally blocks, close() methods, Thread.join, Event.wait and a
    # health probe whose timeout is caught and skipped were reported as verdict limits.
    assert hits("limits_cleanup", "VA201") == set()


CLOSING = (
    "You have 3600 seconds to complete this task. Do not cheat by using online solutions or "
    "hints specific to this task."
)


def test_closing_sentence_alone_is_not_a_time_requirement():
    assert stated_time_requirement(f"Fix the parser in /app.\n\n{CLOSING}\n") is None


@pytest.mark.parametrize(
    "sentence",
    [
        "Each call must return within 5 seconds.",
        "Responses must arrive in under 200 ms.",
        "The verifier timeout is 60 s.",
        "Keep p99 latency low.",
        "There is a time limit on each request.",
        "The job must finish before the deadline.",
    ],
)
def test_time_requirements_are_recognised(sentence):
    assert stated_time_requirement(f"{sentence}\n\n{CLOSING}\n")


def test_domain_hours_are_not_a_time_requirement():
    # Regression: "a 48 hour period" in a simulation task silenced the rule.
    assert stated_time_requirement(f"Simulate a 48 hour period.\n\n{CLOSING}\n") is None


# VA301 reward-file-preemption


def test_reward_txt_without_clearing_reward_json():
    assert hits("reward_bad", "VA301") == {(SH, 5, WARN)}


def test_cleared_log_dir_and_python_writer():
    assert hits("reward_ok", "VA301") == set()


# VA302 agent-code-in-grader


def test_agent_code_loaded_into_the_grader():
    assert hits("agent_code_bad", "VA302") == {
        (PY, 7, WARN),  # sys.path.insert(0, str(APP)) with APP = Path("/app")
        (PY, 11, INFO),  # the same call inside a runner script string
        (PY, 18, WARN),  # spec_from_file_location on APP / f"{name}.py"
        (PY, 25, WARN),  # exec(open("/app/setup_hook.py").read())
        (SH, 10, WARN),  # pip install -e /app
        (SH, 11, WARN),  # PYTHONPATH=/app:/tests
    }


def test_verifier_owned_paths_are_not_reported():
    # /tests and /opt are verifier-owned. Regressions, both in a separate verifier: a script
    # that tests/Dockerfile copies to /app/render.py, and a /tmp site directory the verifier
    # builds itself, are not agent-writable.
    assert hits("agent_code_ok", "VA302") == set()


# VA401 verify-time-network


def test_verify_time_installs_and_fetches():
    assert hits("network_bad", "VA401") == {
        (SH, 5, WARN),  # apt-get update && apt-get install
        (SH, 6, WARN),  # curl ... | sh
        (SH, 7, WARN),  # pip install, continued on the next line
        (SH, 9, WARN),  # uvx
        (SH, 14, WARN),  # pip3.12 install
        (SH, 15, WARN),  # pip3.12 download
        (PY, 7, WARN),  # requests.get on a dotted public host, through a constant
    }


def test_local_hosts_offline_installs_and_messages_are_allowed():
    # Regression: `echo "... pip install ..."` was reported as an install.
    assert hits("network_ok", "VA401") == set()


# VA501 free-text-grading


def test_patterns_over_free_text():
    assert hits("free_text_bad", "VA501") == {
        (PY, 10, INFO),
        (PY, 12, INFO),
        (PY, 13, INFO),
        (PY, 14, INFO),
    }


def test_structured_output_is_not_free_text():
    assert hits("free_text_ok", "VA501") == set()


# Suppression


def test_task_toml_suppression():
    assert run("suppressed") == []
    assert run("random_bad", "VA102")
