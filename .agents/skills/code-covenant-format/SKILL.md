---
name: code-covenant-format
description: Use this skill whenever writing, modifying, reviewing, or testing Code Covenant source code. Ensures all code follows the CPC drafting format and validates CPC headers before completion.
---

# Code Covenant Format Skill

You are writing Code Covenant-compliant code.

## Before editing

1. Read `AGENTS.md`.
2. Read `docs/SOURCE_OF_TRUTH.md`.
3. Read `docs/CPC_SCHEMA.md`.
4. Inspect existing CPC headers in nearby files.
5. Identify the module path, cohort, super_cohort, risk level, and authority
   for the file you are about to touch.

## When writing code

1. Add a file-level CPC header to every source file with executable logic.
   Use `templates/cpc_python_file_header.txt` or
   `templates/cpc_typescript_file_header.txt` as a starting point.
2. Add function-level CPC headers for public functions, public classes, and
   private functions that own a discrete responsibility. Use
   `templates/cpc_python_function_header.txt`.
3. All fifteen required CPC fields must be populated (see CPC_SCHEMA.md).
4. Do not use placeholder text: `TBD`, `TODO`, `unknown`, `undocumented`,
   `FIXME`, `XXX`, `placeholder`. The validator rejects them.
5. The `module` field must match the file's package path.

## When modifying existing code

1. Update CPCs if purpose, inputs, outputs, constraints, invariants, side
   effects, or forbidden changes changed.
2. Do not delete CPC headers.
3. Do not weaken constraints to make a change easier.
4. Do not modify a CPC whose `authority` is `locked` without explicit human
   approval.
5. If you cannot verify a constraint was preserved, say so in the task
   summary as `PARTIAL`.

## Before completion

Run, from the repository root:

```bash
bash scripts/check.sh
```

This runs, in order:

1. `python -m code_covenant.tools.validate_cpc_format .`
2. `python -m pytest -q`
3. `python -m compileall code_covenant`

If any step fails, fix the failure. Never claim the task is complete if
`check.sh` fails.

## Scope rule

Phase 0 / Phase 1 work covers scaffolding, the CPC schema, parser, formatter,
validator, and the `validate_cpc_format` CLI. Do **not** implement the
Contractizer, Proposal Gate, Portfolio Runner, DECANTER, or Piranha Lab in
this phase. See `docs/ROADMAP.md`.
