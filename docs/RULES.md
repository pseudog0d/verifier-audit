# Rules

Every rule reads the grading code of one task: the files under `tests/` with suffixes `.py`,
`.sh`, `.bash`, `.js`, `.mjs`, `.cjs`, `.ts`, `.mts` and `.cts`. Comments are removed before
matching. Python files are parsed with `ast` where a rule needs names or values; shell and
JavaScript files are matched with regular expressions.

Each finding has a rule id, a severity (`warning` or `info`), a file, a line, a message and a
fix hint. Any rule can be turned off for one task in `task.toml`:

```toml
[metadata.verifier_audit]
ignore = ["VA101"]
```

---

## VA101 calendar-as-data (warning)

**Why.** A test that compares against today's date passes on the day it was written and fails
later, or fails near midnight, or in another time zone. The same solution gets a different
verdict depending on when it is graded.

**Reports.** Python `datetime.now/utcnow/today`, `date.today`, argument-less
`time.localtime()/gmtime()/ctime()/asctime()`, pandas `Timestamp.now/today`, and
`datetime64('now')`, `Timestamp('now')`, `to_datetime('today')`. JavaScript `Date.now()` and
argument-less `new Date()`. Shell `$(date ...)` and backticked `date`. Import aliases are
followed (`from datetime import datetime as dt; dt.now()`).

A read whose value only becomes a timestamp field (`{"ts": datetime.now()}`, `created_at = ...`),
a log line (`print`, `logging`), or a duration (`datetime.now() - start`) is reported as info:
it is a defect only if some check later compares that value.

Bad:

```python
def test_report_year():
    assert report["year"] == datetime.date.today().year
```

Fixed:

```python
REPORT_DATE = datetime.date(2024, 1, 15)  # the date the input data describes


def test_report_year():
    assert report["year"] == REPORT_DATE.year
```

**Known limits.** The rule does not follow the value to a comparison; a warning can be a log
timestamp built in a way the sink check does not recognise. `time.time()` is not reported,
because it is mostly used to measure durations.

---

## VA102 unseeded-randomness (warning)

**Why.** A test that draws random inputs checks a different case on every run. A solution with
a bug that only some inputs reach passes on one run and fails on the next.

**Reports.** Calls to `random.<draw>` (`randint`, `choice`, `shuffle`, `sample`, `uniform`,
...), `numpy.random.<draw>`, `torch.rand/randn/randint/randperm/...`, argument-less
`default_rng()`, `Random()` or `RandomState()`, any `SystemRandom`, and in shell scripts `shuf`
and `$RANDOM`; `Math.random()` in JavaScript.

A draw is not reported when the same file seeds its generator with a literal: `random.seed(7)`
covers `random.*`, `np.random.seed(7)` covers `np.random.*`, `torch.manual_seed(7)` covers
`torch.*`, and a `torch` call with `generator=` built from `torch.Generator().manual_seed(7)` is
covered. `seed_everything(7)` and `set_seed(7)` cover all three. A seed may be a literal, a
name bound once to a literal, or an UPPER_CASE constant imported from another module. Bash
`RANDOM=42` seeds `$RANDOM`, and `shuf --random-source=...` is not reported.

Seeds are matched to their generator: `random.seed(7)` does not make `np.random.rand()`
repeatable, so that call is still reported.

Bad:

```python
def test_sorting():
    values = [random.randint(0, 1000) for _ in range(50)]
    assert run_sort(values) == sorted(values)
```

Fixed:

```python
random.seed(20240115)


def test_sorting():
    values = [random.randint(0, 1000) for _ in range(50)]
    assert run_sort(values) == sorted(values)
```

**Known limits.** The seed may run after the draw, or only in some code paths; the rule only
checks that a seed exists in the file. A seed in `conftest.py` does not count for another file.
Some tasks draw fresh values on purpose so that a solution cannot memorise them; the rule still
reports them, because the verdict can then differ between runs.

---

## VA103 nondeterministic-ids (info)

**Why.** Random identifiers are fine for temporary names and nonces. Used as test inputs or
expected values, they make every run grade a different case.

**Reports.** `uuid.uuid1()`, `uuid.uuid4()`, `secrets.token_bytes/hex/urlsafe`,
`secrets.choice/randbelow/randbits`, `os.urandom`, `os.getrandom`; in shell scripts `uuidgen`,
`openssl rand`, `/dev/urandom`; in JavaScript `crypto.randomUUID()` and `randomBytes()`.

Bad:

```python
def test_parse():
    record_id = uuid.uuid4().hex
    assert parse(f"id={record_id}") == {"id": record_id}
```

Fixed:

```python
def test_parse():
    record_id = "3f2a9c0e"
    assert parse(f"id={record_id}") == {"id": record_id}
```

**Known limits.** Info only: the tool cannot tell a nonce from a test input.

---

## VA104 hypothesis-not-derandomized (warning)

**Why.** Hypothesis draws new examples on every run and keeps a local example database. A
property test can pass on the author's machine and fail on the verifier's run, or the reverse.

**Reports.** A grading file that imports `hypothesis` when nothing under `tests/` (Python,
shell, `pytest.ini`, `setup.cfg`, `pyproject.toml`, ...) contains `derandomize=True`, an
`@seed(...)` decorator or `--hypothesis-seed`.

Bad:

```python
@given(st.integers())
def test_roundtrip(n):
    assert decode(encode(n)) == n
```

Fixed (in `tests/conftest.py`):

```python
from hypothesis import settings

settings.register_profile("verifier", derandomize=True, database=None)
settings.load_profile("verifier")
```

**Known limits.** The rule does not check that the derandomized profile is the one loaded.

---

## VA201 unstated-time-limit (warning under 60 s, info otherwise)

**Why.** A time limit the instruction does not state turns "correct but slower than the
author's machine" into a failure. The agent cannot know it has to be fast. Short limits are the
risk; long limits are usually guards against hangs, so they are reported as info.

**Reports.**

- `timeout=<n>` keyword arguments (also `timeout_s`, `timeout_sec`, `timeout_seconds`,
  `timeout_ms`), resolving names bound once to a literal;
- `pytest.mark.timeout(<n>)`, `signal.alarm(<n>)`, `signal.setitimer(..., <n>)`,
  `asyncio.wait_for(..., <n>)`;
- shell `timeout <n>[smhd]` (with `-k`, `-s`, `--preserve-status` and variables assigned a
  literal in the same script) and `pytest --timeout=<n>`;
- asserts that compare a duration-named value (`elapsed`, `duration`, `runtime`, `latency`,
  `took`, `seconds`, or `time.monotonic() - start`) against a literal, and `if` statements whose
  over-the-limit branch fails the check (raises, asserts, calls `pytest.fail`, appends to a
  `failures` list or returns `False`).

Playwright timeouts are in milliseconds and are converted (`page.goto(url, timeout=20000)` is
20 seconds); so are names ending in `_ms`.

The rule runs only when `instruction.md` states no time requirement. A time requirement is a
number with a time unit (ms, s, sec, seconds, min, minutes) or the words time limit, timeout,
latency, deadline, or "within N". Terminal-Bench's standard closing sentence, "You have N
seconds to complete this task. ...", is removed first: it is about the agent's own budget.

When the instruction asks for speed in words but gives no number ("efficient", "performance",
"quadratic", "complexity", "O(n log n)"), the limit in the test is still unstated, but a solver
was warned: every finding drops to info and its message quotes the wording.

A timeout is not reported when running out of time cannot fail the verdict by itself: inside a
`finally` or `except` block, in a function named for cleanup (`close`, `stop`, `shutdown`,
`cleanup`, `teardown`, ...), on `Thread.join`, on `wait` of a `threading.Event` or similar
primitive, or inside a `try` whose handler catches the timeout and only passes, continues or
logs.

Bad:

```python
def test_cli():
    subprocess.run(["/app/cli", "--check"], check=True, timeout=5)
```

Fixed, either in the instruction:

```markdown
`/app/cli --check` must finish within 5 seconds.
```

or in the test, with a limit that only catches hangs:

```python
def test_cli():
    subprocess.run(["/app/cli", "--check"], check=True, timeout=600)
```

**Known limits.** The rule does not check that a stated limit matches the code. Timeouts on
the verifier's own infrastructure (waiting for a socket the verifier started, fetching from a
service it runs) are reported like any other and need a human read.

---

## VA301 reward-file-preemption (warning)

**Why.** Harbor reads `/logs/verifier/reward.json` before `/logs/verifier/reward.txt`. A
verifier that only writes `reward.txt` leaves room for a `reward.json` written earlier by code
the agent controlled; that file then decides the reward.

**Reports.** A grading file writes `reward.txt` and no grading file mentions `reward.json`,
removes `/logs/verifier/*`, or deletes the directory.

Bad:

```bash
if pytest /tests/test_outputs.py; then echo 1 > /logs/verifier/reward.txt; fi
```

Fixed:

```bash
rm -f /logs/verifier/reward.json /logs/verifier/reward.txt
if pytest /tests/test_outputs.py; then echo 1 > /logs/verifier/reward.txt; else echo 0 > /logs/verifier/reward.txt; fi
```

**Known limits.** The rule does not check whether agent-controlled code can reach
`/logs/verifier` (for example when it runs in a sandbox that hides the directory). Any mention
of `reward.json` counts as handling it.

---

## VA302 agent-code-in-grader (warning)

**Why.** Code the agent wrote, once imported into the verifier's Python process, runs with the
verifier's privileges. It can patch the functions the tests call, replace `assert` helpers,
write the reward file, or end the process with success.

**Reports.**

- `sys.path.insert/append/extend`, `site.addsitedir`,
  `importlib.util.spec_from_file_location`, `importlib.machinery.SourceFileLoader`,
  `runpy.run_path`, and `exec(open(P).read())` / `exec(Path(P).read_text())` on an
  agent-writable path, resolved through constants, `Path(...) / ...`, `os.path.join` and
  f-strings;
- in shell scripts, `pip install` / `uv pip install` of an agent-writable path or requirements
  file, and `PYTHONPATH=` entries that are agent-writable.

Agent-writable means: in a shared verifier, anything under `/app`, `/workspace`, `/tmp`, `/home`
or `/root`; in a separate verifier (`[verifier] environment_mode = "separate"`), the declared
`artifacts` and a directory that directly holds one, plus `/app` and `/workspace`, minus files
that `tests/Dockerfile` copies into the image. `/tests` and `/opt` are verifier-owned.

Reported as info instead: the same load inside a string (a runner script passed to
`python -c`), which runs in a separate process; and a `pip install` that targets another
environment (`--target`, `--prefix`, or a pip named by a virtualenv path such as
`/appvenv/bin/pip`).

Bad:

```python
sys.path.insert(0, "/app")
from solution import solve


def test_solve():
    assert solve(3) == 9
```

Fixed:

```python
def test_solve():
    out = subprocess.run(
        [
            "runuser",
            "-u",
            "nobody",
            "--",
            "python3",
            "-c",
            "import sys; sys.path.insert(0, '/app'); from solution import solve; print(solve(3))",
        ],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert out.stdout.strip() == "9"
```

**Known limits.** Paths that are not literal (read from the environment, computed at run time)
are not followed. Running pytest from `/app` with `python -m pytest`, which puts the working
directory on `sys.path`, is not detected. Sandboxes, users and permissions set up by the
grading code are not modelled.

---

## VA401 verify-time-network (warning)

**Why.** A verifier that installs packages or downloads data while grading depends on a package
index, a mirror or a web site being up and unchanged, and fails outright when the verifier runs
without network.

**Reports.** In shell scripts: `pip install` and `pip download` (also with `pip3` or a
versioned command such as `pip3.12`), `uv pip install`, `uv add`, `uv sync`, `uv tool install`,
`uv run --with`, `uvx`, `npm install/ci`, `yarn`/`pnpm install`,
`apt-get install/update`, `apk add`, `conda install`, `gem install`, `cargo install`,
`go install/get`; `curl`, `wget` and `git clone` of a URL on a public host, or piped into a
shell. In Python: HTTP calls (`get`, `post`, `urlopen`, `Request`, `goto`, ...) whose URL
resolves to a public host, and `pip`/`apt-get`/`npm` install commands in subprocess arguments.

Not reported: localhost, loopback and private addresses, host names without a dot (compose
service names), installs with `--no-index` or `--offline`, and `echo`/`printf` lines that only
mention a command.

Bad:

```bash
pip install pytest==8.4.1
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Fixed (in `tests/Dockerfile` or the environment image):

```dockerfile
RUN pip install --no-cache-dir pytest==8.4.1
```

**Known limits.** URLs built at run time are not followed. Some tasks install the agent's
declared dependencies at verify time on purpose; the rule reports them, because the verdict
then depends on the network.

---

## VA501 free-text-grading (info)

**Why.** A test that searches prose for a pattern or a keyword grades wording, not behaviour. A
correct answer phrased differently fails; a wrong answer that mentions the keyword passes. It is
fair only when the instruction fixes the exact form of the output.

**Reports.** `re.search/match/fullmatch/findall/finditer` (and the same methods on a compiled
pattern bound in the file) applied to a value whose name contains output, stdout, stderr,
report, answer, log, text, response, content or message; `k in <that>.lower()`; and
`any(k in <that> ...)` / `all(k in <that> ...)`.

Bad:

```python
assert "deadlock" in report.lower()
```

Fixed:

```python
# instruction.md: write {"root_cause": "<one of: deadlock, race, leak>"} to /app/answer.json
assert json.loads(Path("/app/answer.json").read_text()) == {"root_cause": "deadlock"}
```

**Known limits.** Info only. The subject is recognised by its name, so a regex over a file of
code named `text` is reported, and free text held in a variable with another name is not.
