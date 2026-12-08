"""VA102 unseeded-randomness: random draws in a grading file with no literal seed in it.

Seeds are matched to the generator they seed: `random.seed(7)` makes `random.choice` repeatable
but not `np.random.rand`, so each draw is checked against the seeds of its own family.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator

from verifier_audit.loader import SourceFile, Task
from verifier_audit.model import Finding, Rule, Severity
from verifier_audit.pyast import PyModule

_RANDOM_DRAWS = {
    "random", "randint", "randrange", "choice", "choices", "shuffle", "sample", "uniform",
    "gauss", "normalvariate", "lognormvariate", "expovariate", "vonmisesvariate",
    "gammavariate", "betavariate", "paretovariate", "weibullvariate", "triangular",
    "getrandbits", "randbytes", "binomialvariate",
}  # fmt: skip
_NUMPY_NOT_DRAWS = {
    "seed", "default_rng", "RandomState", "Generator", "SeedSequence", "BitGenerator",
    "PCG64", "PCG64DXSM", "MT19937", "Philox", "SFC64", "get_state", "set_state",
}  # fmt: skip
_TORCH_DRAWS = {
    "rand", "randn", "randint", "randperm", "rand_like", "randn_like", "randint_like",
    "normal", "bernoulli", "multinomial", "poisson",
}  # fmt: skip
_TORCH_SEEDS = {"torch.manual_seed", "torch.cuda.manual_seed", "torch.cuda.manual_seed_all"}

FAMILY_LABEL = {
    "random": "the `random` module",
    "numpy": "NumPy's global generator",
    "torch": "torch's global generator",
}

# Text patterns, used for shell scripts (inline Python, bash, node) and Python that fails to
# parse. Each draw pattern names the family whose seed covers it; None means no seed can.
_TEXT_DRAWS = [
    (re.compile(r"(?<![\w.])random\.(?:" + "|".join(sorted(_RANDOM_DRAWS)) + r")\s*\("), "random"),
    (re.compile(r"\b(?:np|numpy)\.random\.(?!(?:" + "|".join(sorted(_NUMPY_NOT_DRAWS))
                + r")\b)\w+\s*\("), "numpy"),
    (re.compile(r"\btorch\.(?:" + "|".join(sorted(_TORCH_DRAWS)) + r")\s*\("), "torch"),
    (re.compile(r"\bdefault_rng\(\s*\)|\bRandomState\(\s*\)|(?<![\w.])(?:random\.)?Random\(\s*\)"),
     None),
    (re.compile(r"\bSystemRandom\s*\("), None),
]  # fmt: skip
_TEXT_SEEDS = [
    (re.compile(r"(?<![\w.])random\.seed\(\s*-?\d"), "random"),
    (re.compile(r"\b(?:np|numpy)\.random\.seed\(\s*-?\d"), "numpy"),
    (re.compile(r"\btorch\.(?:cuda\.)?manual_seed(?:_all)?\(\s*-?\d"), "torch"),
]
_JS_DRAW = re.compile(r"\bMath\.random\s*\(\s*\)")
_SHELL_RANDOM = re.compile(r"\$\{?RANDOM\b|\$\(\(.*\bRANDOM\b")
_SHELL_RANDOM_SEED = re.compile(r"^\s*(?:export\s+)?RANDOM=\d+\s*(?:$|;)", re.M)
_SHUF = re.compile(r"(?:^|[\s;&|(`]|\$\()shuf\b")


# Helpers that seed `random`, NumPy and torch in one call.
_SEED_ALL = ("seed_everything", "set_seed", "enable_full_determinism")


def _fixed_seed(module: PyModule, node: ast.AST | None) -> bool:
    """A literal, a name bound once to one, or an UPPER_CASE constant imported from another
    module (`from config import GLOBAL_SEED`), whose value the file cannot see but which is a
    constant by convention."""
    if module.is_literal(node):
        return True
    return (
        isinstance(node, ast.Name)
        and node.id.isupper()
        and node.id in module.aliases
        and node.id not in module.constants
    )


def _python_seeds(module: PyModule) -> set[str]:
    seeded = set()
    for call, name in module.calls():
        seed = (
            call.args[0]
            if call.args
            else next((k.value for k in call.keywords if k.arg in ("seed", "a")), None)
        )
        if seed is None or not _fixed_seed(module, seed):
            continue
        if name == "random.seed":
            seeded.add("random")
        elif name == "numpy.random.seed":
            seeded.add("numpy")
        elif name in _TORCH_SEEDS:
            seeded.add("torch")
        elif name.rsplit(".", 1)[-1] in _SEED_ALL:
            seeded.update(FAMILY_LABEL)
    return seeded


def _seeded_generator(module: PyModule, node: ast.AST | None) -> bool:
    """Whether `node` is a torch generator built from a literal seed, e.g.
    `torch.Generator().manual_seed(0)` or a name bound once to one."""
    if isinstance(node, ast.Name) and node.id in module.constants:
        node = module.constants[node.id]
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "manual_seed"
        and bool(node.args)
        and _fixed_seed(module, node.args[0])
    )


def _python_draws(module: PyModule) -> Iterator[tuple[int, str, str | None]]:
    """(line, call text, family) for each draw; family None means no global seed helps."""
    for call, name in module.calls():
        head, _, last = name.rpartition(".")
        no_args = not call.args and not call.keywords
        if head == "random" and last in _RANDOM_DRAWS:
            yield call.lineno, f"{name}()", "random"
        elif head == "numpy.random" and last not in _NUMPY_NOT_DRAWS:
            yield call.lineno, f"{name}()", "numpy"
        elif head == "torch" and last in _TORCH_DRAWS:
            generator = next((k.value for k in call.keywords if k.arg == "generator"), None)
            if not _seeded_generator(module, generator):
                yield call.lineno, f"{name}()", "torch"
        elif last == "SystemRandom" and head in ("random", "secrets", ""):
            yield call.lineno, f"{name}()", None
        elif no_args and (
            name in ("random.Random", "numpy.random.RandomState", "numpy.random.default_rng")
            or name in ("Random", "RandomState", "default_rng")
        ):
            yield call.lineno, f"{name}()", None


def _text_hits(source: SourceFile) -> tuple[dict[int, tuple[str, str | None]], set[str]]:
    draws: dict[int, tuple[str, str | None]] = {}
    seeded: set[str] = set()
    for line, code in source.code_lines():
        for pattern, family in _TEXT_SEEDS:
            if pattern.search(code):
                seeded.add(family)
        for pattern, family in _TEXT_DRAWS:
            match = pattern.search(code)
            if match:
                draws.setdefault(line, (match.group(0).rstrip("( "), family))
                break
    return draws, seeded


def check(task: Task) -> Iterator[Finding]:
    for source in task.grading_files:
        module = source.module
        draws: dict[int, tuple[str, str | None]] = {}
        seeded: set[str] = set()
        if module is not None:
            seeded = _python_seeds(module)
            for line, text, family in _python_draws(module):
                draws.setdefault(line, (text, family))
        elif source.language in ("python", "shell"):
            draws, seeded = _text_hits(source)
        if source.language in ("javascript", "shell"):
            for line, code in source.code_lines():
                match = _JS_DRAW.search(code)
                if match:
                    draws.setdefault(line, ("Math.random()", None))
        if source.language == "shell":
            shell_seeded = bool(_SHELL_RANDOM_SEED.search("\n".join(source.code)))
            for line, code in source.code_lines():
                if _SHELL_RANDOM.search(code) and not shell_seeded:
                    draws.setdefault(line, ("$RANDOM", None))
                if _SHUF.search(code) and "--random-source" not in code:
                    draws.setdefault(line, ("shuf", None))
        for line in sorted(draws):
            text, family = draws[line]
            if family is not None and family in seeded:
                continue
            if family is None:
                reason = "and nothing seeds it"
                if "SystemRandom" in text:
                    reason = "and SystemRandom cannot be seeded"
            else:
                reason = f"and this file never seeds {FAMILY_LABEL[family]} with a literal"
            yield RULE.finding(
                task,
                source,
                line,
                f"`{text}` draws random values {reason}; the test sees different inputs on "
                "every run.",
            )


RULE = Rule(
    id="VA102",
    name="unseeded-randomness",
    severity=Severity.WARNING,
    description="Random draws in a grading file with no literal seed in that file.",
    hint="Seed the generator with a literal (random.seed(0), np.random.default_rng(0), "
    "torch.manual_seed(0)), or replace the draws with fixed cases.",
    check=check,
)
