"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.ledger                      ║
# ║ purpose:      Append-only JSONL ledger for proposal outcomes ║
# ║               so every evaluated change leaves an auditable  ║
# ║               record independent of the filesystem proposal  ║
# ║               folder.                                        ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - ledger_path: Path                                        ║
# ║   - entry: dict                                              ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - None (writes to disk)                                    ║
# ║   - List of entries on read                                  ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never rewrite existing lines                        ║
# ║   - Must create parent directories as needed                 ║
# ║   - Each line must be a standalone JSON object               ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Ordering in the file is insertion order                  ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Appends to the ledger file                               ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not truncate or rewrite the ledger                    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [durability] append-only, crash-safe                     ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def append_ledger_entry(ledger_path: Path, entry: dict[str, Any]) -> None:
    """Append a single JSON-serialisable dict as a new line in the ledger."""
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(entry, sort_keys=True)
    with ledger_path.open("a", encoding="utf-8") as handle:
        handle.write(payload + "\n")


def read_ledger(ledger_path: Path) -> list[dict[str, Any]]:
    """Read every line of the ledger as a JSON object. Missing file = []."""
    if not ledger_path.exists():
        return []
    entries: list[dict[str, Any]] = []
    for raw in ledger_path.read_text(encoding="utf-8").splitlines():
        stripped = raw.strip()
        if not stripped:
            continue
        entries.append(json.loads(stripped))
    return entries
