"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       conftest                                       ║
# ║ purpose:      Pytest root conftest. Ensures the code_covenant║
# ║               package is importable without requiring the    ║
# ║               repo to be installed as a package.             ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - sys.path modification at test collection time            ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not duplicate sys.path entries                      ║
# ║   - Must not import anything from code_covenant              ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - The repo root is on sys.path when tests run              ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Modifies sys.path                                        ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add runtime imports beyond pathlib and sys        ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep this tiny                                 ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       test_harness                                   ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
