# Roadmap — Code Covenant

Private build. No market pressure. Ship nothing until the tool runs on itself.

Numbering follows the canonical Phase list.

## Phase 0 — Repository Baseline (complete)

Goal: the repository obeys its own drafting rules before any logic is built.

- [x] `LICENSE` (MIT)
- [x] `pyproject.toml`
- [x] `AGENTS.md`
- [x] `.agents/skills/code-covenant-format/SKILL.md`
- [x] `docs/SOURCE_OF_TRUTH.md`
- [x] `docs/ROADMAP.md`
- [x] `docs/PUBLICATION_CRITERIA.md`
- [x] `docs/CPC_SCHEMA.md`
- [x] `templates/` (Python file, Python function, TypeScript file)
- [x] `examples/cpc_good/` and `examples/cpc_bad/`
- [x] `scripts/check.sh`
- [x] `.gitignore`, `README.md`

## Phase 1 — CPC Core (complete)

Goal: the validator exists and refuses to pass on a malformed CPC.

- [x] `code_covenant/contracts/model.py` — dataclass + enums
- [x] `code_covenant/contracts/parser.py` — extract CPCs from source
- [x] `code_covenant/contracts/formatter.py` — render CPC dict → comment block
- [x] `code_covenant/contracts/validator.py` — enforce the schema
- [x] `code_covenant/tools/validate_cpc_format.py` — CLI
- [x] `code_covenant/cli.py` — main entry point

## Phase 2 — Contractizer (complete)

Goal: point the tool at a real Python project and produce a CPC inventory.

- [x] Python AST section extractor (`contractize.analyzer`)
- [x] Decorator-safe section detection
- [x] Draft CPC generation, structural only — no LLM (`contractize.drafter`)
- [x] Inline annotation + external `cpc_inventory.json` modes
- [x] AST-equivalence + compile check (`contractize.preserve`)
- [x] `manifest.json` and `report.md` artifacts (`contractize.artifacts`)
- [x] CLI: `code-covenant contractize <path>`

## Phase 3 — Proposal Gate Infrastructure (complete)

Goal: a change is not merged unless its CPC survives.

- [x] Proposal folder + artifacts (`gate.folder`)
- [x] Before/after snapshots + unified diff (`gate.diff`)
- [x] Compile, test, and benchmark gates (`gate.gates`)
- [x] Append-only `ledger.jsonl` (`gate.ledger`)
- [x] Byte-exact checkpoint + rollback (`gate.checkpoint`)

## Phase 4 — CLI (complete)

Goal: every core workflow reachable through a `code-covenant` subcommand
with help text and a meaningful exit code.

- [x] `code-covenant contractize` (Phase 2)
- [x] `code-covenant inventory` — list file-level CPCs with filters, JSON,
      or a single-CPC dump (`tools.inventory`)
- [x] `code-covenant report` — aggregate markdown/JSON report (`tools.report`)
- [x] Shared scan + aggregation library (`code_covenant.reporting`)
- [x] Help text verified via a parametrised pytest over every tool
- [x] Nonzero exit code on bad input verified across all tools

## Phase 5 — Proposal Optimizer Core (complete)

Goal: a single proposal is evaluated against every gate, graded, and either
merged, queued for review, or rejected.

- [x] Proposal directory layout with before / after / diff / metrics /
      constraint_grade / decision / rationale (`gate.folder`)
- [x] Candidate compile gate (`gate.gates.compile_gate`)
- [x] Test command gate (`gate.gates.test_gate`)
- [x] Benchmark command gate (`gate.gates.benchmark_gate`)
- [x] Constraint grade PASS / PARTIAL / FAIL and risk grade
      (`gate.grading`)
- [x] Merge / review / reject decision recorded in `decision.json` and
      `ledger.jsonl` (`gate.pipeline`)
- [x] CLI: `code-covenant propose evaluate` and `propose rollback`
      (`tools.propose`)

## Phase 6 — Single-Target Iterative Runner (complete)

Goal: repeat proposal attempts against one file, record every attempt,
optionally stop on the first merge.

- [x] Iteration loop: propose → gate, bounded by `max_attempts` or
      `duration_s`, with optional `stop_on_merge` (`iterate.runner`)
- [x] `ScriptedEngine` — callable-backed proposer
      (`portfolio.engines.ScriptedEngine`)
- [x] Shell-command proposer via existing `ShellEngine`
- [x] Ledger is preserved across iterations (reuses `gate.ledger`)
- [x] Checkpoint + rollback via existing `gate.checkpoint` +
      `gate.pipeline.rollback_proposal`
- [x] CLI: `code-covenant iterate <target>` (`tools.iterate`)

Acceptance (met):

- Runs repeated optimization attempts against one file.
- Works with the scripted proposer (Python callable) and the
  shell-command proposer.
- `ledger.jsonl` is appended to per attempt and never truncated.
- Each attempt creates a proposal folder with `before.py`, which is the
  checkpoint used by `propose rollback`.

## Phase 7 — Portfolio Timebox Runner (complete)

Goal: run overnight on a contractized project.

- [x] Target discovery via project scan (`portfolio.inventory`)
- [x] Scope filter — module glob, cohort, super-cohort, authority,
      risk bounds (`portfolio.scope`)
- [x] Longest-idle scheduler with full-pass revisits
      (`portfolio.scheduler`)
- [x] Program briefer (`portfolio.program`)
- [x] Engine adapter contract: `ShellEngine` (real), `CodexEngine` and
      `ClaudeCodeEngine` (stubs) (`portfolio.engines`)
- [x] Timeboxed loop with `duration_s` and optional `max_attempts`
      (`portfolio.runner`)
- [x] Failure taxonomy (`portfolio.taxonomy`)
- [x] CLI: `code-covenant portfolio <source>`

## Phase 8 — Morning Brief + Analytics MVP (complete)

Goal: a readable, machine-parseable report of the overnight run, backed by
an analytics-shaped ledger.

- [x] `morning_brief.md` — totals, top wins / top failures, failure
      dimensions, engine comparison, hard-nut candidates, contract and
      test weaknesses, prompt performance, unvisited targets, and a
      recommended next run (`portfolio.brief` + `portfolio.brief_markdown`)
- [x] `failure_heatmap.json` — per-target + per-engine dimension counts
- [x] `prompt_analytics.json` — per-prompt attempts, merges, rejects,
      engine errors, average duration
- [x] `benchmark_history.tsv` — append-only TSV row per proposal that ran
      a benchmark gate (`gate.history`)
- [x] Expanded ledger entry with analytics-layer fields: `run_id`,
      `iteration_id`, `parent_proposal_id`, `cpc_id`, `purpose_verb`,
      `optimization_target` / `optimization_dimension`, `engine`,
      `prompt_template`, `language`, `authority`, `section_size`,
      `result`, `rollback_checkpoint`. Fields that require Phase 11
      (`metric_before/after/delta`, `noise_floor_verdict`,
      `pareto_verdict`, `prediction_summary`, `attribution_summary`)
      are present as null placeholders.
- [x] Lineage threading: `parent_proposal_id` is set per-target
      (portfolio) and per-attempt-chain (iterate). Lineage tree analysis
      (best-lineage, worst-lineage, poisoned-lineage) is deferred to
      Phase 11.

## Phase 11 — Analytics Research Loop (complete)

Goal: promote Code Covenant from "optimizer that tries things" to
"experimental-learning system that improves its own strategy". Full
scope captured in [`ANALYTICS_LAYER.md`](ANALYTICS_LAYER.md).

- [x] Benchmark metric capture: `METRIC: <name> <value>` lines in
      benchmark stdout are parsed and stored as `metric_after` in
      the ledger (`analytics.metrics`).
- [x] Prediction passthrough: `ProposalConfig.prediction_summary`
      is recorded in the ledger.
- [x] Noise-floor analysis with STRONG_KEEP / KEEP / MARGINAL_RETEST /
      DISCARD / INSUFFICIENT_DATA verdicts
      (`analytics.noise_floor`).
- [x] Pareto frontier computation with configurable minimize-metrics
      set (`analytics.pareto`).
- [x] Run recommendation engine emitting one of Harvest / Survey /
      Hard-Nut / Research-Only / Prompt-Tuning / Engine-Comparison
      (`analytics.recommendations`).
- [x] Lineage tree analytics delivered in Phase 10 (`piranha.lineage`)
      covers best / worst / poisoned chains; reused by the morning
      brief and the lab report.
- [x] Four artifacts written by the analytics pipeline:
      `engine_comparison.json`, `pareto_frontier.json`,
      `noise_floor_report.json`, `recommended_next_run.yaml`
      (`analytics.artifacts`).
- [x] CLI: `code-covenant analytics <ledger>` (`tools.analytics`).

Acceptance (met):

- Ledger fields `metric_after` and `prediction_summary` are populated
  at gate time when the caller supplies them; remaining analytics
  fields (`metric_before`, `metric_delta`, `noise_floor_verdict`,
  `pareto_verdict`, `attribution_summary`) are computed post-hoc by
  the analytics CLI and reflected in the four artifacts.
- Hard-nut analysis is surfaced through the recommendation engine
  (Hard-Nut run type) plus the portfolio morning brief.
- Prediction + attribution: predictions land in the ledger; full
  attribution automation is left to callers that compare prediction
  summaries to post-hoc analytics output.

## Phase 9 — DECANTER (complete)

Goal: classify agent-readiness of legacy code.

- [x] Hook-level taxonomy 0–6 (`decanter.levels`): prohibited, pure,
      observable, local_read, network_read, local_write,
      external_or_destructive
- [x] Zone-signal detector — prohibited names, prohibited imports,
      destructive method calls, SQL destructive patterns, CPC
      critical-risk flag (`decanter.zones`)
- [x] Section scanner that combines contractize-analyzer side-effect
      flags with zone signals to assign a level per section and flag
      tool-surface candidates (`decanter.scanner`)
- [x] Passive-observation hook proposer — emits a reviewable logging
      snippet only for safe levels; never proposes action hooks
      (`decanter.proposer`)
- [x] `agent_native_map.json` + `decanter_report.md`
      (`decanter.artifacts`)
- [x] CLI: `code-covenant decanter <source>` (`tools.decanter`)

Acceptance (met):

- Scans a project for agent-hook candidates.
- Produces `agent_native_map.json` with per-level counts, reasoning,
  prohibited zones, tool-surface candidates, and passive-hook
  suggestions.
- Classifies every section into levels 0–6.
- Proposes passive observation hooks only for levels 1–4.
- Never inserts any hook; all output is review-only.

## Phase 10 — Piranha Lab (complete)

Goal: sandbox-only aggressive optimization.

- [x] Sandbox materialisation with path-containment enforcement
      (`piranha.sandbox`). Refuses overlapping roots and refuses to
      touch a git repo root without `allow_repo_root=True`.
- [x] Champion / challenger state per target, persisted as
      `piranha_state.json` (`piranha.champion`)
- [x] Lineage analysis over `ledger.jsonl` via `parent_proposal_id`:
      best merge chain, worst rejection chain, poisoned lineages
      (`piranha.lineage`)
- [x] Aggressive auto-merge inside the sandbox across configurable
      `rounds` with per-round budget (`piranha.lab`)
- [x] Every merge is checkpointed via the gate's `before.py`; the
      original source is never mutated
- [x] `piranha_lab_report.md` with champion state, best/worst lineage,
      and poisoned-lineage section
- [x] CLI: `code-covenant piranha <source> --sandbox-root <path>
      --i-understand-piranha-is-destructive` (`tools.piranha`). Refuses
      to run without the confirmation flag (exit code 3).

Acceptance (met):

- Runs only in an explicit sandbox workspace; original source is
  byte-identical before and after.
- Requires the `--i-understand-piranha-is-destructive` flag.
- Runs `merge_mode="auto"` inside the sandbox only.
- Every merge lands via the gate's proposal folder (`before.py` is
  the checkpoint; `propose rollback` works per-proposal).
- Prevents host-path access via `validate_contained` and early refusal
  when `sandbox_root` overlaps `source_root`.
- Produces `piranha_lab_report.md` with champion state and best /
  worst lineage.

## Post-canonical: LLM-driven CPC refinement & semantic constraint grading (complete)

Goal: upgrade the gate's literal text-match grader and the contractizer's
structural draft CPCs from "good baseline" to "actually semantic" by
inviting an LLM into the loop. Honest about scope: the LLM is required
to be a working CLI on `$PATH`; nothing is faked.

- [x] `code_covenant.llm` — `LLMAdapter` protocol, `ShellLLMAdapter`
      (subprocess + stdin prompt), `ScriptedLLMAdapter` (Python callable
      for tests).
- [x] `code_covenant.gate.semantic` — `semantic_grade_constraints` plus
      prompt builder and JSON-with-chatter response parser. LLM failures
      degrade to PARTIAL with a rationale; the gate never crashes.
- [x] `code_covenant.gate.grading.select_grades` — dispatcher that uses
      the semantic grader when `ProposalConfig.semantic_grader` is set,
      otherwise the literal grader.
- [x] `code_covenant.gate.proposal_config` — `ProposalConfig` /
      `ProposalResult` extracted out of `pipeline.py` to keep the
      orchestration file small. `ProposalConfig.semantic_grader` is the
      opt-in seam.
- [x] `code_covenant.refine` — `refine_cpc` returns a merged CPC with
      validator issues and the LLM's raw response. Locked fields
      (module / language / authority / source_basis / cohort /
      super_cohort) are never refined; placeholder strings are stripped
      from refinement output.
- [x] `code-covenant refine` CLI — review-only output by default; never
      writes back into the source file.

Status: any caller that has a working LLM CLI on `$PATH` can opt into
semantic grading on a per-proposal basis (`ProposalConfig.semantic_grader
= ShellLLMAdapter(command_template="claude -p")`) or invoke
`code-covenant refine path/to/file.py --llm-command "claude -p"` to ask
an LLM for higher-quality CPC drafts.

## Post-canonical: Fully-automated prediction → attribution loop (complete)

Goal: close the analytics-spec §11 research loop. Engines emit a
prediction before the gate runs; the gate compares prediction to actual
outcome and writes a structured attribution alongside the proposal in
the ledger. Honest about scope: the prediction step is opt-in and the
attribution comparison is structural (no second LLM call required).

- [x] `code_covenant.prediction` — `PredictionRecord`,
      `AttributionRecord`, `Predictor` protocol, `LLMPredictor` (real
      LLM-backed), `ScriptedPredictor` (test-friendly), prompt builder,
      response parser. LLM failures yield a record with the error
      preserved; the gate never crashes.
- [x] `code_covenant.prediction_loop` — `predict_or_skip` wrapper,
      `resolve_ledger_fields` (decides what `prediction_summary` and
      `attribution_summary` should be on the ledger entry), `attribute`
      pure comparison.
- [x] `ProposalConfig.predictor` opt-in seam in
      `code_covenant.gate.proposal_config`.
- [x] `gate.pipeline` calls the predictor before grading and writes both
      `prediction_summary` and `attribution_summary` to the ledger entry
      whenever a predictor was supplied. Falls back to the existing
      `prediction_summary` passthrough when no predictor is set.
- [x] `IterationConfig.predictor` + `tools/iterate.py
      --predictor-llm-command`: full CLI path from "no predictor" to
      "every attempt's ledger row carries a prediction and an
      attribution."

Acceptance (met):

- An attempt's ledger row has `prediction_summary` and
  `attribution_summary` populated whenever a predictor is supplied.
- `attribution_summary` records whether the prediction matched, the
  predicted vs. actual decision, a delta assessment, a failure-mode
  match flag, and a one-line note.
- LLM errors degrade to a captured-error record; the gate keeps running.
- Existing `ProposalConfig.prediction_summary` passthrough still works
  when no predictor is configured.

## The Publication Gate

See [`PUBLICATION_CRITERIA.md`](PUBLICATION_CRITERIA.md). Nothing ships
publicly until every item there is checked.
