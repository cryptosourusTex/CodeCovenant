"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.decanter.proposer                ║
# ║ purpose:      Generate a passive-observation hook suggestion ║
# ║               (a comment + logging snippet) for candidates   ║
# ║               whose hook level permits it. Never emits code  ║
# ║               that changes behavior — these are suggestions  ║
# ║               for human review.                              ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - HookCandidate                                            ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - str snippet (or None when not applicable)                ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must return None for prohibited or unsafe levels         ║
# ║   - Must produce read-only snippets                          ║
# ║   - Must never propose action hooks                          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Suggestions reference the section by its canonical name  ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add action-hook emission without a new phase      ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] snippet is easy to review                      ║
# ║   - [robustness] never returns code that mutates state       ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       decanter                                       ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from code_covenant.decanter.levels import PASSIVE_HOOK_SAFE_LEVELS
from code_covenant.decanter.scanner import HookCandidate


def propose_passive_hook(candidate: HookCandidate) -> str | None:
    """Return a markdown snippet suggesting a passive observation hook, or None."""
    if candidate.prohibited:
        return None
    if candidate.hook_level not in PASSIVE_HOOK_SAFE_LEVELS:
        return None
    if candidate.section_kind not in ("function", "async_function", "method", "async_method"):
        return None
    is_async = candidate.section_kind.startswith("async")
    return _render_snippet(candidate, is_async=is_async)


def _render_snippet(candidate: HookCandidate, *, is_async: bool) -> str:
    qualified = candidate.section_name
    module = candidate.module
    prefix = "async " if is_async else ""
    note = (
        "# DECANTER passive-observation hook suggestion (review before "
        "inserting). Read-only; no behaviour change."
    )
    return "\n".join(
        [
            note,
            f"# Target: {module}",
            "import logging",
            f"_logger = logging.getLogger({module!r})",
            "",
            f"{prefix}def {qualified}_with_observation(*args, **kwargs):",
            f"    _logger.debug(\"{qualified} called args=%r kwargs=%r\", args, kwargs)",
            f"    result = {qualified}(*args, **kwargs)",
            f"    _logger.debug(\"{qualified} returned %r\", result)",
            "    return result",
        ]
    )
