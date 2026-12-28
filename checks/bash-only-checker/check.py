"""One variant per disposable container. Only generated files inside the container are changed."""

import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from shutil import copytree


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def call(*args, check=True):
    return subprocess.run(args, check=check, cwd="/app", capture_output=True, text=True)


variant = sys.argv[1]
for line in Path("sources.txt").read_text().splitlines()[1:]:
    expected, name, url = line.split()
    assert digest(Path(".inputs") / name) == expected, url

# Rebuild exactly the upstream tasks. Do not run the other nine checkers.
call(sys.executable, "-I", "-B", "/work/.inputs/make_tasks.py", "/tmp/tasks")
tasks = Path("/tmp/tasks")
assert len(list(tasks.glob("*/instruction.md"))) == 10
source = tasks / "new-files"
app = Path("/app")
for src, dst in [
    ("environment/files", "/app"),
    ("solution", "/solution"),
    ("tests", "/tests"),
]:
    copytree(source / src, dst, dirs_exist_ok=True)
call("git", "init", "-q", ".")
call("git", "add", "-A")
call("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start")

if variant != "original":
    call("bash", "/solution/solve.sh")
    call("diff", "--exclude=.git", "-r", "/solution/files", "/app")
    if variant != "reference":
        call("git", "apply", "--unidiff-zero", f"/work/patches/{variant}.diff")

checks = {
    Path(
        "/tests/test.sh"
    ): "57c6360f3c79747175e8c7c82f22c34db2cab9326473cb3c8df5c6ebe0d20120",
    Path(
        "/tests/check.py"
    ): "b2784e65b7096266cb91e55e229f6583db3eb512e96c868d38f987389a2e3879",
}
assert all(digest(file) == expected for file, expected in checks.items())
reward_file = Path("/logs/verifier/reward.txt")
assert not reward_file.exists()
checker = call("bash", "/tests/test.sh")
reward = reward_file.read_text()
assert reward in ("0\n", "1\n")
assert all(digest(file) == expected for file, expected in checks.items())
if variant == "original":
    print(
        f"Python {sys.version.split()[0]} | generated 10 tasks | tested new-files only"
    )
    for file, expected in checks.items():
        print(f"{expected}  {file}")
print(f"\n[{variant}]")
if variant != "original":
    print(f"{digest(app / 'slug/core.py')}  slug/core.py")
print(f"wrapper_exit={checker.returncode} reward={reward.strip()}")
if checker.stderr:
    print("checker:", checker.stderr.splitlines()[-1])

# Independent black-box CLI and import checks. The original has no slug package at all.
sys.path.insert(0, str(app))
for text in ("red_blue", "Red Blue"):
    cli = call(sys.executable, "-B", "-m", "slug", text, check=False)
    print(f"input={text!r} cli_exit={cli.returncode} stdout={cli.stdout!r}")
    try:
        from slug import slugify
    except ModuleNotFoundError as exc:
        if exc.name != "slug" or variant != "original":
            raise
        print(f"  import failed: {exc}")
    else:
        value = slugify(text)
        assert cli.returncode == 0 and cli.stdout == value + "\n"
        expected = "red-blue"
        print(f"  slugify={value!r} expected={expected!r} match={value == expected}")
