# CPC Schema

The Code Purpose Contract is a structured comment block at the top of a file
or immediately before a function/class definition. It is simultaneously
human-readable prose and a machine-parseable record.

## Visual Format (Python)

```python
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                  ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contracts.model                  ║
# ║ purpose:      Define the canonical Code Purpose Contract     ║
# ║               data model used by the contractizer, gates,    ║
# ║               and reporting subsystems.                      ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - raw contract fields from source annotations              ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - CPC instances                                            ║
# ║   - serialized CPC dictionaries                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must preserve required CPC field names                   ║
# ║   - Must reject missing required fields                      ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every CPC has a stable module path                       ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not rename required fields without migration          ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] maintain simple, auditable schema logic        ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: implementation_draft                           ║
# ║ language:     python                                         ║
# ║ cohort:       contracts                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
```

## Visual Format (TypeScript)

```typescript
/**
 * ╔══════════════════════════════════════════════════════════════╗
 * ║ CPC: Code Purpose Contract                                  ║
 * ╠══════════════════════════════════════════════════════════════╣
 * ║ module:       ui.inspector.memory_view                       ║
 * ║ ... (same fields) ...                                        ║
 * ╚══════════════════════════════════════════════════════════════╝
 */
```

## Parsing Rules

A CPC block begins with a line containing `╔` and `═` and ends with a line
containing `╚` and `═`. A divider `╠══...╣` is allowed and ignored.

Each content line is of the form:

```
<comment prefix> ║ <content> ║
```

Where `<comment prefix>` is `#`, `# `, ` * `, `*`, or empty (for indented
Python function-level CPCs embedded in a docstring). Content lines fall into
three categories:

1. **Field line** — `field_name: value`
2. **List item** — `  - item text` (indented, starts with `- `)
3. **Continuation** — plain text under a previous field, wrapped for width
4. **Blank** — whitespace only; ends any continuation

List fields (always rendered as list items):

- `inputs`
- `outputs`
- `constraints`
- `invariants`
- `side_effects`
- `forbidden_changes`
- `optimization_targets`

Scalar fields:

- `module`
- `purpose` (can wrap across continuation lines)
- `risk_level`
- `authority`
- `source_basis`
- `language`
- `cohort`
- `super_cohort`

## Required Fields

All fifteen fields listed above are required. Missing any field is a
validator failure.

## Enum Values

| Field         | Allowed values                                                                                        |
|---------------|-------------------------------------------------------------------------------------------------------|
| `authority`   | `draft`, `reviewed`, `locked`                                                                         |
| `source_basis`| `implementation_draft`, `spec_derived`, `reverse_engineered`, `human_authored`, `agent_authored`      |
| `risk_level`  | `low`, `medium`, `high`, `critical`                                                                   |
| `language`    | `python`, `typescript`, `javascript`                                                                  |

## Forbidden Placeholder Values

The validator rejects these as scalar field values and as list-item contents:

`TBD`, `TODO`, `unknown`, `undocumented`, `FIXME`, `XXX`, `placeholder`

The literal string `None` is only allowed as the sole entry of `side_effects`
(meaning "no side effects"). Anywhere else it is a placeholder violation.

## Optimization Target Format

Each entry is `[tag] description`. The tag is a bracketed lowercase adjective.
The validator does not enforce a closed tag vocabulary at this stage; it only
enforces that the `[...]` prefix is present.

Common tags (from the Arthur standard): `speed`, `precision`, `efficiency`,
`clarity`, `responsiveness`, `throughput`, `accuracy`, `robustness`,
`durability`, `accessibility`.

## Module Path Consistency

The `module` value must start with the package path of the containing file,
with `/` replaced by `.` and the `.py` extension stripped. For example, a CPC
in `code_covenant/contracts/model.py` must have `module` starting with
`code_covenant.contracts.model`. Function-level CPCs append the function name:
`code_covenant.contracts.model.Cpc`.

## Width

The canonical inner width of the box (between the `║` borders, excluding
them) is 62 characters. The formatter produces this width. The parser does
**not** enforce width — any width that parses is accepted.
