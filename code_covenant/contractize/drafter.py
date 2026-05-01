"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contractize.drafter              ║
# ║ purpose:      Produce a validator-passing draft CPC dict     ║
# ║               for a file or a single CodeSection using only  ║
# ║               static information from the analyzer. No LLM   ║
# ║               calls; later stages may refine these drafts.   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - analysis: FileAnalysis                                   ║
# ║   - section: CodeSection                                     ║
# ║   - module_prefix: str (file-derived dotted path)            ║
# ║   - super_cohort: str                                        ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - dict[str, Any] conforming to REQUIRED_FIELDS             ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Every returned dict must pass code_covenant validator    ║
# ║   - Must never emit placeholder strings (TBD, TODO, etc.)    ║
# ║   - Must derive module path deterministically                ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - authority is always 'draft'                              ║
# ║   - source_basis is always 'implementation_draft'            ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not emit placeholders                                 ║
# ║   - Do not change authority default without spec review      ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [accuracy] produce sensible defaults for common patterns ║
# ║   - [clarity] outputs readable by humans                     ║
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

from typing import Any

from code_covenant.contractize.sections import CodeSection, FileAnalysis

_VERB_TARGETS: dict[str, list[tuple[str, str]]] = {
    "retrieve": [("speed", "lower latency"), ("precision", "relevance accuracy")],
    "search": [("speed", "lower latency"), ("precision", "relevance accuracy")],
    "find": [("speed", "lower latency"), ("precision", "relevance accuracy")],
    "query": [("speed", "lower latency"), ("precision", "relevance accuracy")],
    "fetch": [("speed", "lower latency"), ("precision", "relevance accuracy")],
    "get": [("speed", "lower latency"), ("clarity", "keep interface thin")],
    "classify": [("accuracy", "correct classification"), ("robustness", "edge case handling")],
    "categorize": [("accuracy", "correct classification"), ("robustness", "edge case handling")],
    "sort": [("accuracy", "stable ordering"), ("speed", "lower latency")],
    "store": [("efficiency", "reduce overhead"), ("durability", "reliable persistence")],
    "write": [("efficiency", "reduce overhead"), ("durability", "reliable persistence")],
    "persist": [("efficiency", "reduce overhead"), ("durability", "reliable persistence")],
    "save": [("efficiency", "reduce overhead"), ("durability", "reliable persistence")],
    "route": [("speed", "lower latency"), ("accuracy", "correct dispatch")],
    "dispatch": [("speed", "lower latency"), ("accuracy", "correct dispatch")],
    "select": [("accuracy", "correct selection"), ("speed", "lower latency")],
    "render": [("responsiveness", "faster render"), ("accessibility", "WCAG compliance")],
    "display": [("responsiveness", "faster render"), ("clarity", "clear presentation")],
    "check": [("robustness", "thorough checks"), ("speed", "faster evaluation")],
    "validate": [("robustness", "thorough checks"), ("speed", "faster evaluation")],
    "enforce": [("robustness", "thorough checks"), ("clarity", "clear failure reports")],
    "verify": [("robustness", "thorough checks"), ("accuracy", "correct decisions")],
    "transform": [("accuracy", "correct output"), ("speed", "lower latency")],
    "convert": [("accuracy", "correct output"), ("speed", "lower latency")],
    "parse": [("accuracy", "correct parsing"), ("robustness", "tolerate malformed input")],
    "map": [("accuracy", "correct output"), ("clarity", "readable mapping")],
    "generate": [("accuracy", "correct generation"), ("speed", "lower latency")],
    "create": [("accuracy", "correct generation"), ("clarity", "obvious construction")],
    "build": [("accuracy", "correct build"), ("speed", "lower latency")],
    "make": [("accuracy", "correct output"), ("clarity", "obvious construction")],
    "schedule": [("throughput", "more per second"), ("efficiency", "reduce overhead")],
    "queue": [("throughput", "more per second"), ("efficiency", "reduce overhead")],
    "batch": [("throughput", "more per second"), ("efficiency", "reduce overhead")],
    "log": [("efficiency", "low overhead"), ("clarity", "queryable records")],
    "record": [("efficiency", "low overhead"), ("clarity", "queryable records")],
    "audit": [("clarity", "queryable records"), ("robustness", "complete trail")],
    "trace": [("clarity", "queryable records"), ("efficiency", "low overhead")],
    "handle": [("robustness", "thorough handling"), ("clarity", "clear branches")],
    "compute": [("speed", "lower latency"), ("accuracy", "correct result")],
    "calculate": [("speed", "lower latency"), ("accuracy", "correct result")],
    "run": [("robustness", "complete execution"), ("clarity", "predictable flow")],
}

_DEFAULT_TARGETS: list[tuple[str, str]] = [("clarity", "keep logic concise")]


def draft_file_cpc(
    analysis: FileAnalysis,
    *,
    module_prefix: str,
    super_cohort: str,
    cohort: str | None = None,
) -> dict[str, Any]:
    """Draft a file-level CPC for the module implied by module_prefix."""
    purpose = _first_sentence(analysis.file_docstring) or (
        f"Implements the {module_prefix} module."
    )
    inputs, outputs = _file_inputs_outputs(analysis)
    return {
        "module": module_prefix,
        "purpose": purpose,
        "inputs": inputs,
        "outputs": outputs,
        "constraints": ["Must preserve existing observable behavior."],
        "invariants": [
            "Public symbols remain importable from this module path.",
        ],
        "side_effects": _file_side_effects(analysis),
        "forbidden_changes": [
            "Do not rename or remove existing public symbols.",
        ],
        "optimization_targets": _format_targets(_DEFAULT_TARGETS),
        "risk_level": _file_risk_level(analysis),
        "authority": "draft",
        "source_basis": "implementation_draft",
        "language": "python",
        "cohort": cohort or _default_cohort(module_prefix),
        "super_cohort": super_cohort,
    }


def draft_cpc_for_section(
    section: CodeSection,
    *,
    module_prefix: str,
    super_cohort: str,
    cohort: str | None = None,
) -> dict[str, Any]:
    """Draft a CPC for a single top-level or class-level section."""
    full_module = _module_path_for_section(section, module_prefix)
    purpose = _first_sentence(section.docstring) or _purpose_fallback(section)
    inputs = _inputs_for_section(section)
    outputs = _outputs_for_section(section)
    constraints = _constraints_for_section(section)
    invariants = _invariants_for_section(section)
    side_effects = _side_effects_for_section(section)
    forbidden = _forbidden_changes_for_section(section)
    targets = _format_targets(_targets_for_verb(section.name))
    return {
        "module": full_module,
        "purpose": purpose,
        "inputs": inputs,
        "outputs": outputs,
        "constraints": constraints,
        "invariants": invariants,
        "side_effects": side_effects,
        "forbidden_changes": forbidden,
        "optimization_targets": targets,
        "risk_level": _section_risk_level(section),
        "authority": "draft",
        "source_basis": "implementation_draft",
        "language": "python",
        "cohort": cohort or _default_cohort(module_prefix),
        "super_cohort": super_cohort,
    }


def _module_path_for_section(section: CodeSection, module_prefix: str) -> str:
    parts: list[str] = [module_prefix]
    if section.parent_class:
        parts.append(section.parent_class)
    parts.append(section.name)
    return ".".join(p for p in parts if p)


def _first_sentence(text: str) -> str:
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped:
            return stripped.rstrip(".") + "."
    return ""


def _purpose_fallback(section: CodeSection) -> str:
    readable_kind = section.kind.replace("_", " ")
    if section.parent_class:
        return f"Implements {section.parent_class}.{section.name} ({readable_kind})."
    return f"Implements the {section.name} {readable_kind}."


def _inputs_for_section(section: CodeSection) -> list[str]:
    if section.kind == "class":
        return ["Constructor arguments per __init__."]
    if not section.params:
        return ["No parameters."]
    return [f"{p['name']}: {p['type']}" for p in section.params]


def _outputs_for_section(section: CodeSection) -> list[str]:
    if section.kind == "class":
        return [f"Instances of {section.name}."]
    return [f"Returns: {section.returns}"]


def _constraints_for_section(section: CodeSection) -> list[str]:
    result = ["Must preserve existing observable behavior."]
    for text in section.asserts:
        result.append(f"Must satisfy assertion: {text}")
    return result


def _invariants_for_section(section: CodeSection) -> list[str]:
    result = ["Signature and return annotation remain stable."]
    if not (section.has_io or section.has_network or section.has_filesystem):
        result.append("Output is a deterministic function of inputs.")
    return result


def _side_effects_for_section(section: CodeSection) -> list[str]:
    effects: list[str] = []
    if section.has_network:
        effects.append("Performs network I/O.")
    if section.has_filesystem:
        effects.append("Performs filesystem I/O.")
    if section.has_io and not section.has_network and not section.has_filesystem:
        effects.append("Performs process I/O (print, logging, or similar).")
    if not effects:
        effects.append("None")
    return effects


def _forbidden_changes_for_section(section: CodeSection) -> list[str]:
    items = ["Do not change the signature without updating callers."]
    if section.kind in ("method", "async_method"):
        items.append("Do not change inheritance or override contracts.")
    return items


def _targets_for_verb(name: str) -> list[tuple[str, str]]:
    first_token = name.lstrip("_").split("_", 1)[0].lower()
    return _VERB_TARGETS.get(first_token, _DEFAULT_TARGETS)


def _format_targets(pairs: list[tuple[str, str]]) -> list[str]:
    return [f"[{tag}] {desc}" for tag, desc in pairs]


def _section_risk_level(section: CodeSection) -> str:
    if section.has_network or section.has_filesystem:
        return "high"
    if section.has_io:
        return "medium"
    return "low"


def _file_risk_level(analysis: FileAnalysis) -> str:
    for section in analysis.sections:
        level = _section_risk_level(section)
        if level == "high":
            return "high"
    for section in analysis.sections:
        if _section_risk_level(section) == "medium":
            return "medium"
    return "low"


def _file_inputs_outputs(analysis: FileAnalysis) -> tuple[list[str], list[str]]:
    inputs: list[str] = []
    outputs: list[str] = []
    public_names = [s.name for s in analysis.sections if not s.name.startswith("_")]
    if public_names:
        outputs = [f"Public symbol: {name}" for name in public_names]
    else:
        outputs = ["No public symbols."]
    inputs = ["Imports from sibling modules."]
    return inputs, outputs


def _file_side_effects(analysis: FileAnalysis) -> list[str]:
    if any(s.has_network for s in analysis.sections):
        return ["Performs network I/O via one or more sections."]
    if any(s.has_filesystem for s in analysis.sections):
        return ["Performs filesystem I/O via one or more sections."]
    if any(s.has_io for s in analysis.sections):
        return ["Performs process I/O via one or more sections."]
    return ["None"]


def _default_cohort(module_prefix: str) -> str:
    parts = module_prefix.split(".")
    if len(parts) >= 2:
        return parts[-2]
    return parts[-1] if parts else "root"
