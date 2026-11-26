#!/usr/bin/env python3
"""Print a compact AST skeleton, or a directory tree, of Python files in a repository."""

from __future__ import annotations

import argparse
import ast
import subprocess
from pathlib import Path

IGNORED_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "node_modules",
        "build",
        "dist",
        ".tox",
        ".eggs",
    }
)
FUNC_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)


# --- file discovery ---------------------------------------------------------


def get_python_files(root: Path) -> list[Path]:
    """Return sorted Python files under root, respecting .gitignore when possible."""
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0 and result.stdout.strip():
        paths = (root / line for line in result.stdout.splitlines() if line.strip())
        return sorted(p for p in paths if p.is_file())

    return sorted(p for p in root.rglob("*.py") if not _is_ignored(p, root))


def _is_ignored(path: Path, root: Path) -> bool:
    parts = path.relative_to(root).parts  # only check parts below root
    return any(part in IGNORED_DIRS or part.endswith(".egg-info") for part in parts)


def collect_files(target: Path) -> tuple[list[Path], Path]:
    """Return the Python files to scan and the base directory to show paths relative to."""
    root = target.resolve()
    if root.is_file():
        return [root], root.parent
    return get_python_files(root), root


# --- shared helpers ---------------------------------------------------------


def _is_visible(name: str, include_private: bool) -> bool:
    is_dunder = name.startswith("__") and name.endswith("__")
    return include_private or is_dunder or not name.startswith("_")


def _annotated(name: str, annotation: ast.expr | None) -> str:
    return f"{name}: {ast.unparse(annotation)}" if annotation else name


def _parse(path: Path) -> ast.Module | None:
    """Parse a file, returning None if it can't be read or isn't valid Python."""
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None


def _truncate(lines: list[str], max_lines: int, scope_hint: str) -> list[str]:
    """Cut output to max_lines and tell the reader how to see the rest."""
    if len(lines) <= max_lines:
        return lines
    hidden = len(lines) - max_lines
    return [
        *lines[:max_lines],
        f"... (+{hidden} more lines. {scope_hint})",
    ]


# --- skeleton mode ----------------------------------------------------------


def format_arguments(args: ast.arguments) -> str:
    """Format an argument list, marking defaults as '=...'."""
    parts: list[str] = []

    positional = [*args.posonlyargs, *args.args]
    first_default = len(positional) - len(args.defaults)
    for i, arg in enumerate(positional):
        text = _annotated(arg.arg, arg.annotation)
        if i >= first_default:
            text += "=..."
        parts.append(text)
        if args.posonlyargs and i == len(args.posonlyargs) - 1:
            parts.append("/")

    if args.vararg:
        parts.append("*" + _annotated(args.vararg.arg, args.vararg.annotation))
    elif args.kwonlyargs:
        parts.append("*")

    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        text = _annotated(arg.arg, arg.annotation)
        parts.append(text + ("=..." if default is not None else ""))

    if args.kwarg:
        parts.append("**" + _annotated(args.kwarg.arg, args.kwarg.annotation))

    return ", ".join(parts)


def format_signature(
    node: ast.FunctionDef | ast.AsyncFunctionDef, indent: str = ""
) -> str:
    """Format decorators and the signature of a function or method."""
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    params = format_arguments(node.args)
    ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""

    lines = [f"{indent}@{ast.unparse(d)}" for d in node.decorator_list]
    lines.append(f"{indent}{prefix} {node.name}({params}){ret}")
    return "\n".join(lines)


def summarize_class(node: ast.ClassDef, include_private: bool) -> list[str]:
    """Return the class header, annotated attributes, and method signatures."""
    bases = f"({', '.join(ast.unparse(b) for b in node.bases)})" if node.bases else ""
    header = [f"@{ast.unparse(d)}" for d in node.decorator_list]
    header.append(f"class {node.name}{bases}:")

    body: list[str] = []
    for item in node.body:
        if (
            isinstance(item, ast.AnnAssign)
            and isinstance(item.target, ast.Name)
            and _is_visible(item.target.id, include_private)
        ):
            body.append(f"  {item.target.id}: {ast.unparse(item.annotation)}")
        elif isinstance(item, FUNC_TYPES) and _is_visible(item.name, include_private):
            body.append(format_signature(item, indent="  "))

    return header + (body or ["  ..."])


def summarize_file(path: Path, base: Path, include_private: bool) -> str | None:
    """Return the skeleton for one file, or None if it has nothing to show."""
    tree = _parse(path)
    if tree is None:
        return None

    doc = ast.get_docstring(tree, clean=True)
    comment = f"  # {doc.splitlines()[0]}" if doc else ""
    lines = [f"{path.relative_to(base)}{comment}"]

    for node in tree.body:
        if not _is_visible(getattr(node, "name", "_"), include_private):
            continue
        if isinstance(node, ast.ClassDef):
            lines.extend(summarize_class(node, include_private))
        elif isinstance(node, FUNC_TYPES):
            lines.append(format_signature(node))

    return "\n".join(lines) if len(lines) > 1 else None


def build_skeleton(target: Path, include_private: bool, max_lines: int) -> str:
    """Build the signature skeleton for a file or directory."""
    files, base = collect_files(target)

    sections = [s for f in files if (s := summarize_file(f, base, include_private))]
    if not sections:
        return "No Python definitions found."

    lines = "\n\n".join(sections).splitlines()
    lines = _truncate(
        lines,
        max_lines,
        "Narrow the scope by rerunning on a subdirectory, "
        "e.g. src/<package>/adapters, or raise --max-lines.",
    )
    return "\n".join(lines)


# --- tree mode --------------------------------------------------------------


def module_summary(path: Path) -> str:
    """Return the first line of a module docstring, or a marker for unparseable files."""
    tree = _parse(path)
    if tree is None:
        return "(unparseable)"
    doc = ast.get_docstring(tree, clean=True)
    return doc.splitlines()[0] if doc else ""


def build_tree(target: Path, max_lines: int) -> str:
    """Build an indented directory tree of Python files with one-line module summaries."""
    files, base = collect_files(target)
    if not files:
        return "No Python files found."

    lines: list[str] = []
    printed_dirs: set[Path] = set()
    for f in files:
        rel = f.relative_to(base)
        dir_parts = rel.parent.parts

        for depth, part in enumerate(dir_parts):
            dir_path = Path(*dir_parts[: depth + 1])
            if dir_path not in printed_dirs:
                printed_dirs.add(dir_path)
                lines.append(f"{'  ' * depth}{part}/")

        summary = module_summary(f)
        comment = f"  # {summary}" if summary else ""
        lines.append(f"{'  ' * len(dir_parts)}{rel.name}{comment}")

    lines = _truncate(
        lines,
        max_lines,
        "Rerun on a subdirectory, e.g. src/<package>/adapters, or raise --max-lines.",
    )
    return "\n".join(lines)


# --- CLI --------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Print a compact AST skeleton of Python files, or a directory tree."
    )
    parser.add_argument(
        "target", nargs="?", default=".", help="Directory or file to scan (default: .)"
    )
    parser.add_argument(
        "--tree",
        action="store_true",
        help="Show the directory layout with one-line module summaries instead of signatures",
    )
    parser.add_argument(
        "--include-private",
        action="store_true",
        help="Include _private functions, methods, and attributes",
    )
    parser.add_argument(
        "--max-lines",
        type=int,
        default=250,
        help="Maximum output lines before truncating (default: 250)",
    )
    args = parser.parse_args()

    target = Path(args.target)
    if not target.exists():
        print(f"Path not found: {target.resolve()}")
        return

    if args.tree:
        print(build_tree(target, args.max_lines))
    else:
        print(build_skeleton(target, args.include_private, args.max_lines))


if __name__ == "__main__":
    main()
