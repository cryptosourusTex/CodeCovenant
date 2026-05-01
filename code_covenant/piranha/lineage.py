"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.piranha.lineage                  ║
# ║ purpose:      Walk ledger.jsonl, build parent_proposal_id    ║
# ║               lineage trees per target, and surface the best ║
# ║               and worst lineages for the Piranha Lab report. ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - ledger: list of ledger dicts (or Path to jsonl)          ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - list[LineageNode] roots per target                       ║
# ║   - best/worst lineage summaries                             ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never raise on partial ledger data                  ║
# ║   - Chains are identified by walking parent_proposal_id      ║
# ║   - Worst lineage = longest rejection streak from a single   ║
# ║     root; best = longest merge chain                         ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every ledger proposal appears exactly once in the tree   ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not silently drop ledger rows with missing decisions  ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] compact lineage summaries                      ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       piranha                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LineageNode:
    """One proposal node in a lineage tree."""

    proposal_id: str
    parent_proposal_id: str | None
    module: str
    decision: str | None
    merged: bool
    reason: str
    children: list["LineageNode"] = field(default_factory=list)

    def flatten_chain(self) -> list["LineageNode"]:
        chain: list[LineageNode] = [self]
        while chain[-1].children:
            chain.append(chain[-1].children[0])
        return chain


@dataclass
class LineageReport:
    """Aggregate lineage analysis returned to the Piranha Lab."""

    roots: list[LineageNode]
    best_lineage: list[str]
    worst_lineage: list[str]
    poisoned_lineages: list[list[str]]
    per_target_chains: dict[str, int]
    total_nodes: int


def analyze_lineages(ledger: list[dict[str, Any]]) -> LineageReport:
    """Build lineage trees from a ledger and identify best / worst chains."""
    nodes = _build_nodes(ledger)
    _link_children(nodes)
    roots = _identify_roots(nodes)
    best = _longest_merge_chain(roots)
    worst = _longest_reject_chain(roots)
    poisoned = _poisoned_lineages(roots, threshold=3)
    per_target_chains: dict[str, int] = defaultdict(int)
    for root in roots:
        per_target_chains[root.module] += 1
    return LineageReport(
        roots=roots,
        best_lineage=[n.proposal_id for n in best],
        worst_lineage=[n.proposal_id for n in worst],
        poisoned_lineages=[[n.proposal_id for n in chain] for chain in poisoned],
        per_target_chains=dict(per_target_chains),
        total_nodes=len(nodes),
    )


def _build_nodes(ledger: list[dict[str, Any]]) -> dict[str, LineageNode]:
    nodes: dict[str, LineageNode] = {}
    for entry in ledger:
        proposal_id = entry.get("proposal_id")
        if not isinstance(proposal_id, str):
            continue
        nodes[proposal_id] = LineageNode(
            proposal_id=proposal_id,
            parent_proposal_id=entry.get("parent_proposal_id"),
            module=str(entry.get("module") or "unknown"),
            decision=entry.get("decision"),
            merged=bool(entry.get("merged")),
            reason=str(entry.get("reason") or ""),
        )
    return nodes


def _link_children(nodes: dict[str, LineageNode]) -> None:
    for node in nodes.values():
        parent_id = node.parent_proposal_id
        if parent_id and parent_id in nodes:
            nodes[parent_id].children.append(node)


def _identify_roots(nodes: dict[str, LineageNode]) -> list[LineageNode]:
    return [
        node
        for node in nodes.values()
        if not node.parent_proposal_id or node.parent_proposal_id not in nodes
    ]


def _longest_merge_chain(roots: list[LineageNode]) -> list[LineageNode]:
    best: list[LineageNode] = []
    for root in roots:
        chain = _best_merge_path_from(root)
        if len(chain) > len(best):
            best = chain
    return best


def _best_merge_path_from(node: LineageNode) -> list[LineageNode]:
    prefix = [node] if node.merged else []
    best_tail: list[LineageNode] = []
    for child in node.children:
        candidate = _best_merge_path_from(child) if child.merged else []
        if len(candidate) > len(best_tail):
            best_tail = candidate
    return prefix + best_tail if node.merged else best_tail


def _longest_reject_chain(roots: list[LineageNode]) -> list[LineageNode]:
    worst: list[LineageNode] = []
    for root in roots:
        chain = _longest_reject_path_from(root)
        if len(chain) > len(worst):
            worst = chain
    return worst


def _longest_reject_path_from(node: LineageNode) -> list[LineageNode]:
    prefix = [node] if node.decision == "reject" else []
    best_tail: list[LineageNode] = []
    for child in node.children:
        candidate = _longest_reject_path_from(child)
        if len(candidate) > len(best_tail):
            best_tail = candidate
    if node.decision == "reject":
        return prefix + best_tail
    return best_tail


def _poisoned_lineages(
    roots: list[LineageNode], *, threshold: int
) -> list[list[LineageNode]]:
    results: list[list[LineageNode]] = []
    for root in roots:
        for chain in _collect_reject_chains(root):
            if len(chain) >= threshold:
                results.append(chain)
    return results


def _collect_reject_chains(node: LineageNode) -> list[list[LineageNode]]:
    chains: list[list[LineageNode]] = []
    if node.decision != "reject":
        for child in node.children:
            chains.extend(_collect_reject_chains(child))
        return chains
    chains = [[node]]
    for child in node.children:
        if child.decision == "reject":
            for tail in _collect_reject_chains(child):
                chains.append([node] + tail)
        else:
            chains.extend(_collect_reject_chains(child))
    return chains
