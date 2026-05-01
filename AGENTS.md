# AGENTS.md — Code Covenant

This file is the authoritative instruction to any AI agent (Codex, Claude Code,
Gemini, etc.) working in this repository. Read it before making any change.

## The First Rule

Code Covenant enforces its own drafting standard on itself. If you cannot finish
a task while obeying these rules, do not finish the task. Report the blocker.

## Code Covenant Drafting Format

All new or modified Code Covenant source files must use the Code Covenant
standardized drafting format.

Every source file with executable logic must include a **file-level CPC header**
at the top of the file, immediately inside the module docstring (Python) or as
a leading block comment (TypeScript).

Every major class, public function, and discrete responsibility-bearing private
function must either:

1. have an inline CPC header immediately before the definition, or
2. be represented in `cpc_inventory.json` with a matching `module` path.

For initial implementation, prefer inline CPC headers.

A source file is not complete unless:

- its CPC headers are present,
- all required CPC fields are populated,
- the CPC `module` path is consistent with the package path,
- public functions are typed,
- tests pass,
- and `python -m code_covenant.tools.validate_cpc_format .` passes.

Do not claim completion if CPC validation fails.

## Required CPC Fields

Each CPC must include, in this order:

- `module` — dotted path, e.g. `code_covenant.contracts.model`
- `purpose` — 1–3 sentences, plain English
- `inputs` — typed list
- `outputs` — typed list
- `constraints` — hard rules optimization must not violate
- `invariants` — facts that hold before and after any call
- `side_effects` — list; use `None` if none
- `forbidden_changes` — list; rename/remove/breaking changes explicitly blocked
- `optimization_targets` — bracketed tag + description
- `risk_level` — one of: `low`, `medium`, `high`, `critical`
- `authority` — one of: `draft`, `reviewed`, `locked`
- `source_basis` — one of: `implementation_draft`, `spec_derived`, `reverse_engineered`, `human_authored`, `agent_authored`
- `language` — one of: `python`, `typescript`, `javascript`
- `cohort` — parent grouping
- `super_cohort` — top-level grouping

Use `authority: draft` unless the user explicitly says the CPC is reviewed or
locked. Use `source_basis: implementation_draft` for newly written code.

## Placeholder Ban

These strings are forbidden as CPC field values:

- `TBD`
- `TODO`
- `unknown`
- `undocumented`
- `FIXME`
- `XXX`
- `placeholder`

The validator rejects them.

## Before Reporting Completion

Run, from the repository root:

```bash
bash scripts/check.sh
```

That runs, in order:

1. `python -m code_covenant.tools.validate_cpc_format .`
2. `python -m pytest -q`
3. `python -m compileall code_covenant`

If any step fails, fix the failure. Do not summarize the task as complete.

## Scope Discipline

Phases 0–11 are complete. The current working surface includes:

- Repository scaffolding (Phase 0)
- CPC schema, parser, formatter, validator, `validate-cpc` CLI (Phase 1)
- Contractizer — AST scanning, structural draft CPC generation, inventory /
  annotate modes, AST + compile preservation (Phase 2)
- Proposal gate infrastructure — compile / test / benchmark gates, diff,
  ledger, checkpoint (Phase 3)
- `inventory` and `report` CLIs plus shared scan/aggregation library
  (Phase 4)
- Proposal optimizer core — full propose → grade → decide → record flow
  with merge / review / reject, `propose evaluate` and `propose rollback`
  CLIs (Phase 5)
- Single-target iterative runner — `ScriptedEngine` + `iterate` CLI that
  loops propose → gate with stop-on-merge, attempt cap, and timebox
  (Phase 6)
- Portfolio timebox runner — scope filter, longest-idle scheduler, engine
  adapters (`ShellEngine` with file/stdout output modes, `CodexEngine` and
  `ClaudeCodeEngine` as real thin ShellEngine wrappers, `ScriptedEngine`
  library-only), timeboxed loop, failure taxonomy (Phase 7)
- DECANTER: hook-level 0–6 classifier, zone-signal detector,
  passive-observation hook proposer, `agent_native_map.json` +
  `decanter_report.md` (Phase 9)
- Piranha Lab: sandbox-only aggressive optimisation with champion /
  challenger state, lineage analysis (best / worst / poisoned),
  `piranha_lab_report.md`, and a `--i-understand-piranha-is-destructive`
  confirmation flag on the CLI (Phase 10)
- Analytics research loop: `METRIC:` line parsing into `metric_after`,
  `prediction_summary` passthrough, noise-floor verdicts, Pareto
  frontier, run recommendation engine, and the `analytics` CLI that
  emits `engine_comparison.json`, `pareto_frontier.json`,
  `noise_floor_report.json`, and `recommended_next_run.yaml`
  (Phase 11)
- Morning brief + failure heatmap + prompt analytics (Phase 8) with the
  Analytics Layer MVP retrofit: expanded ledger fields (`run_id`,
  `iteration_id`, `parent_proposal_id`, `cpc_id`, `purpose_verb`,
  `optimization_target`, `engine`, `prompt_template`, `language`,
  `authority`, `section_size`, `result`, `rollback_checkpoint`, plus
  Phase-11 placeholders), `benchmark_history.tsv`, richer brief with
  engine comparison, hard-nut candidates, contract weaknesses, and a
  recommended next run. See [`docs/ANALYTICS_LAYER.md`](docs/ANALYTICS_LAYER.md).
- Tests for all of the above

All canonical Phases 0–11 are complete, plus the publication-gate public
demo (`examples/public_demo/click/`), real CodexEngine / ClaudeCodeEngine
wrappers, productionization, and an LLM-driven layer:

- GitHub Actions CI runs `scripts/check.sh` on every push / PR
  (`.github/workflows/check.yml`)
- PyPI publish workflow on release tag
  (`.github/workflows/publish.yml`; dormant until
  `PYPI_API_TOKEN` is configured)
- Pre-commit hook wrapper for consumers (`.pre-commit-hooks.yaml`)
- `code_covenant.logging_setup` + top-level `--verbose` / `--quiet`
- `scripts/install_smoke.sh` — ephemeral-venv `pip install -e .`
  verification across every entry point
- `code_covenant.llm` (LLMAdapter protocol + Shell / Scripted adapters)
- `code_covenant.gate.semantic` — LLM-driven constraint grader; opt-in
  via `ProposalConfig.semantic_grader`. Falls back to the literal
  grader when no LLM is supplied.
- `code_covenant.refine` + `code-covenant refine` CLI — LLM-driven CPC
  refinement, review-only output, never writes back into source
- `code_covenant.prediction` + `code_covenant.prediction_loop` —
  fully-automated prediction → attribution loop. `Predictor` protocol
  with `LLMPredictor` and `ScriptedPredictor`, pure `attribute()`
  comparison, `ProposalConfig.predictor` opt-in seam, and
  `iterate --predictor-llm-command` on the CLI. Every ledger row gets
  `prediction_summary` and `attribution_summary` populated whenever a
  predictor is supplied.

- `mypy` config (lenient-progressive) wired into `scripts/check.sh`;
  77 source files cleanly typed today.
- [`docs/TUTORIAL.md`](docs/TUTORIAL.md) — narrative end-to-end
  walkthrough against `click`, with an ASCII architecture diagram.

No deferred work remains from the canonical roadmap.

See [`docs/ROADMAP.md`](docs/ROADMAP.md) for the full status.

## Split-Brain Rule (inherited from the Arthur standard)

- Python code lives in `code_covenant/` and has `language: python`.
- TypeScript code (when it exists) lives under its own tree with
  `language: typescript`.
- No file crosses both.

## Commit Convention

Every commit message starts with the CPC module path in brackets:

```
[code_covenant.contracts.parser] Handle TypeScript JSDoc CPC blocks

- Added regex to strip JSDoc ` * ` prefix before box-content extraction.
- Preserves existing behavior for Python `# ║ ` prefix.
- All constraints PASS; validator still green.
```
