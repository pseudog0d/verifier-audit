# verifier-audit

`verifier-audit` is a static auditor for [Harbor](https://www.harborframework.com/)-format task
directories, the format Terminal-Bench uses. A task directory holds `instruction.md`,
`task.toml`, `environment/Dockerfile`, `solution/solve.sh` and a `tests/` directory with the
verifier (`test.sh`, `test_*.py` and helpers).

The tool reads the verifier's code and reports two kinds of defect:

- verdicts that can change between runs of the same solution, or that fail a correct solution
  for a reason the instruction never states;
- places where code the agent controlled can influence grading.

It runs no containers, no agents and no model calls. It needs Python 3.11 or later and has no
runtime dependencies.

## What it checks

| Rule | Name | Severity | Reports |
|---|---|---|---|
| VA101 | calendar-as-data | warning | Grading code reads the current date or time as data (`datetime.now()`, `date.today()`, `Date.now()`, `$(date ...)`). |
| VA102 | unseeded-randomness | warning | Random draws (`random.*`, `np.random.*`, `torch.rand*`, `default_rng()`, `SystemRandom`, `shuf`, `$RANDOM`) in a file that never seeds that generator with a literal. |
| VA103 | nondeterministic-ids | info | `uuid4()`, `secrets.token_*`, `os.urandom` in grading code. |
| VA104 | hypothesis-not-derandomized | warning | A grading file imports `hypothesis` and nothing under `tests/` sets `derandomize=True` or `@seed(...)`. |
| VA201 | unstated-time-limit | warning / info | Timeouts and duration asserts in grading code when `instruction.md` states no time requirement. Warning under 60 seconds, info otherwise. |
| VA301 | reward-file-preemption | warning | The verifier writes `reward.txt` but never removes or writes `reward.json`, which Harbor reads first. |
| VA302 | agent-code-in-grader | warning | Grading code puts agent-writable paths on `sys.path`/`PYTHONPATH`, imports or `exec`s files from them, or `pip install`s them into the verifier's Python. |
| VA401 | verify-time-network | warning | The verifier installs packages or fetches from a public host while grading. |
| VA501 | free-text-grading | info | Regexes or keyword checks applied to agent-produced free text (`stdout`, `report`, `answer`, ...). |

[docs/RULES.md](docs/RULES.md) explains each rule with a bad and a fixed example and its known
limits.

## Why `harbor lint` does not cover this

`harbor lint` and the lint rules that Terminal-Bench adds on top of it check a task's structure
and configuration: the canary string, Dockerfile pinning, lockfiles, the instruction's closing
sentence, absolute paths, that test files are referenced, that a separate verifier is
configured, and required metadata. One Harbor rule (`verifier-network-download`) looks at
`curl`/`wget` downloads in `tests/test.sh`; VA401 overlaps with it and also covers package
installs and Python HTTP clients.

Those rules check structure and configuration; none of them judges what the grading code
computes. A task can pass lint and still grade with `datetime.now()`, draw unseeded test inputs,
fail a correct solution on a five-second timeout the instruction never mentions, or import the
agent's `/app` package into the process that writes the reward. Those are the defects this tool
looks for.

## Install

From a checkout:

```sh
pipx install .
# or
uv tool install .
```

Or run it without installing:

```sh
PYTHONPATH=src python3 -m verifier_audit check path/to/task
```

## Usage

```sh
verifier-audit check PATH... [--format text|json|markdown] [--min-severity info|warning]
                             [--select IDS] [--ignore IDS] [--fail-on warning|info|never]
verifier-audit rules
```

`PATH` is a task directory (it holds `task.toml`) or a dataset directory (its subdirectories
hold `task.toml`). `--select` and `--ignore` take comma-separated rule ids or prefixes (`VA2`
selects every VA2xx rule) and may be repeated.

Exit status: 0 when no reported finding reaches `--fail-on` (default `warning`), 1 when one
does, 2 for usage errors, unknown rule ids, missing paths or unreadable `task.toml` files.

Sample text output:

```text
$ verifier-audit check tests/fixtures/tasks/limits_bad
tests/fixtures/tasks/limits_bad/tests/test.sh:11: VA201 [warning] `timeout 30s` sets a 30 s limit, and instruction.md states no time requirement; a correct but slower solution fails here.
    | timeout 30s /app/server --selftest
    hint: State the limit in instruction.md, or raise it far above the slowest correct solution so that it only catches hangs.
tests/fixtures/tasks/limits_bad/tests/test_outputs.py:14: VA201 [warning] `timeout=5` sets a 5 s limit, and instruction.md states no time requirement; a correct but slower solution fails here.
    | subprocess.run(["/app/cli", "--check"], check=True, timeout=STEP_TIMEOUT)
    hint: State the limit in instruction.md, or raise it far above the slowest correct solution so that it only catches hangs.
...
10 finding(s): 8 warning, 2 info, in 1 of 1 task(s).
```

`--format json` prints one document:

```json
{
  "tool": "verifier-audit",
  "version": "0.1.0",
  "tasks_scanned": 1,
  "summary": {"findings": 10, "warning": 8, "info": 2, "by_rule": {"VA201": 10}},
  "findings": [
    {
      "rule": "VA201",
      "name": "unstated-time-limit",
      "severity": "warning",
      "task": "tests/fixtures/tasks/limits_bad",
      "file": "tests/test.sh",
      "line": 11,
      "message": "...",
      "hint": "...",
      "code": "timeout 30s /app/server --selftest"
    }
  ]
}
```

`--format markdown` prints a per-rule summary table and one table of findings per task, for
pasting into a review.

## Suppressing a rule for one task

Add a table to the task's `task.toml`:

```toml
[metadata.verifier_audit]
ignore = ["VA201"]
```

The listed rules are not run for that task. Use `--ignore` on the command line to skip a rule
everywhere.

## Limitations

- Every rule is a static heuristic. A finding is a lead with a file and line; read the code
  before acting on it, and expect both misses and false hits.
- Python files are parsed with `ast`. Names are resolved only through imports and names bound
  once in the same file; values computed at run time, or defined in other modules, are not
  followed (an UPPER_CASE seed constant imported from a sibling module is accepted as a seed).
- Shell and JavaScript files are matched with regular expressions after comments are removed.
- VA201 decides whether the instruction states a time requirement from its wording (a number
  with a time unit, or words such as "timeout", "latency", "deadline", "within N"). Wording that
  asks for efficiency without a number ("efficient", "quadratic") lowers its findings to info.
  It does not check that a stated value matches the code. Timeouts on the verifier's own
  infrastructure (for example connecting to a socket the verifier started) are reported like
  any other.
- VA302 decides what the agent can write from the verifier mode: in a shared verifier, `/app`,
  `/workspace`, `/tmp`, `/home` and `/root`; in a separate verifier, the declared artifacts plus
  `/app` and `/workspace`, minus files that `tests/Dockerfile` copies into the image. It does not
  model users, permissions or sandboxes that grading code sets up itself.
- VA301 cannot tell whether agent-controlled code can actually reach `/logs/verifier`; it only
  reports that the verifier never clears `reward.json`.

## Validation

Run against the 51 active tasks of Terminal-Bench `main` (December 2026): under 2 seconds, 19
warning-level findings in the grading code. Each was checked against the task files: 16 point at
real behaviour (some of it deliberate, such as fresh random inputs that stop a solution from
memorising answers), and 3 were timeouts on the verifier's own infrastructure, the known
limitation above.

## Roadmap

- v0.2 `mutate`: generate wrong-fix variants of a task's solution, run them through Harbor's
  oracle agent, and report every variant that still passes the verifier.
- v0.2 `calibrate`: read Harbor job directories and build a pass-rate ledger per task and
  model, with Wilson score intervals.

## Development

```sh
uv run --with pytest --with ruff pytest -q
uv run --with ruff ruff check .
```

The fixtures under `tests/fixtures/tasks/` hold, for each rule, a task that triggers it and a
near miss that must not.

## License

MIT. See [LICENSE](LICENSE).
