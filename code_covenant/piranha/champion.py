"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.piranha.champion                 ║
# ║ purpose:      Track the current champion proposal for each   ║
# ║               target in a Piranha Lab run, along with        ║
# ║               per-target challenger counts and rejection     ║
# ║               streaks. Champion state persists to disk so a  ║
# ║               lab can resume across invocations.             ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - Module name, proposal outcomes                           ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - ChampionState records, summary dicts                     ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - A champion slot is only updated when the lab observes a  ║
# ║     successful merge                                         ║
# ║   - Rejections must not overwrite a champion                 ║
# ║   - Must serialise to plain JSON (path values as strings)    ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - champion_proposal_id is set iff a merge has occurred     ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads and writes the state JSON file                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not promote a challenger on a non-merge outcome       ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] small, explicit state transitions              ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       piranha                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ChampionState:
    """Per-target champion / challenger bookkeeping."""

    module: str
    challenger_attempts: int = 0
    champion_attempts: int = 0
    rejection_streak: int = 0
    champion_proposal_id: str | None = None
    champion_folder: str | None = None
    last_proposal_id: str | None = None
    last_decision: str | None = None
    merges: int = 0
    rejects: int = 0
    reviews: int = 0

    def record(
        self,
        *,
        proposal_id: str | None,
        decision: str | None,
        proposal_folder: str | None,
    ) -> None:
        self.challenger_attempts += 1
        self.last_proposal_id = proposal_id
        self.last_decision = decision
        if decision == "merge":
            self.champion_attempts += 1
            self.merges += 1
            self.rejection_streak = 0
            self.champion_proposal_id = proposal_id
            self.champion_folder = proposal_folder
        elif decision == "reject":
            self.rejects += 1
            self.rejection_streak += 1
        elif decision == "review":
            self.reviews += 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "module": self.module,
            "challenger_attempts": self.challenger_attempts,
            "champion_attempts": self.champion_attempts,
            "rejection_streak": self.rejection_streak,
            "champion_proposal_id": self.champion_proposal_id,
            "champion_folder": self.champion_folder,
            "last_proposal_id": self.last_proposal_id,
            "last_decision": self.last_decision,
            "merges": self.merges,
            "rejects": self.rejects,
            "reviews": self.reviews,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChampionState:
        return cls(
            module=data["module"],
            challenger_attempts=int(data.get("challenger_attempts", 0)),
            champion_attempts=int(data.get("champion_attempts", 0)),
            rejection_streak=int(data.get("rejection_streak", 0)),
            champion_proposal_id=data.get("champion_proposal_id"),
            champion_folder=data.get("champion_folder"),
            last_proposal_id=data.get("last_proposal_id"),
            last_decision=data.get("last_decision"),
            merges=int(data.get("merges", 0)),
            rejects=int(data.get("rejects", 0)),
            reviews=int(data.get("reviews", 0)),
        )


@dataclass
class ChampionTable:
    """Collection of ChampionStates keyed by target module."""

    entries: dict[str, ChampionState] = field(default_factory=dict)

    def get_or_create(self, module: str) -> ChampionState:
        if module not in self.entries:
            self.entries[module] = ChampionState(module=module)
        return self.entries[module]

    def record_attempt(
        self,
        *,
        module: str,
        proposal_id: str | None,
        decision: str | None,
        proposal_folder: str | None,
    ) -> ChampionState:
        state = self.get_or_create(module)
        state.record(
            proposal_id=proposal_id,
            decision=decision,
            proposal_folder=proposal_folder,
        )
        return state

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": "1.0",
            "entries": {m: s.as_dict() for m, s in self.entries.items()},
        }
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> ChampionTable:
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        entries = {
            m: ChampionState.from_dict(row) for m, row in raw.get("entries", {}).items()
        }
        return cls(entries=entries)

    def summary(self) -> dict[str, Any]:
        if not self.entries:
            return {
                "targets": 0, "with_champion": 0, "total_merges": 0,
                "total_rejects": 0, "total_reviews": 0,
            }
        return {
            "targets": len(self.entries),
            "with_champion": sum(
                1 for s in self.entries.values() if s.champion_proposal_id
            ),
            "total_merges": sum(s.merges for s in self.entries.values()),
            "total_rejects": sum(s.rejects for s in self.entries.values()),
            "total_reviews": sum(s.reviews for s in self.entries.values()),
            "max_rejection_streak": max(
                (s.rejection_streak for s in self.entries.values()), default=0
            ),
        }
