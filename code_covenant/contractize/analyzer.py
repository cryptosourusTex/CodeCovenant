"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contractize.analyzer             ║
# ║ purpose:      Parse a Python source file with the ast module ║
# ║               and return a FileAnalysis listing every        ║
# ║               function, async function, class, and method    ║
# ║               with signatures, decorators, docstrings, and   ║
# ║               basic side-effect flags.                       ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - file_path: str | Path                                    ║
# ║   - source: str (full file contents)                         ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - FileAnalysis record                                      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise on syntax errors (return partial result)  ║
# ║   - Must preserve section order                              ║
# ║   - Must detect existing CPC headers and mark them           ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every section has a valid 1-based line range             ║
# ║   - insert_line is always at or above start_line             ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not widen the return type away from FileAnalysis      ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [accuracy] correct section discovery                     ║
# ║   - [robustness] tolerate weird but valid Python             ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contractize                                    ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import ast
from pathlib import Path

from code_covenant.contractize.sections import CodeSection, FileAnalysis

_IO_NAMES: frozenset[str] = frozenset({"print", "input", "open"})
_IO_METHODS: frozenset[str] = frozenset(
    {
        "write",
        "read",
        "readline",
        "readlines",
        "writelines",
        "info",
        "debug",
        "warning",
        "error",
        "critical",
        "log",
    }
)
_NETWORK_ROOTS: frozenset[str] = frozenset(
    {"requests", "urllib", "httpx", "aiohttp", "socket", "http"}
)
_FILESYSTEM_ROOTS: frozenset[str] = frozenset(
    {"os", "pathlib", "shutil", "glob", "tempfile", "Path"}
)
_FILESYSTEM_METHODS: frozenset[str] = frozenset(
    {
        "open",
        "write_text",
        "read_text",
        "write_bytes",
        "read_bytes",
        "unlink",
        "rename",
        "touch",
        "mkdir",
        "rmdir",
        "remove",
    }
)
_LOGGING_ROOTS: frozenset[str] = frozenset({"logging"})


def analyze_source(file_path: str | Path, source: str) -> FileAnalysis:
    """Parse source with the ast module and return a FileAnalysis."""
    file_path_str = str(file_path)
    total_lines = len(source.splitlines())
    analysis = FileAnalysis(
        file_path=file_path_str,
        total_lines=total_lines,
        file_has_existing_cpc=_has_cpc_marker(source),
    )
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        analysis.parse_error = f"SyntaxError: {exc}"
        return analysis
    analysis.file_docstring = ast.get_docstring(tree) or ""
    analysis.sections = _extract_sections(tree, source, file_path_str)
    _flag_warnings(analysis)
    return analysis


def analyze_file(file_path: str | Path) -> FileAnalysis:
    """Convenience wrapper that reads the file and calls analyze_source."""
    path = Path(file_path)
    text = path.read_text(encoding="utf-8")
    return analyze_source(path, text)


def _has_cpc_marker(source: str) -> bool:
    return "\u2554" in source and "\u255d" in source


def _flag_warnings(analysis: FileAnalysis) -> None:
    if analysis.total_lines > 300:
        analysis.warnings.append(
            f"FILE_TOO_LONG: {analysis.total_lines} lines (limit 300)"
        )
    for section in analysis.sections:
        if section.kind in ("function", "method", "async_function", "async_method"):
            if section.line_count > 50:
                analysis.warnings.append(
                    f"FUNCTION_TOO_LONG: {section.name} is {section.line_count} lines"
                )


def _extract_sections(
    tree: ast.Module, source: str, file_path: str
) -> list[CodeSection]:
    """Walk the top level of the module and emit CodeSections."""
    sections: list[CodeSection] = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            sections.append(_section_for_function(node, source, file_path))
        elif isinstance(node, ast.ClassDef):
            sections.extend(_sections_for_class(node, source, file_path))
    return sections


def _sections_for_class(
    node: ast.ClassDef, source: str, file_path: str
) -> list[CodeSection]:
    class_section = _section_for_class(node, source, file_path)
    results: list[CodeSection] = [class_section]
    for child in node.body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            results.append(
                _section_for_function(child, source, file_path, parent_class=node.name)
            )
    return results


def _section_for_class(
    node: ast.ClassDef, source: str, file_path: str
) -> CodeSection:
    end_line = node.end_lineno or node.lineno
    insert_line = _pre_decorator_line(node)
    indent = _column_offset(node)
    return CodeSection(
        name=node.name,
        kind="class",
        start_line=node.lineno,
        end_line=end_line,
        insert_line=insert_line,
        indent=indent,
        decorators=_decorator_names(node, source),
        docstring=ast.get_docstring(node) or "",
        has_existing_cpc=_body_has_cpc_marker(node, source),
    )


def _section_for_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    source: str,
    file_path: str,
    parent_class: str = "",
) -> CodeSection:
    end_line = node.end_lineno or node.lineno
    insert_line = _pre_decorator_line(node)
    indent = _column_offset(node)
    params = _params_for(node, source)
    returns = (
        ast.get_source_segment(source, node.returns) or "None"
        if node.returns
        else "None"
    )
    decorators = _decorator_names(node, source)
    asserts = _assert_texts(node, source)
    has_io, has_network, has_filesystem = _side_effect_flags(node)
    kind = _function_kind(node, parent_class)
    return CodeSection(
        name=node.name,
        kind=kind,
        start_line=node.lineno,
        end_line=end_line,
        insert_line=insert_line,
        indent=indent,
        params=params,
        returns=returns,
        decorators=decorators,
        docstring=ast.get_docstring(node) or "",
        parent_class=parent_class,
        asserts=asserts,
        has_io=has_io,
        has_network=has_network,
        has_filesystem=has_filesystem,
        has_existing_cpc=_body_has_cpc_marker(node, source),
    )


def _function_kind(
    node: ast.FunctionDef | ast.AsyncFunctionDef, parent_class: str
) -> str:
    is_async = isinstance(node, ast.AsyncFunctionDef)
    if parent_class:
        return "async_method" if is_async else "method"
    return "async_function" if is_async else "function"


def _params_for(
    node: ast.FunctionDef | ast.AsyncFunctionDef, source: str
) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for arg in list(node.args.posonlyargs) + list(node.args.args):
        annotation = (
            ast.get_source_segment(source, arg.annotation) if arg.annotation else ""
        )
        result.append({"name": arg.arg, "type": annotation or "Any"})
    if node.args.vararg:
        result.append({"name": f"*{node.args.vararg.arg}", "type": "Any"})
    for arg in node.args.kwonlyargs:
        annotation = (
            ast.get_source_segment(source, arg.annotation) if arg.annotation else ""
        )
        result.append({"name": arg.arg, "type": annotation or "Any"})
    if node.args.kwarg:
        result.append({"name": f"**{node.args.kwarg.arg}", "type": "Any"})
    return result


def _decorator_names(node: ast.AST, source: str) -> list[str]:
    decorators_attr = getattr(node, "decorator_list", []) or []
    return [ast.get_source_segment(source, dec) or "" for dec in decorators_attr]


def _pre_decorator_line(node: ast.AST) -> int:
    decorators = getattr(node, "decorator_list", []) or []
    if decorators:
        return min(dec.lineno for dec in decorators)
    return getattr(node, "lineno", 1)


def _column_offset(node: ast.AST) -> int:
    return getattr(node, "col_offset", 0)


def _assert_texts(
    node: ast.FunctionDef | ast.AsyncFunctionDef, source: str
) -> list[str]:
    texts: list[str] = []
    for inner in ast.walk(node):
        if isinstance(inner, ast.Assert):
            snippet = ast.get_source_segment(source, inner) or ""
            texts.append(snippet.strip())
    return texts


def _side_effect_flags(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> tuple[bool, bool, bool]:
    has_io = False
    has_network = False
    has_filesystem = False
    for inner in ast.walk(node):
        if not isinstance(inner, ast.Call):
            continue
        terminal, root = _call_signals(inner.func)
        if not terminal and not root:
            continue
        if terminal in _IO_NAMES or terminal in _IO_METHODS:
            has_io = True
        if root in _LOGGING_ROOTS:
            has_io = True
        if root in _NETWORK_ROOTS:
            has_network = True
            has_io = True
        if root in _FILESYSTEM_ROOTS or terminal in _FILESYSTEM_METHODS:
            has_filesystem = True
            has_io = True
    return has_io, has_network, has_filesystem


def _call_signals(func: ast.AST) -> tuple[str, str]:
    """Return (terminal_method_name, root_name) from a call's function node."""
    terminal = ""
    cur: ast.AST | None = func
    if isinstance(cur, ast.Attribute):
        terminal = cur.attr
        while isinstance(cur, ast.Attribute):
            cur = cur.value
    elif isinstance(cur, ast.Name):
        terminal = cur.id
    root = _root_name(cur)
    return terminal, root


def _root_name(node: ast.AST | None) -> str:
    """Return the leftmost Name in a dotted or call chain."""
    if node is None:
        return ""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):
        return _root_name(node.func)
    if isinstance(node, ast.Attribute):
        return _root_name(node.value)
    return ""


def _body_has_cpc_marker(node: ast.AST, source: str) -> bool:
    snippet = ast.get_source_segment(source, node) or ""
    return "\u2554" in snippet and "\u255d" in snippet
