"""Task discovery and file reading.

A task directory holds `task.toml`; a dataset directory holds task directories one level down.
Grading code is every file under the task's `tests/` with a Python, shell or JavaScript/TypeScript
suffix. Each file is read once and its comments are stripped line by line, so rules can match
code without matching commented-out code.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
import tomllib
import warnings
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from verifier_audit.pyast import PyModule

LANGUAGES = {
    ".py": "python",
    ".sh": "shell",
    ".bash": "shell",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "javascript",
    ".mts": "javascript",
    ".cts": "javascript",
}
SKIPPED_DIRS = {"node_modules", "__pycache__", ".git", ".venv", "venv", ".pytest_cache"}
MAX_BYTES = 2_000_000
_COPY = re.compile(r"^\s*(?:COPY|ADD)\s+(.*)$", re.IGNORECASE)


class LoadError(Exception):
    """A path is not a task or dataset directory, or its task.toml cannot be read."""


@dataclass(eq=False)
class SourceFile:
    """One grading file. `rel` is its path inside the task directory, with `/` separators."""

    path: Path
    rel: str
    language: str
    text: str

    @cached_property
    def lines(self) -> list[str]:
        return self.text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    @cached_property
    def code(self) -> list[str]:
        """The lines with comments removed; same length and numbering as `lines`."""
        return strip_comments(self.lines, self.language)

    def code_lines(self) -> Iterator[tuple[int, str]]:
        """(line number, comment-free code) for every line that has code."""
        for number, code in enumerate(self.code, 1):
            if code.strip():
                yield number, code

    def line_text(self, number: int) -> str:
        if 1 <= number <= len(self.lines):
            return self.lines[number - 1].strip()
        return ""

    @cached_property
    def tree(self) -> ast.Module | None:
        if self.language != "python":
            return None
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                return ast.parse(self.text)
        except (SyntaxError, ValueError):
            return None

    @cached_property
    def module(self) -> PyModule | None:
        """AST helpers for a Python file that parses; None otherwise."""
        tree = self.tree
        return PyModule(tree) if tree is not None else None


@dataclass(eq=False)
class Task:
    root: Path
    config: dict
    instruction: str

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def tests_dir(self) -> Path:
        return self.root / "tests"

    @cached_property
    def test_paths(self) -> list[Path]:
        """Every regular file under tests/, skipping caches and dependency folders."""
        if not self.tests_dir.is_dir():
            return []
        found = []
        for path in sorted(self.tests_dir.rglob("*")):
            parts = path.relative_to(self.tests_dir).parts
            if any(part in SKIPPED_DIRS for part in parts[:-1]):
                continue
            if path.is_file() and not path.is_symlink():
                found.append(path)
        return found

    @cached_property
    def grading_files(self) -> list[SourceFile]:
        files = []
        for path in self.test_paths:
            language = LANGUAGES.get(path.suffix.lower())
            if language is None or path.stat().st_size > MAX_BYTES:
                continue
            files.append(
                SourceFile(
                    path=path,
                    rel=path.relative_to(self.root).as_posix(),
                    language=language,
                    text=path.read_text(encoding="utf-8", errors="replace"),
                )
            )
        return files

    @cached_property
    def ignored_rules(self) -> frozenset[str]:
        """Rule ids listed under `[metadata.verifier_audit] ignore` in task.toml."""
        metadata = self.config.get("metadata", {})
        table = metadata.get("verifier_audit", {}) if isinstance(metadata, dict) else {}
        ignore = table.get("ignore", []) if isinstance(table, dict) else []
        if isinstance(ignore, str):
            ignore = [ignore]
        return frozenset(str(item).strip().upper() for item in ignore if str(item).strip())

    @property
    def separate_verifier(self) -> bool:
        """Whether `[verifier] environment_mode = "separate"`: grading runs in a fresh container
        that receives only the declared artifacts from the agent's container."""
        verifier = self.config.get("verifier", {})
        return isinstance(verifier, dict) and verifier.get("environment_mode") == "separate"

    @cached_property
    def artifact_paths(self) -> list[str]:
        """Top-level `artifacts`: plain paths or tables with a `source` path."""
        items = self.config.get("artifacts", [])
        paths = []
        for item in items if isinstance(items, list) else []:
            path = item.get("source") if isinstance(item, dict) else item
            if isinstance(path, str) and path.startswith("/"):
                paths.append(path.rstrip("/") or "/")
        return paths

    @cached_property
    def verifier_image_files(self) -> frozenset[str]:
        """Destinations of COPY/ADD lines in tests/Dockerfile: paths the verifier image owns."""
        dockerfile = self.tests_dir / "Dockerfile"
        if not dockerfile.is_file():
            return frozenset()
        text = dockerfile.read_text(encoding="utf-8", errors="replace").replace("\\\n", " ")
        found = set()
        for line in text.splitlines():
            match = _COPY.match(line)
            if not match:
                continue
            words = [w for w in match.group(1).split() if not w.startswith("--")]
            if len(words) >= 2 and words[-1].startswith("/"):
                found.add(words[-1].rstrip("/") or "/")
        return frozenset(found)


def load_task(root: Path) -> Task:
    toml_path = root / "task.toml"
    try:
        config = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise LoadError(f"{toml_path}: cannot read task.toml: {error}") from error
    instruction_path = root / "instruction.md"
    instruction = (
        instruction_path.read_text(encoding="utf-8", errors="replace")
        if instruction_path.is_file()
        else ""
    )
    return Task(root=root, config=config, instruction=instruction)


def discover(path: Path) -> list[Path]:
    """Task directories named by `path`: itself if it has task.toml, else its children that do."""
    if not path.is_dir():
        raise LoadError(f"{path}: not a directory")
    if (path / "task.toml").is_file():
        return [path]
    tasks = sorted(child for child in path.iterdir() if (child / "task.toml").is_file())
    if not tasks:
        raise LoadError(f"{path}: no task.toml here or in its subdirectories")
    return tasks


# Comment stripping. Each function returns one string per input line, with comments removed
# and everything else (including the contents of strings) kept.


def strip_comments(lines: list[str], language: str) -> list[str]:
    if language == "python":
        return _strip_python(lines)
    if language == "shell":
        return _strip_shell(lines)
    if language == "javascript":
        return _strip_javascript(lines)
    return list(lines)


def _strip_hash_line(line: str) -> str:
    """Remove a `#` comment from one line, ignoring `#` inside '...' or "..."."""
    quote = None
    index = 0
    while index < len(line):
        char = line[index]
        if quote:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char == "#":
            return line[:index]
        index += 1
    return line


def _strip_python(lines: list[str]) -> list[str]:
    out = list(lines)
    source = "\n".join(lines) + "\n"
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                row, column = token.start
                out[row - 1] = out[row - 1][:column]
    except (tokenize.TokenError, SyntaxError):
        return [_strip_hash_line(line) for line in lines]
    return out


_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][\w.-]*)\1")
_SHELL_COMMENT_AFTER = " \t;&|()"


def _strip_shell(lines: list[str]) -> list[str]:
    out = []
    quote: str | None = None
    pending: list[str] = []
    terminator: str | None = None
    for line in lines:
        if terminator is not None:
            # Heredoc bodies are often another language; strip `#` comments line by line
            # without carrying quote state, so an apostrophe in text cannot swallow the file.
            out.append(_strip_hash_line(line))
            if line.strip() == terminator:
                terminator = pending.pop(0) if pending else None
            continue
        code, quote = _scan_shell_line(line, quote)
        out.append(code)
        if quote is None:
            pending.extend(match.group(2) for match in _HEREDOC.finditer(code))
            if pending:
                terminator = pending.pop(0)
    return out


def _scan_shell_line(line: str, quote: str | None) -> tuple[str, str | None]:
    index = 0
    while index < len(line):
        char = line[index]
        if quote == "'":
            if char == "'":
                quote = None
        elif quote == '"':
            if char == "\\":
                index += 2
                continue
            if char == '"':
                quote = None
        else:
            if char == "\\":
                index += 2
                continue
            if char in "'\"":
                quote = char
            elif char == "#" and (index == 0 or line[index - 1] in _SHELL_COMMENT_AFTER):
                return line[:index], quote
        index += 1
    return line, quote


def _strip_javascript(lines: list[str]) -> list[str]:
    out = []
    state: str | None = None  # a quote character, or "/*" inside a block comment
    for line in lines:
        kept = []
        index = 0
        while index < len(line):
            char = line[index]
            if state == "/*":
                if line.startswith("*/", index):
                    state = None
                    index += 2
                else:
                    index += 1
                continue
            if state:
                if char == "\\":
                    kept.append(line[index : index + 2])
                    index += 2
                    continue
                if char == state:
                    state = None
            elif line.startswith("//", index):
                break
            elif line.startswith("/*", index):
                state = "/*"
                index += 2
                continue
            elif char in "'\"`":
                state = char
            kept.append(char)
            index += 1
        if state in ("'", '"'):
            state = None  # these strings cannot span lines; recover at the line end
        out.append("".join(kept))
    return out
