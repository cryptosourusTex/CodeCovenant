"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contracts.formatter              ║
# ║ purpose:      Render a CPC dict into the canonical boxed     ║
# ║               comment block for Python or TypeScript. The    ║
# ║               output is round-trippable: parsing the output  ║
# ║               produces an equivalent dict.                   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - cpc: dict of CPC fields                                  ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - A formatted multi-line string                            ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Output must parse back to an equivalent CPC dict         ║
# ║   - Must use the canonical 62-character inner width          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - All required fields always appear in the output          ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change canonical width without updating schema    ║
# ║   - Do not drop fields that are present in the input dict    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] clean, consistent output                       ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contracts                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import textwrap
from typing import Any

from code_covenant.contracts.model import LIST_FIELDS, REQUIRED_FIELDS

INNER_WIDTH = 62
LABEL_COL = 15


def _box_line(content: str, width: int = INNER_WIDTH) -> str:
    """Return a ║...║ line with content padded to width. Truncates if too long."""
    padded = content if len(content) <= width else content[:width]
    padded = padded + " " * (width - len(padded))
    return f"║{padded}║"


def _field_line(label: str, value: str) -> list[str]:
    """Render a single scalar field with wrapping across continuation lines."""
    prefix = f" {label + ':':<{LABEL_COL}}"
    remaining = INNER_WIDTH - len(prefix) - 1
    wrapped = textwrap.wrap(value, width=remaining) or [""]
    first = prefix + wrapped[0]
    first_padded = first + " " * (INNER_WIDTH - len(first) - 1)
    lines = [f"║{first_padded} ║"]
    for cont in wrapped[1:]:
        pad = " " * (len(prefix))
        cont_line = pad + cont
        cont_line = cont_line + " " * (INNER_WIDTH - len(cont_line) - 1)
        lines.append(f"║{cont_line} ║")
    return lines


def _list_header(label: str) -> str:
    prefix = f" {label + ':':<{LABEL_COL}}"
    padded = prefix + " " * (INNER_WIDTH - len(prefix) - 1)
    return f"║{padded} ║"


def _list_item(item: str) -> list[str]:
    prefix = "   - "
    remaining = INNER_WIDTH - len(prefix) - 1
    wrapped = textwrap.wrap(item, width=remaining) or [""]
    first = prefix + wrapped[0]
    first_padded = first + " " * (INNER_WIDTH - len(first) - 1)
    lines = [f"║{first_padded} ║"]
    for cont in wrapped[1:]:
        cont_prefix = " " * len(prefix)
        cont_line = cont_prefix + cont
        cont_line = cont_line + " " * (INNER_WIDTH - len(cont_line) - 1)
        lines.append(f"║{cont_line} ║")
    return lines


def _blank_line() -> str:
    return "║" + " " * INNER_WIDTH + "║"


def _render_body(cpc: dict[str, Any]) -> list[str]:
    """Render the body lines (between the top and bottom borders) for a CPC dict."""
    body: list[str] = [_box_line(" CPC: Code Purpose Contract")]
    body.append("╠" + "═" * INNER_WIDTH + "╣")
    for idx, field_name in enumerate(REQUIRED_FIELDS):
        if field_name not in cpc:
            continue
        value = cpc[field_name]
        if field_name in LIST_FIELDS:
            body.append(_list_header(field_name))
            for item in value:
                body.extend(_list_item(str(item)))
            body.append(_blank_line())
        else:
            body.extend(_field_line(field_name, str(value)))
            if field_name == "purpose":
                body.append(_blank_line())
    if body and body[-1] == _blank_line():
        body.pop()
    return body


def format_cpc_python(cpc: dict[str, Any]) -> str:
    """Render a CPC dict as a Python boxed comment block prefixed with '# '."""
    top = "╔" + "═" * INNER_WIDTH + "╗"
    bot = "╚" + "═" * INNER_WIDTH + "╝"
    body = _render_body(cpc)
    lines = [top, *body, bot]
    return "\n".join(f"# {line}" for line in lines)


def format_cpc_typescript(cpc: dict[str, Any]) -> str:
    """Render a CPC dict as a TypeScript JSDoc block."""
    top = "╔" + "═" * INNER_WIDTH + "╗"
    bot = "╚" + "═" * INNER_WIDTH + "╝"
    body = _render_body(cpc)
    lines = ["/**", f" * {top}"]
    for line in body:
        lines.append(f" * {line}")
    lines.append(f" * {bot}")
    lines.append(" */")
    return "\n".join(lines)
