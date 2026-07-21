"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.utility                     ║
# ║ purpose:      Statically prove structural safety and        ║
# ║               deterministic code utility before execution.  ║
# ║ inputs:                                                      ║
# ║   - before/after Python source, UtilityPolicy                ║
# ║ outputs:                                                     ║
# ║   - UtilityEvaluation                                        ║
# ║ constraints:                                                 ║
# ║   - Never executes candidate code                            ║
# ║   - New capabilities and public-API changes fail closed      ║
# ║ invariants:                                                   ║
# ║   - Metrics are calculated by trusted code, not candidates   ║
# ║ side_effects:                                                 ║
# ║   - None                                                     ║
# ║ forbidden_changes:                                           ║
# ║   - Do not accept candidate-supplied metric values           ║
# ║ optimization_targets:                                        ║
# ║   - [security] pre-execution capability gate                 ║
# ║   - [accuracy] complete strict-Pareto utility score          ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import ast
import dis
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from types import CodeType
from typing import Any

from code_covenant.contracts.parser import find_cpc_blocks
from code_covenant.gate.improvement import ImprovementVerdict, evaluate_improvement
from code_covenant.piranha.policy import UtilityPolicy


@dataclass(frozen=True)
class UtilityEvaluation:
    """Trusted static evidence used before any candidate execution."""

    safe: bool
    safety_reasons: tuple[str, ...]
    before_metrics: dict[str, float]
    after_metrics: dict[str, float]
    improvement: ImprovementVerdict
    before_capabilities: frozenset[str]
    after_capabilities: frozenset[str]
    changed_lines: int

    @property
    def promotable(self) -> bool:
        return self.safe and self.improvement.improved


def evaluate_static_utility(
    before_source: str,
    after_source: str,
    policy: UtilityPolicy,
) -> UtilityEvaluation:
    """Evaluate a bounded candidate without importing or executing it."""
    reasons: list[str] = []
    before_tree = ast.parse(before_source)
    after_tree = ast.parse(after_source)
    before_bytes = len(before_source.encode("utf-8"))
    after_bytes = len(after_source.encode("utf-8"))
    changed_lines = _changed_lines(before_source, after_source)

    if after_bytes > policy.max_candidate_bytes:
        reasons.append(
            f"candidate exceeds byte limit: {after_bytes} > {policy.max_candidate_bytes}"
        )
    if before_bytes and after_bytes / before_bytes > policy.max_size_ratio:
        reasons.append(f"candidate size ratio exceeds {policy.max_size_ratio:.2f}")
    if changed_lines > policy.max_changed_lines:
        reasons.append(
            f"changed-line budget exceeded: {changed_lines} > {policy.max_changed_lines}"
        )

    if policy.preserve_cpc_bytes and _module_docstring_literal(before_source, before_tree) != (
        _module_docstring_literal(after_source, after_tree)
    ):
        reasons.append("CPC/module docstring bytes changed")
    if policy.preserve_cpc_bytes and _cpc_payloads(before_source) != _cpc_payloads(after_source):
        reasons.append("one or more CPC block bytes changed")

    if policy.preserve_public_api:
        before_api = _public_api(before_tree)
        after_api = _public_api(after_tree)
        if before_api != after_api:
            reasons.append("public API or signature changed")

    before_capabilities = _capabilities(before_tree)
    after_capabilities = _capabilities(after_tree)
    added = after_capabilities - before_capabilities
    if policy.forbid_capability_expansion and added:
        reasons.append(f"new code capabilities: {', '.join(sorted(added))}")
    if policy.forbid_capability_expansion:
        authority_changes = _authority_surface_changes(before_tree, after_tree)
        if authority_changes:
            reasons.append("authority-sensitive code changed: " + ", ".join(authority_changes))

    before_metrics = _metrics(before_source, before_tree)
    after_metrics = _metrics(after_source, after_tree)
    required_before = {key: before_metrics[key] for key in policy.required_metrics}
    required_after = {key: after_metrics[key] for key in policy.required_metrics}
    improvement = evaluate_improvement(
        candidate_metrics=required_after,
        baseline_metrics=required_before,
        minimize=policy.minimize_metrics,
        required_metrics=policy.required_metrics,
    )
    return UtilityEvaluation(
        safe=not reasons,
        safety_reasons=tuple(reasons),
        before_metrics=before_metrics,
        after_metrics=after_metrics,
        improvement=improvement,
        before_capabilities=before_capabilities,
        after_capabilities=after_capabilities,
        changed_lines=changed_lines,
    )


def _metrics(source: str, tree: ast.AST) -> dict[str, float]:
    code = compile(source, "<piranha-utility>", "exec")
    return {
        "source_bytes": float(len(source.encode("utf-8"))),
        "ast_nodes": float(sum(1 for _ in ast.walk(tree))),
        "branch_nodes": float(sum(1 for node in ast.walk(tree) if _is_branch(node))),
        "bytecode_instructions": float(_instruction_count(code)),
    }


def _instruction_count(code: CodeType) -> int:
    count = sum(1 for _ in dis.get_instructions(code))
    for value in code.co_consts:
        if isinstance(value, CodeType):
            count += _instruction_count(value)
    return count


def _is_branch(node: ast.AST) -> bool:
    return isinstance(
        node,
        (
            ast.If,
            ast.IfExp,
            ast.For,
            ast.AsyncFor,
            ast.While,
            ast.Try,
            ast.TryStar,
            ast.BoolOp,
            ast.Match,
            ast.comprehension,
        ),
    )


def _module_docstring_literal(source: str, tree: ast.AST) -> str | None:
    if not isinstance(tree, ast.Module) or not tree.body:
        return None
    first = tree.body[0]
    if not (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        return None
    return ast.get_source_segment(source, first)


def _cpc_payloads(source: str) -> tuple[str, ...]:
    lines = source.splitlines(keepends=True)
    return tuple("".join(lines[start - 1 : end]) for start, end in find_cpc_blocks(source))


def _public_api(tree: ast.AST) -> dict[str, str]:
    if not isinstance(tree, ast.Module):
        return {}
    result: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith(
            "_"
        ):
            result[node.name] = _function_signature(node)
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            bases = ",".join(ast.dump(item, include_attributes=False) for item in node.bases)
            keywords = ",".join(ast.dump(item, include_attributes=False) for item in node.keywords)
            result[node.name] = f"class:{bases}:{keywords}"
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and not (
                    child.name.startswith("_") and child.name not in {"__init__", "__call__"}
                ):
                    result[f"{node.name}.{child.name}"] = _function_signature(child)
    return result


def _function_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    kind = "async" if isinstance(node, ast.AsyncFunctionDef) else "sync"
    returns = ast.dump(node.returns, include_attributes=False) if node.returns else ""
    decorators = ",".join(ast.dump(item, include_attributes=False) for item in node.decorator_list)
    return f"{kind}:{ast.dump(node.args, include_attributes=False)}:{returns}:{decorators}"


_CAPABILITY_MODULES: dict[str, str] = {
    "atexit": "interpreter-control",
    "builtins": "dynamic-code",
    "socket": "network",
    "requests": "network",
    "urllib": "network",
    "httpx": "network",
    "aiohttp": "network",
    "subprocess": "process",
    "multiprocessing": "process",
    "ctypes": "native-code",
    "importlib": "dynamic-code",
    "inspect": "reflection",
    "io": "filesystem",
    "os": "system",
    "pathlib": "filesystem",
    "posix": "system",
    "resource": "process",
    "shutil": "filesystem-write",
    "signal": "process",
    "sys": "interpreter-control",
    "tempfile": "filesystem-write",
    "pickle": "unsafe-deserialization",
    "marshal": "unsafe-deserialization",
}
_CAPABILITY_CALLS: dict[str, str] = {
    "open": "filesystem",
    "eval": "dynamic-code",
    "exec": "dynamic-code",
    "compile": "dynamic-code",
    "__import__": "dynamic-code",
    "system": "process",
    "popen": "process",
    "run": "process",
    "call": "process",
    "check_call": "process",
    "check_output": "process",
    "unlink": "filesystem-write",
    "remove": "filesystem-write",
    "rmtree": "filesystem-write",
    "write_text": "filesystem-write",
    "write_bytes": "filesystem-write",
    "rename": "filesystem-write",
    "replace": "filesystem-write",
    "connect": "network",
    "urlopen": "network",
    "getenv": "environment",
}

# Capability categories intentionally remain useful, compact evidence, but they
# are too coarse to guard an authority boundary by themselves: adding a second
# filesystem call to a module that already opens one file would not add a new
# category. These surfaces and their authority-bearing containers are therefore
# compared as exact AST multisets. A proposal may not add, remove, move, or alter
# one, nor change a local function that directly or transitively reaches one.
_AUTHORITY_MODULES: frozenset[str] = frozenset(
    {
        *_CAPABILITY_MODULES,
        "builtins",
        "atexit",
        "importlib",
        "inspect",
        "io",
        "os",
        "pathlib",
        "posix",
        "resource",
        "shutil",
        "signal",
        "sitecustomize",
        "sys",
        "tempfile",
    }
)
_AUTHORITY_CALL_NAMES: frozenset[str] = frozenset(
    {
        *_CAPABILITY_CALLS,
        "_exit",
        "abort",
        "breakpoint",
        "chroot",
        "delattr",
        "execl",
        "execle",
        "execlp",
        "execlpe",
        "execv",
        "execve",
        "execvp",
        "execvpe",
        "exit",
        "fork",
        "forkpty",
        "FileIO",
        "getattr",
        "globals",
        "import_module",
        "kill",
        "killpg",
        "locals",
        "pthread_kill",
        "posix_spawn",
        "posix_spawnp",
        "quit",
        "raise_signal",
        "reload",
        "send_signal",
        "setattr",
        "setgid",
        "setpgid",
        "setsid",
        "setuid",
        "spawnl",
        "spawnle",
        "spawnlp",
        "spawnlpe",
        "spawnv",
        "spawnve",
        "spawnvp",
        "spawnvpe",
        "startfile",
        "terminate",
        "unregister",
        "vars",
    }
)
_AUTHORITY_ATTRIBUTES: frozenset[str] = frozenset(
    {
        "__bases__",
        "__builtins__",
        "__class__",
        "__closure__",
        "__code__",
        "__dict__",
        "__func__",
        "__getattribute__",
        "__globals__",
        "__import__",
        "__loader__",
        "__mro__",
        "__setattr__",
        "__spec__",
        "__subclasses__",
        "_exit",
        "modules",
    }
)
_DYNAMIC_AUTHORITY_NAMES: frozenset[str] = frozenset(
    {
        "__builtins__",
        "__import__",
        "_exit",
        "compile",
        "eval",
        "exec",
        "exit",
        "quit",
    }
)
_TERMINATION_EXCEPTIONS: frozenset[str] = frozenset({"SystemExit"})


def _capabilities(tree: ast.AST) -> frozenset[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                capability = _CAPABILITY_MODULES.get(root)
                if capability:
                    found.add(capability)
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".", 1)[0]
            capability = _CAPABILITY_MODULES.get(root)
            if capability:
                found.add(capability)
        elif isinstance(node, ast.Call):
            name = _call_name(node.func)
            capability = _CAPABILITY_CALLS.get(name)
            if capability:
                found.add(capability)
        elif isinstance(node, ast.Attribute) and node.attr == "environ":
            found.add("environment")
    return frozenset(found)


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _authority_surface_changes(before_tree: ast.AST, after_tree: ast.AST) -> list[str]:
    """Describe any structural change to termination or dynamic authority."""
    before = _authority_surfaces(before_tree)
    after = _authority_surfaces(after_tree)
    additions = after - before
    removals = before - after
    changes: list[str] = []
    for prefix, delta in (("added", additions), ("removed/altered", removals)):
        for (label, _fingerprint), count in sorted(delta.items()):
            suffix = f" x{count}" if count > 1 else ""
            changes.append(f"{prefix} {label}{suffix}")
    return changes


def _authority_surfaces(tree: ast.AST) -> Counter[tuple[str, str]]:
    """Return exact, non-executing fingerprints for authority-bearing syntax."""
    aliases = _import_aliases(tree)
    sensitive_functions = _transitively_sensitive_functions(tree, aliases)
    parents = _parent_nodes(tree)
    surfaces: Counter[tuple[str, str]] = Counter()
    for function in ast.walk(tree):
        if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
            function.name in sensitive_functions
        ):
            _record_surface(
                surfaces,
                f"authority-function:{function.name}",
                function,
            )
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)) and _sensitive_import(node):
            _record_surface(surfaces, "import", node)
            _record_non_function_container(surfaces, node, parents)
            continue
        if isinstance(node, ast.Call):
            qualified = _qualified_name(node.func, aliases)
            terminal = qualified.rsplit(".", maxsplit=1)[-1]
            if _authority_call(node.func, aliases, sensitive_functions):
                _record_surface(surfaces, f"call:{qualified or terminal}", node)
                _record_non_function_container(surfaces, node, parents)
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            qualified = aliases.get(node.id, node.id)
            if qualified.rsplit(".", maxsplit=1)[-1] in sensitive_functions:
                _record_surface(surfaces, f"authority-reference:{qualified}", node)
                _record_non_function_container(surfaces, node, parents)
            continue
        if isinstance(node, ast.Raise) and _raises_termination(node, aliases):
            _record_surface(surfaces, "raise:SystemExit", node)
            _record_non_function_container(surfaces, node, parents)
            continue
        if isinstance(node, ast.Subscript) and _contains_dynamic_attribute(node.value):
            _record_surface(surfaces, "dynamic-attribute-subscript", node)
            _record_non_function_container(surfaces, node, parents)
            continue
        if isinstance(node, ast.Attribute):
            qualified = _qualified_name(node, aliases)
            if node.attr in _AUTHORITY_ATTRIBUTES:
                _record_surface(surfaces, f"attribute:{qualified}", node)
                _record_non_function_container(surfaces, node, parents)
    return surfaces


def _record_surface(
    surfaces: Counter[tuple[str, str]],
    label: str,
    node: ast.AST,
) -> None:
    fingerprint = ast.dump(node, include_attributes=False)
    surfaces[(label, fingerprint)] += 1


def _parent_nodes(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


def _record_non_function_container(
    surfaces: Counter[tuple[str, str]],
    node: ast.AST,
    parents: dict[ast.AST, ast.AST],
) -> None:
    """Bind module/class authority to its containing statement for integrity."""
    current = node
    while current in parents:
        parent = parents[current]
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return
        if isinstance(parent, ast.Module):
            _record_surface(surfaces, "authority-container:module", current)
            return
        current = parent


def _import_aliases(tree: ast.AST) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".", maxsplit=1)[0]
                aliases[bound] = alias.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                if alias.name == "*":
                    continue
                aliases[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    assignments: list[tuple[str, ast.AST]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                assignments.append((target.id, node.value))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.value is not None:
                assignments.append((node.target.id, node.value))
    for _ in range(len(assignments) + 1):
        changed = False
        for bound_name, value in assignments:
            if isinstance(value, (ast.Name, ast.Attribute)):
                resolved = _qualified_name(value, aliases)
            elif isinstance(value, (ast.Call, ast.Lambda)):
                resolved = f"__dynamic_callable__.{bound_name}"
            else:
                continue
            if resolved and aliases.get(bound_name) != resolved:
                aliases[bound_name] = resolved
                changed = True
        if not changed:
            break
    return aliases


def _sensitive_import(node: ast.Import | ast.ImportFrom) -> bool:
    if isinstance(node, ast.Import):
        return any(
            alias.name.split(".", maxsplit=1)[0] in _AUTHORITY_MODULES for alias in node.names
        )
    if not node.module:
        return False
    return node.module.split(".", maxsplit=1)[0] in _AUTHORITY_MODULES


def _qualified_name(node: ast.AST, aliases: dict[str, str]) -> str:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        prefix = _qualified_name(node.value, aliases)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _raises_termination(node: ast.Raise, aliases: dict[str, str]) -> bool:
    exception = node.exc
    if isinstance(exception, ast.Call):
        exception = exception.func
    qualified = _qualified_name(exception, aliases) if exception is not None else ""
    return qualified.rsplit(".", maxsplit=1)[-1] in _TERMINATION_EXCEPTIONS


def _contains_dynamic_attribute(node: ast.AST) -> bool:
    return any(
        (isinstance(item, ast.Attribute) and item.attr in _AUTHORITY_ATTRIBUTES)
        or (isinstance(item, ast.Name) and item.id in _DYNAMIC_AUTHORITY_NAMES)
        or (
            isinstance(item, ast.Constant)
            and isinstance(item.value, str)
            and item.value in (_DYNAMIC_AUTHORITY_NAMES | _AUTHORITY_ATTRIBUTES)
        )
        for item in ast.walk(node)
    )


def _transitively_sensitive_functions(
    tree: ast.AST,
    aliases: dict[str, str],
) -> frozenset[str]:
    """Find local functions that directly or transitively exercise authority."""
    functions = [
        node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    direct: set[str] = set()
    calls: dict[str, set[str]] = {}
    references: dict[str, set[str]] = {}
    for function in functions:
        function_calls: set[str] = set()
        function_references: set[str] = set()
        for node in _owned_function_nodes(function):
            if _direct_authority_node(node, aliases):
                direct.add(function.name)
            if isinstance(node, ast.Call):
                qualified = _qualified_name(node.func, aliases)
                function_calls.add(qualified.rsplit(".", maxsplit=1)[-1])
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                qualified = aliases.get(node.id, node.id)
                function_references.add(qualified.rsplit(".", maxsplit=1)[-1])
        calls.setdefault(function.name, set()).update(function_calls)
        references.setdefault(function.name, set()).update(function_references)

    sensitive = set(direct)
    changed = True
    while changed:
        changed = False
        for function_name, callees in calls.items():
            if function_name not in sensitive and (
                callees & sensitive or references.get(function_name, set()) & sensitive
            ):
                sensitive.add(function_name)
                changed = True
    return frozenset(sensitive)


def _owned_function_nodes(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
):
    """Walk a function body without attributing nested definitions to it."""
    pending: list[ast.AST] = list(function.body)
    while pending:
        node = pending.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        pending.extend(ast.iter_child_nodes(node))


def _direct_authority_node(node: ast.AST, aliases: dict[str, str]) -> bool:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return _sensitive_import(node)
    if isinstance(node, ast.Call):
        return _authority_call(node.func, aliases, frozenset())
    if isinstance(node, ast.Raise):
        return _raises_termination(node, aliases)
    if isinstance(node, ast.Subscript):
        return _contains_dynamic_attribute(node.value)
    return isinstance(node, ast.Attribute) and node.attr in _AUTHORITY_ATTRIBUTES


def _authority_call(
    function: ast.AST,
    aliases: dict[str, str],
    sensitive_functions: frozenset[str],
) -> bool:
    qualified = _qualified_name(function, aliases)
    terminal = qualified.rsplit(".", maxsplit=1)[-1]
    root = qualified.split(".", maxsplit=1)[0]
    return (
        terminal in _AUTHORITY_CALL_NAMES
        or terminal in sensitive_functions
        or root in _AUTHORITY_MODULES
        or root == "__dynamic_callable__"
        or not isinstance(function, (ast.Name, ast.Attribute))
    )


def _changed_lines(before: str, after: str) -> int:
    matcher = SequenceMatcher(a=before.splitlines(), b=after.splitlines(), autojunk=False)
    total = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal":
            total += max(i2 - i1, j2 - j1)
    return total


def evaluation_to_dict(evaluation: UtilityEvaluation) -> dict[str, Any]:
    """Return a stable JSON-ready evidence payload."""
    return {
        "safe": evaluation.safe,
        "safety_reasons": list(evaluation.safety_reasons),
        "before_metrics": dict(evaluation.before_metrics),
        "after_metrics": dict(evaluation.after_metrics),
        "improved": evaluation.improvement.improved,
        "improvement_reason": evaluation.improvement.reason,
        "before_capabilities": sorted(evaluation.before_capabilities),
        "after_capabilities": sorted(evaluation.after_capabilities),
        "changed_lines": evaluation.changed_lines,
    }
