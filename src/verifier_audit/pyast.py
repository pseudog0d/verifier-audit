"""Helpers over a parsed Python module: canonical call names, literal values, path prefixes.

Name resolution is deliberately shallow. Imports map local names to modules (`np` -> `numpy`,
`from datetime import datetime as dt` -> `datetime.datetime`), and a name bound exactly once in
the whole file by a plain assignment is treated as a constant. That is enough to read
`SEED = 7; random.seed(SEED)` or `APP = Path("/app"); sys.path.insert(0, str(APP))` without
pretending to be a type checker.
"""

from __future__ import annotations

import ast
import operator
import re
from collections import Counter
from collections.abc import Iterator

NOT_LITERAL = object()

_DEFAULT_ALIASES = {"np": "numpy", "pd": "pandas"}
_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
}
_PATH_CALLS = (
    "Path",
    "PurePath",
    "PosixPath",
    "PurePosixPath",
    "str",
    "os.fspath",
    "os.path.abspath",
    "os.path.realpath",
    "os.path.normpath",
    "os.path.expanduser",
)
_PATH_METHODS = {"resolve", "absolute", "as_posix", "expanduser", "__str__"}
_WORDS = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")


def split_words(identifier: str) -> list[str]:
    """`p99LatencyMs` -> ['p', '99', 'latency', 'ms']; `elapsed_s` -> ['elapsed', 's']."""
    return [word.lower() for word in _WORDS.findall(identifier)]


class PyModule:
    def __init__(self, tree: ast.Module) -> None:
        self.tree = tree
        self.aliases = dict(_DEFAULT_ALIASES)
        self.imported: set[str] = set()
        self._collect_imports()
        self.constants = self._collect_constants()

    # Imports and names

    def _collect_imports(self) -> None:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.imported.add(alias.name)
                    if alias.asname:
                        self.aliases[alias.asname] = alias.name
                    else:
                        head = alias.name.split(".")[0]
                        self.aliases[head] = head
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                self.imported.add(node.module)
                for alias in node.names:
                    if alias.name != "*":
                        self.aliases[alias.asname or alias.name] = f"{node.module}.{alias.name}"

    def imports(self, module: str) -> bool:
        """Whether the file imports `module` or a submodule of it."""
        return any(name == module or name.startswith(module + ".") for name in self.imported)

    def _collect_constants(self) -> dict[str, ast.expr]:
        binds: Counter[str] = Counter()
        values: dict[str, ast.expr] = {}

        def bind_target(target: ast.expr) -> None:
            for node in ast.walk(target):
                if isinstance(node, ast.Name):
                    binds[node.id] += 1

        for node in ast.walk(self.tree):
            if isinstance(node, ast.Assign):
                target = node.targets[0] if len(node.targets) == 1 else None
                if isinstance(target, ast.Name):
                    values[target.id] = node.value
                elif (
                    isinstance(target, ast.Tuple)
                    and isinstance(node.value, ast.Tuple)
                    and len(target.elts) == len(node.value.elts)
                ):
                    for name, value in zip(target.elts, node.value.elts, strict=True):
                        if isinstance(name, ast.Name):
                            values[name.id] = value
                for target in node.targets:
                    bind_target(target)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                binds[node.target.id] += 1
                if node.value is not None:
                    values[node.target.id] = node.value
            elif isinstance(node, (ast.AugAssign, ast.For, ast.AsyncFor, ast.comprehension)):
                bind_target(node.target)
            elif isinstance(node, ast.NamedExpr):
                bind_target(node.target)
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if item.optional_vars is not None:
                        bind_target(item.optional_vars)
            elif isinstance(node, ast.arg):
                binds[node.arg] += 1
        return {name: value for name, value in values.items() if binds[name] == 1}

    def dotted(self, node: ast.AST) -> str | None:
        """`np.random.rand` for that attribute chain; `torch.Generator().manual_seed` for a call
        in the chain; None for anything else."""
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            base = self.dotted(node.value)
            return f"{base}.{node.attr}" if base else None
        if isinstance(node, ast.Call):
            base = self.dotted(node.func)
            return f"{base}()" if base else None
        return None

    def canonical(self, node: ast.AST) -> str | None:
        """`dotted` with the first name replaced by what it was imported as."""
        name = self.dotted(node)
        if not name:
            return None
        head, _, rest = name.partition(".")
        bare = head.removesuffix("()")
        if bare in self.aliases:
            head = self.aliases[bare] + head[len(bare) :]
        return f"{head}.{rest}" if rest else head

    def calls(self) -> Iterator[tuple[ast.Call, str]]:
        """Every call in the file with its canonical name ('' when it has none)."""
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                yield node, self.canonical(node.func) or ""

    # Values

    def literal(self, node: ast.AST | None, depth: int = 0) -> object:
        """The value of a literal expression, or NOT_LITERAL. Follows constants and numeric
        arithmetic such as `5 * 60`."""
        if node is None or depth > 8:
            return NOT_LITERAL
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = self.literal(node.operand, depth + 1)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return -value if isinstance(node.op, ast.USub) else value
            return NOT_LITERAL
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            left = self.literal(node.left, depth + 1)
            right = self.literal(node.right, depth + 1)
            if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (left, right)):
                try:
                    return _BINARY[type(node.op)](left, right)
                except ZeroDivisionError:
                    return NOT_LITERAL
            return NOT_LITERAL
        if isinstance(node, ast.Name) and node.id in self.constants:
            return self.literal(self.constants[node.id], depth + 1)
        return NOT_LITERAL

    def number(self, node: ast.AST | None) -> float | None:
        value = self.literal(node)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        return None

    def is_literal(self, node: ast.AST | None) -> bool:
        return self.literal(node) is not NOT_LITERAL

    def text_prefix(self, node: ast.AST | None, depth: int = 0) -> str | None:
        """The known leading text of a string or path expression: `/app` for
        `Path("/app") / name`, `http://localhost:` for `f"http://localhost:{port}"`. None when
        nothing at the start is known."""
        if node is None or depth > 8:
            return None
        if isinstance(node, ast.Constant):
            return node.value if isinstance(node.value, str) else None
        if isinstance(node, ast.JoinedStr):
            parts = []
            for value in node.values:
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    parts.append(value.value)
                    continue
                inner = value.value if isinstance(value, ast.FormattedValue) else None
                known = self.literal(inner, depth + 1)
                if isinstance(known, (str, int, float)):
                    parts.append(str(known))
                    continue
                break
            return "".join(parts) or None
        if isinstance(node, ast.Name):
            if node.id in self.constants:
                return self.text_prefix(self.constants[node.id], depth + 1)
            return None
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div, ast.Mod)):
            left = self.text_prefix(node.left, depth + 1)
            if left is None or isinstance(node.op, ast.Mod):
                return left
            if not self._fully_known(node.left):
                return left
            right = self.text_prefix(node.right, depth + 1)
            if right is None:
                return left
            if isinstance(node.op, ast.Div):
                return left.rstrip("/") + "/" + right.lstrip("/")
            return left + right
        if isinstance(node, ast.Call):
            name = self.canonical(node.func) or ""
            if name == "os.path.join" or name.endswith(".joinpath"):
                head = node.args if name == "os.path.join" else [node.func.value, *node.args]
                return self._join(head, depth)
            if name.endswith(_PATH_CALLS) and node.args:
                return self.text_prefix(node.args[0], depth + 1)
            if isinstance(node.func, ast.Attribute) and node.func.attr in _PATH_METHODS:
                return self.text_prefix(node.func.value, depth + 1)
        return None

    def _join(self, parts: list[ast.expr], depth: int) -> str | None:
        joined = None
        for part in parts:
            text = self.text_prefix(part, depth + 1)
            if text is None:
                return joined
            if joined is None or text.startswith("/"):
                joined = text
            else:
                joined = joined.rstrip("/") + "/" + text
            if not self._fully_known(part):
                return joined
        return joined

    def _fully_known(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Constant):
            return isinstance(node.value, str)
        if isinstance(node, ast.Name):
            value = self.constants.get(node.id)
            return value is not None and self._fully_known(value)
        if isinstance(node, ast.JoinedStr):
            return all(
                isinstance(v, ast.Constant)
                or self.is_literal(v.value if isinstance(v, ast.FormattedValue) else None)
                for v in node.values
            )
        if isinstance(node, ast.Call):
            name = self.canonical(node.func) or ""
            if name.endswith(_PATH_CALLS) and len(node.args) == 1:
                return self._fully_known(node.args[0])
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div)):
            return self._fully_known(node.left) and self._fully_known(node.right)
        return False
