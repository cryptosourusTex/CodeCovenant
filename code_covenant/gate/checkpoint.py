"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.checkpoint                  ║
# ║ purpose:      Byte-identical snapshot and restore for a      ║
# ║               target source file. Used by the proposal gate  ║
# ║               to guarantee rollback on any failure during    ║
# ║               test or benchmark execution.                   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - target: Path to the source file                          ║
# ║   - checkpoint_path: Path where the snapshot is stored       ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Checkpoint file written to disk                          ║
# ║   - Target file restored when restore_checkpoint is called   ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must preserve exact bytes including trailing newline     ║
# ║   - Must create parent directories for the checkpoint path   ║
# ║   - Must not swallow I/O errors silently                     ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - After restore, target equals the checkpoint byte-for-    ║
# ║     byte                                                     ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes checkpoint file                                   ║
# ║   - Overwrites target on restore                             ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not coerce encodings; always use bytes                ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [durability] byte-identical restore                      ║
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

from pathlib import Path


def save_checkpoint(target: Path, checkpoint_path: Path) -> Path:
    """Copy the target's bytes into checkpoint_path and return that path."""
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    checkpoint_path.write_bytes(target.read_bytes())
    return checkpoint_path


def restore_checkpoint(target: Path, checkpoint_path: Path) -> None:
    """Overwrite target with the bytes stored at checkpoint_path."""
    target.write_bytes(checkpoint_path.read_bytes())
