"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.piranha.utility_engine           ║
# ║ purpose:      Propose deterministic, utility-oriented Python║
# ║               mutations from trusted AST patterns while     ║
# ║               preserving governed source headers exactly.   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - EngineContext containing Python source and feedback      ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - EngineResult containing one full-file replacement       ║
# ║   - MutationCandidate metadata for the selected change      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must derive mutations only from conservative AST shapes ║
# ║   - Must preserve every CPC block byte for byte              ║
# ║   - Must not execute target code or launch subprocesses      ║
# ║   - Must not erase comments within a changed line range      ║
# ║                                                              ║
# ║ invariants:                                                   ║
# ║   - Identical source and feedback produce identical metadata║
# ║   - Every successful result parses as Python                 ║
# ║                                                              ║
# ║ side_effects:                                                 ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not mutate files directly                             ║
# ║   - Do not bypass Code Covenant proposal gates               ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [utility] reduce incidental control-flow complexity     ║
# ║   - [security] keep proposal generation non-executing       ║
# ║   - [determinism] emit stable hashes and strategy labels    ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: implementation_draft                          ║
# ║ language:     python                                         ║
# ║ cohort:       piranha                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import time
import tokenize
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from code_covenant.contracts.parser import find_cpc_blocks
from code_covenant.portfolio.engines import EngineContext, EngineResult

BRANCH_TO_BOOL = "branch-to-bool-expression"
GUARD_RETURN_TO_CONDITIONAL = "guard-return-to-conditional"
LOOP_TO_ANY = "loop-to-any"
LIST_ACCUMULATOR_TO_COMPREHENSION = "list-accumulator-to-comprehension"

_STRATEGY_ORDER = {
    BRANCH_TO_BOOL: 0,
    GUARD_RETURN_TO_CONDITIONAL: 1,
    LOOP_TO_ANY: 2,
    LIST_ACCUMULATOR_TO_COMPREHENSION: 3,
}
_SCOPE_SENSITIVE_NODES = (
    ast.Await,
    ast.Lambda,
    ast.NamedExpr,
    ast.Starred,
    ast.Yield,
    ast.YieldFrom,
)
_SCOPE_OBSERVERS = frozenset({"dir", "eval", "exec", "globals", "locals", "super", "vars"})


@dataclass(frozen=True, slots=True)
class MutationCandidate:
    """One auditable whole-file proposal derived from a bounded source patch."""

    strategy: str
    candidate_hash: str
    source_hash: str
    line_start: int
    line_end: int
    replacement: str
    after_source: str
    novelty_tags: tuple[str, ...]
    estimated_line_reduction: int


@dataclass(frozen=True, slots=True)
class _Patch:
    strategy: str
    line_start: int
    line_end: int
    code: str
    novelty_tags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class UtilityMutationEngine:
    """Trusted deterministic engine for a small set of semantics-aware rewrites."""

    name: str = "piranha-utility"

    def candidates(self, ctx: EngineContext) -> tuple[MutationCandidate, ...]:
        """Return unseen candidates in deterministic selection order."""
        try:
            tree = ast.parse(ctx.before_source, filename=str(ctx.target_path))
        except SyntaxError:
            return ()
        return _discover_candidates(
            ctx.before_source,
            tree,
            seen_hashes=_seen_candidate_hashes(ctx),
        )

    def propose(self, ctx: EngineContext) -> EngineResult:
        """Select the first unseen safe mutation and return its full source text."""
        started = time.perf_counter()
        try:
            tree = ast.parse(ctx.before_source, filename=str(ctx.target_path))
        except SyntaxError as exc:
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - started,
                error=f"source is not valid Python: {exc.msg} (line {exc.lineno})",
            )

        try:
            candidates = _discover_candidates(
                ctx.before_source,
                tree,
                seen_hashes=_seen_candidate_hashes(ctx),
            )
        except Exception as exc:  # noqa: BLE001 - Engine failures are result data
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - started,
                error=f"utility mutation discovery failed: {exc!r}",
            )
        if not candidates:
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - started,
                error="no unseen utility-preserving mutation candidate found",
            )

        candidate = candidates[0]
        metadata: dict[str, Any] = {
            "candidate_hash": candidate.candidate_hash,
            "source_hash": candidate.source_hash,
            "strategy": candidate.strategy,
            "novelty_tags": list(candidate.novelty_tags),
            "target_lines": [candidate.line_start, candidate.line_end],
            "estimated_line_reduction": candidate.estimated_line_reduction,
        }
        return EngineResult(
            ok=True,
            after_source=candidate.after_source,
            duration_s=time.perf_counter() - started,
            prompt_id=f"{self.name}:{candidate.candidate_hash[:16]}",
            extra=metadata,
        )


def _discover_candidates(
    source: str,
    tree: ast.Module,
    *,
    seen_hashes: frozenset[str],
) -> tuple[MutationCandidate, ...]:
    patches: list[_Patch] = []
    parents = _parent_nodes(tree)
    patches.extend(_branch_patches(source, tree))
    for statements in _statement_lists(tree):
        patches.extend(_adjacent_branch_patches(source, tree, statements))
        patches.extend(_guard_return_patches(source, statements))
        patches.extend(_loop_to_any_patches(source, tree, statements, parents))
        patches.extend(_list_comprehension_patches(source, tree, statements, parents))

    candidates: dict[str, MutationCandidate] = {}
    for patch in patches:
        candidate = _candidate_from_patch(source, patch)
        if candidate is None or candidate.candidate_hash in seen_hashes:
            continue
        candidates[candidate.candidate_hash] = candidate
    return tuple(
        sorted(
            candidates.values(),
            key=lambda candidate: (
                candidate.line_start,
                _STRATEGY_ORDER[candidate.strategy],
                candidate.line_end,
                candidate.candidate_hash,
            ),
        )
    )


def _branch_patches(source: str, tree: ast.Module) -> list[_Patch]:
    if _binds_name(tree, "bool"):
        return []
    patches: list[_Patch] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        if len(node.body) != 1 or len(node.orelse) != 1:
            continue
        truthy = _returned_bool(node.body[0])
        falsy = _returned_bool(node.orelse[0])
        if truthy is None or falsy is None or truthy == falsy:
            continue
        if not _safe_expression(node.test):
            continue
        line_start, line_end = _node_lines(node)
        if _range_has_protected_tokens(source, line_start, line_end):
            continue
        test = ast.unparse(node.test)
        code = _boolean_return_code(test, truthy)
        patches.append(
            _Patch(
                strategy=BRANCH_TO_BOOL,
                line_start=line_start,
                line_end=line_end,
                code=code,
                novelty_tags=(
                    "ast-derived",
                    "boolean-normalization",
                    "control-flow-collapse",
                    "cpc-byte-preserving",
                ),
            )
        )
    return patches


def _adjacent_branch_patches(
    source: str,
    tree: ast.Module,
    statements: list[ast.stmt],
) -> list[_Patch]:
    """Collapse an if-return followed by its opposite Boolean fallback."""
    if _binds_name(tree, "bool"):
        return []
    patches: list[_Patch] = []
    for index in range(len(statements) - 1):
        branch = statements[index]
        fallback = statements[index + 1]
        if not isinstance(branch, ast.If) or branch.orelse or len(branch.body) != 1:
            continue
        truthy = _returned_bool(branch.body[0])
        falsy = _returned_bool(fallback)
        if truthy is None or falsy is None or truthy == falsy:
            continue
        if not _safe_expression(branch.test):
            continue
        line_start = branch.lineno
        line_end = _node_lines(fallback)[1]
        if _range_has_protected_tokens(source, line_start, line_end):
            continue
        test = ast.unparse(branch.test)
        code = _boolean_return_code(test, truthy)
        patches.append(
            _Patch(
                strategy=BRANCH_TO_BOOL,
                line_start=line_start,
                line_end=line_end,
                code=code,
                novelty_tags=(
                    "ast-derived",
                    "boolean-normalization",
                    "guard-clause-collapse",
                    "cpc-byte-preserving",
                ),
            )
        )
    return patches


def _boolean_return_code(test: str, truthy: bool) -> str:
    # `not` already normalizes arbitrary truthiness to an exact bool. Avoiding
    # an extra bool() call makes the inverse form smaller in source and bytecode.
    return f"return bool({test})" if truthy else f"return not ({test})"


def _guard_return_patches(source: str, statements: list[ast.stmt]) -> list[_Patch]:
    """Collapse a simple guard return and its fallback into one conditional."""
    patches: list[_Patch] = []
    for index in range(len(statements) - 1):
        branch = statements[index]
        fallback = statements[index + 1]
        if not isinstance(branch, ast.If) or branch.orelse or len(branch.body) != 1:
            continue
        guarded = branch.body[0]
        if not isinstance(guarded, ast.Return) or not isinstance(fallback, ast.Return):
            continue
        if guarded.value is None or fallback.value is None:
            continue
        guarded_bool = _returned_bool(guarded)
        fallback_bool = _returned_bool(fallback)
        if guarded_bool is not None and fallback_bool is not None:
            continue
        if not all(
            _safe_expression(expression)
            for expression in (branch.test, guarded.value, fallback.value)
        ):
            continue
        line_start = branch.lineno
        line_end = _node_lines(fallback)[1]
        if _range_has_protected_tokens(source, line_start, line_end):
            continue
        conditional = ast.IfExp(
            test=branch.test,
            body=guarded.value,
            orelse=fallback.value,
        )
        code = ast.unparse(ast.Return(value=conditional))
        if not _replacement_fits(source, line_start, code):
            continue
        patches.append(
            _Patch(
                strategy=GUARD_RETURN_TO_CONDITIONAL,
                line_start=line_start,
                line_end=line_end,
                code=code,
                novelty_tags=(
                    "ast-derived",
                    "guard-clause-collapse",
                    "lazy-arm-preserving",
                    "cpc-byte-preserving",
                ),
            )
        )
    return patches


def _loop_to_any_patches(
    source: str,
    tree: ast.Module,
    statements: list[ast.stmt],
    parents: dict[ast.AST, ast.AST],
) -> list[_Patch]:
    if _binds_name(tree, "any"):
        return []
    patches: list[_Patch] = []
    for index in range(len(statements) - 1):
        loop = statements[index]
        fallback = statements[index + 1]
        if not isinstance(loop, ast.For) or loop.orelse:
            continue
        if not isinstance(loop.target, ast.Name) or len(loop.body) != 1:
            continue
        condition = loop.body[0]
        if not isinstance(condition, ast.If) or condition.orelse:
            continue
        if len(condition.body) != 1 or _returned_bool(condition.body[0]) is not True:
            continue
        if _returned_bool(fallback) is not False:
            continue
        if not _safe_expression(loop.iter) or not _safe_expression(condition.test):
            continue
        line_start = loop.lineno
        line_end = _node_lines(fallback)[1]
        if _removed_bindings_are_observable(
            tree,
            loop,
            parents,
            names=frozenset({loop.target.id}),
            line_start=line_start,
            line_end=line_end,
        ):
            continue
        if _range_has_protected_tokens(source, line_start, line_end):
            continue
        target = ast.unparse(loop.target)
        iterable = ast.unparse(loop.iter)
        predicate = ast.unparse(condition.test)
        patches.append(
            _Patch(
                strategy=LOOP_TO_ANY,
                line_start=line_start,
                line_end=line_end,
                code=f"return any({predicate} for {target} in {iterable})",
                novelty_tags=(
                    "ast-derived",
                    "short-circuit-preserving",
                    "iterator-reduction",
                    "cpc-byte-preserving",
                ),
            )
        )
    return patches


def _list_comprehension_patches(
    source: str,
    tree: ast.Module,
    statements: list[ast.stmt],
    parents: dict[ast.AST, ast.AST],
) -> list[_Patch]:
    patches: list[_Patch] = []
    for index in range(len(statements) - 2):
        assignment, loop, result = statements[index : index + 3]
        accumulator = _empty_list_target(assignment)
        if accumulator is None or not isinstance(loop, ast.For) or loop.orelse:
            continue
        if not isinstance(loop.target, ast.Name) or loop.target.id == accumulator:
            continue
        if _returned_name(result) != accumulator:
            continue
        append_value, predicate = _append_pattern(loop, accumulator)
        if append_value is None:
            continue
        expressions = [loop.iter, append_value]
        if predicate is not None:
            expressions.append(predicate)
        if not all(_safe_expression(expression) for expression in expressions):
            continue
        if any(_loads_name(expression, accumulator) for expression in expressions):
            continue
        line_start = assignment.lineno
        line_end = _node_lines(result)[1]
        if _removed_bindings_are_observable(
            tree,
            assignment,
            parents,
            names=frozenset({accumulator, loop.target.id}),
            line_start=line_start,
            line_end=line_end,
        ):
            continue
        if _range_has_protected_tokens(source, line_start, line_end):
            continue
        target = ast.unparse(loop.target)
        iterable = ast.unparse(loop.iter)
        value = ast.unparse(append_value)
        filter_clause = ""
        novelty = [
            "ast-derived",
            "declarative-collection",
            "allocation-preserving",
            "cpc-byte-preserving",
        ]
        if predicate is not None:
            filter_clause = f" if {ast.unparse(predicate)}"
            novelty.append("filter-fusion")
        patches.append(
            _Patch(
                strategy=LIST_ACCUMULATOR_TO_COMPREHENSION,
                line_start=line_start,
                line_end=line_end,
                code=(f"return [{value} for {target} in {iterable}{filter_clause}]"),
                novelty_tags=tuple(novelty),
            )
        )
    return patches


def _append_pattern(
    loop: ast.For,
    accumulator: str,
) -> tuple[ast.expr | None, ast.expr | None]:
    if len(loop.body) != 1:
        return None, None
    statement = loop.body[0]
    direct = _appended_value(statement, accumulator)
    if direct is not None:
        return direct, None
    if not isinstance(statement, ast.If) or statement.orelse:
        return None, None
    if len(statement.body) != 1:
        return None, None
    guarded = _appended_value(statement.body[0], accumulator)
    if guarded is None:
        return None, None
    return guarded, statement.test


def _appended_value(statement: ast.stmt, accumulator: str) -> ast.expr | None:
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        return None
    call = statement.value
    if len(call.args) != 1 or call.keywords:
        return None
    if not isinstance(call.func, ast.Attribute) or call.func.attr != "append":
        return None
    if not isinstance(call.func.value, ast.Name) or call.func.value.id != accumulator:
        return None
    return call.args[0]


def _empty_list_target(statement: ast.stmt) -> str | None:
    if not isinstance(statement, ast.Assign) or len(statement.targets) != 1:
        return None
    target = statement.targets[0]
    if not isinstance(target, ast.Name):
        return None
    if not isinstance(statement.value, ast.List) or statement.value.elts:
        return None
    return target.id


def _returned_bool(statement: ast.stmt) -> bool | None:
    if not isinstance(statement, ast.Return):
        return None
    value = statement.value
    if not isinstance(value, ast.Constant) or type(value.value) is not bool:
        return None
    return cast(bool, value.value)


def _returned_name(statement: ast.stmt) -> str | None:
    if not isinstance(statement, ast.Return) or not isinstance(statement.value, ast.Name):
        return None
    return statement.value.id


def _safe_expression(expression: ast.expr) -> bool:
    for node in ast.walk(expression):
        if isinstance(node, _SCOPE_SENSITIVE_NODES):
            return False
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id in _SCOPE_OBSERVERS:
            return False
    return True


def _loads_name(expression: ast.expr, name: str) -> bool:
    return any(
        isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id == name
        for node in ast.walk(expression)
    )


def _binds_name(tree: ast.AST, name: str) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == name:
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                return True
        elif isinstance(node, ast.arg) and node.arg == name:
            return True
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == name:
                return True
        elif isinstance(node, ast.alias):
            bound = node.asname or node.name.split(".", maxsplit=1)[0]
            if bound == name:
                return True
        elif isinstance(node, ast.ExceptHandler) and node.name == name:
            return True
        elif isinstance(node, (ast.Global, ast.Nonlocal)) and name in node.names:
            return True
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name == name:
            return True
        elif isinstance(node, ast.MatchMapping) and node.rest == name:
            return True
    return False


def _statement_lists(tree: ast.AST) -> list[list[ast.stmt]]:
    statement_lists: list[list[ast.stmt]] = []
    for node in ast.walk(tree):
        for _field, value in ast.iter_fields(node):
            if not isinstance(value, list) or not value:
                continue
            if all(isinstance(item, ast.stmt) for item in value):
                statement_lists.append(cast(list[ast.stmt], value))
    return statement_lists


def _parent_nodes(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


def _removed_bindings_are_observable(
    tree: ast.Module,
    node: ast.AST,
    parents: dict[ast.AST, ast.AST],
    *,
    names: frozenset[str],
    line_start: int,
    line_end: int,
) -> bool:
    """Reject scope-changing rewrites when removed locals can be observed."""
    scope = _enclosing_lexical_scope(tree, node, parents)
    for candidate in ast.walk(scope):
        if isinstance(candidate, (ast.Global, ast.Nonlocal)) and names.intersection(
            candidate.names
        ):
            return True
        candidate_line = getattr(candidate, "lineno", 0)
        if line_start <= candidate_line <= line_end:
            continue
        if (
            isinstance(candidate, ast.Name)
            and candidate.id in names
            and isinstance(candidate.ctx, (ast.Load, ast.Del))
        ):
            return True
        if (
            isinstance(candidate, ast.Call)
            and isinstance(candidate.func, ast.Name)
            and candidate.func.id in {"dir", "eval", "exec", "locals", "vars"}
        ):
            return True
    return False


def _enclosing_lexical_scope(
    tree: ast.Module,
    node: ast.AST,
    parents: dict[ast.AST, ast.AST],
) -> ast.AST:
    current = node
    while current in parents:
        current = parents[current]
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.Module)):
            return current
    return tree


def _candidate_from_patch(source: str, patch: _Patch) -> MutationCandidate | None:
    replacement = _render_replacement(
        source,
        patch.line_start,
        patch.line_end,
        patch.code,
    )
    after_source = _replace_lines(
        source,
        patch.line_start,
        patch.line_end,
        replacement,
    )
    if after_source == source or _cpc_payloads(after_source) != _cpc_payloads(source):
        return None
    try:
        ast.parse(after_source)
    except SyntaxError:
        return None

    source_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()
    identity = json.dumps(
        {
            "line_end": patch.line_end,
            "line_start": patch.line_start,
            "replacement": replacement,
            "source_hash": source_hash,
            "strategy": patch.strategy,
            "version": 1,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    candidate_hash = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return MutationCandidate(
        strategy=patch.strategy,
        candidate_hash=candidate_hash,
        source_hash=source_hash,
        line_start=patch.line_start,
        line_end=patch.line_end,
        replacement=replacement,
        after_source=after_source,
        novelty_tags=patch.novelty_tags,
        estimated_line_reduction=patch.line_end - patch.line_start,
    )


def _render_replacement(source: str, start: int, end: int, code: str) -> str:
    lines = source.splitlines(keepends=True)
    first_line = lines[start - 1]
    indentation = first_line[: len(first_line) - len(first_line.lstrip(" \t"))]
    final_line = lines[end - 1]
    if final_line.endswith("\r\n"):
        ending = "\r\n"
    elif final_line.endswith(("\n", "\r")):
        ending = final_line[-1]
    else:
        ending = ""
    rendered = ending.join(f"{indentation}{line}" for line in code.splitlines())
    return rendered + ending


def _replacement_fits(source: str, line: int, code: str, *, limit: int = 100) -> bool:
    first_line = source.splitlines()[line - 1]
    indentation = first_line[: len(first_line) - len(first_line.lstrip(" \t"))]
    return all(len(indentation + item) <= limit for item in code.splitlines())


def _replace_lines(
    source: str,
    start: int,
    end: int,
    replacement: str,
) -> str:
    lines = source.splitlines(keepends=True)
    return "".join([*lines[: start - 1], replacement, *lines[end:]])


def _cpc_payloads(source: str) -> tuple[str, ...]:
    lines = source.splitlines(keepends=True)
    return tuple("".join(lines[start - 1 : end]) for start, end in find_cpc_blocks(source))


def _range_has_protected_tokens(source: str, start: int, end: int) -> bool:
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for token in tokens:
            if not start <= token.start[0] <= end:
                continue
            if token.type == tokenize.COMMENT:
                return True
            if token.type == tokenize.OP and token.string == ";":
                return True
    except (IndentationError, tokenize.TokenError):
        return True
    return False


def _node_lines(node: ast.AST) -> tuple[int, int]:
    line_start = getattr(node, "lineno", 0)
    line_end = getattr(node, "end_lineno", line_start) or line_start
    return int(line_start), int(line_end)


def _seen_candidate_hashes(ctx: EngineContext) -> frozenset[str]:
    feedback = getattr(ctx, "feedback", None)
    found: set[str] = set()
    _collect_feedback_hashes(feedback, found, direct=True)
    return frozenset(found)


def _collect_feedback_hashes(value: Any, found: set[str], *, direct: bool) -> None:
    if value is None:
        return
    if isinstance(value, str):
        if direct and value:
            found.add(value)
        return
    if isinstance(value, Mapping):
        for key, nested in value.items():
            label = str(key)
            if label in {
                "candidate_hash",
                "candidate_hashes",
                "seen_candidate_hashes",
                "seen_hashes",
            }:
                _collect_feedback_hashes(nested, found, direct=True)
            elif label in {
                "attempts",
                "candidates",
                "feedback",
                "history",
                "mutation",
                "records",
            }:
                _collect_feedback_hashes(nested, found, direct=False)
        return
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        for item in value:
            _collect_feedback_hashes(item, found, direct=direct)
        return
    candidate_hash = getattr(value, "candidate_hash", None)
    if isinstance(candidate_hash, str) and candidate_hash:
        found.add(candidate_hash)
    for attribute in ("candidate_hashes", "seen_candidate_hashes", "seen_hashes"):
        nested = getattr(value, attribute, None)
        if nested is not None:
            _collect_feedback_hashes(nested, found, direct=True)
