"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.scheduler              ║
# ║ purpose:      Order TargetRecords for a portfolio run and    ║
# ║               return the next target to work on. Default     ║
# ║               policy: longest-idle-wins, with tie-break on   ║
# ║               fewest attempts. Allows revisits once every    ║
# ║               target has been attempted at least once.       ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - targets: list[TargetRecord]                              ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Ordered iterator of TargetRecords                        ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not return None while targets exist                 ║
# ║   - Must mutate only attempt/time fields via mark_attempt    ║
# ║   - Order must be deterministic for identical input state    ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every target is attempted at least once before any is    ║
# ║     revisited                                                ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None on pick_next; mark_attempt updates counters         ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not pick_next on an empty target list                 ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] deterministic, obvious policy                  ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field

from code_covenant.portfolio.inventory import TargetRecord


@dataclass
class TargetScheduler:
    """Longest-idle-wins scheduler with deterministic tie-breaking."""

    targets: list[TargetRecord]
    pass_count: int = 0
    _cursor: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.targets:
            raise ValueError("scheduler requires at least one target")

    def pick_next(self) -> TargetRecord:
        """Return the next TargetRecord to attempt."""
        unattempted = [t for t in self.targets if t.attempts == 0]
        if unattempted:
            return min(unattempted, key=lambda t: t.module)
        self.pass_count = max(self.pass_count, 1)
        return min(
            self.targets,
            key=lambda t: (
                t.last_attempt_at if t.last_attempt_at is not None else 0.0,
                t.attempts,
                t.module,
            ),
        )

    def mark_attempt(
        self,
        target: TargetRecord,
        decision: str | None,
        now: float,
        reason: str = "",
        failure_dimensions: list[str] | None = None,
    ) -> None:
        """Record that `target` was just attempted with the given decision."""
        target.attempts += 1
        target.last_attempt_at = now
        target.last_decision = decision
        target.last_reason = reason
        if failure_dimensions:
            target.failure_dimensions.extend(failure_dimensions)
        if decision == "merge":
            target.merges += 1
        elif decision == "review":
            target.reviews += 1
        elif decision == "reject":
            target.rejects += 1

    def stats(self) -> dict[str, int]:
        """Return high-level counters across every target."""
        return {
            "targets": len(self.targets),
            "attempts": sum(t.attempts for t in self.targets),
            "merges": sum(t.merges for t in self.targets),
            "reviews": sum(t.reviews for t in self.targets),
            "rejects": sum(t.rejects for t in self.targets),
            "pass_count": self.pass_count,
        }
