# Code Covenant — Analytics Layer

**Version:** 0.1-draft  
**Status:** Standalone subsystem specification  
**License:** MIT  
**Purpose:** Define the analytics, telemetry, experimental memory, and reporting layer that allows Code Covenant to learn from optimization attempts across a codebase over time.

---

## 1. Purpose

The Analytics Layer exists to ensure that Code Covenant does not merely optimize code opportunistically, but accumulates structured knowledge about:

- which kinds of code are easy to optimize,
- which kinds of code repeatedly fail under optimization,
- which goals are realistic for which code sections,
- which engines and prompts work best for different classes of code,
- which sections need stronger contracts, tests, or benchmarks before optimization,
- and which follow-up run strategy should be used next.

The Analytics Layer converts every optimization attempt into reusable evidence.

---

## 2. Core Thesis

Code Covenant should not treat failed optimization attempts as waste.

Every proposal attempt should produce information about:

- the target section,
- the optimization objective,
- the engine used,
- the prompt strategy used,
- the optimization dimension attempted,
- the measured result,
- the reason for failure or success,
- and what the system should do differently next time.

The system therefore becomes not only a code optimizer, but an experimental-learning system.

---

## 3. Main Functions of the Analytics Layer

The Analytics Layer performs seven high-level functions:

1. **Portfolio analytics** — track optimization behavior across an entire CPC-governed scope.
2. **Failure analytics** — classify and cluster failed proposals.
3. **Lineage analytics** — compare proposal branches and descendant proposals.
4. **Prompt analytics** — learn which prompt templates work for which code classes.
5. **Engine analytics** — compare Codex, Claude Code, local models, scripted proposers, and future engines.
6. **Run recommendation analytics** — recommend the next run type, scope, and target cluster.
7. **Research-loop analytics** — compare predictions to actual outcomes and improve experimental policy over time.

---

## 4. Portfolio Analytics

Once a codebase has been annotation-refactored into CPCs, the optimizer should treat it as a portfolio of optimization targets.

The Analytics Layer must support analysis across:

- all CPCs in scope,
- all CPCs touched in a run,
- all CPCs skipped,
- all CPCs repeatedly failed,
- all CPCs successfully improved,
- and all CPCs not yet ready for autonomous optimization.

Portfolio analytics should answer:

- Which CPCs were touched?
- Which CPCs produced accepted improvements?
- Which CPCs repeatedly failed?
- Which CPCs appear exhausted?
- Which CPCs should be revisited?
- Which CPCs should be escalated into hard-nut analysis?

---

## 5. Failure Analytics

The system must classify failure as structured data, not narrative text.

### 5.1 Failure Taxonomy

Minimum normalized failure types:

- `compile_failed`
- `syntax_failed`
- `test_failed`
- `behavior_drift`
- `benchmark_regression`
- `no_measurable_improvement`
- `constraint_violation`
- `signature_changed`
- `forbidden_file_modified`
- `test_modified_without_permission`
- `cpc_removed_or_corrupted`
- `timeout`
- `engine_failed`
- `non_deterministic_result`
- `human_review_required`
- `noise_floor_failure`
- `pareto_regression`
- `poisoned_lineage`

### 5.2 Failure Correlation

Failures must be correlated against:

- CPC purpose verb,
- optimization target,
- optimization dimension,
- engine,
- prompt template,
- language,
- runtime boundary,
- side-effect profile,
- section size,
- risk level,
- authority level,
- and test coverage confidence.

The system should be able to answer:

- Which kinds of code sections fail under which optimization goals?
- Which failure types dominate for specific code purposes?
- Which engines are more fragile in particular categories?
- Which prompts produce repeated behavior drift?

---

## 6. Lineage Analytics

Every proposal lineage should be tracked as a tree, not just as flat attempts.

Example:

```text
P0017
├── P0017.1
├── P0017.2
│   ├── P0017.2.1
│   └── P0017.2.2
└── P0017.3
```

The Analytics Layer should identify:

- best lineage,
- worst lineage,
- most destructive lineage,
- most productive lineage,
- shallow winners,
- deep-branch winners,
- poisoned lineages,
- and lineages that reveal a viable pathway after multiple failed descendants.

The best lineage shows the easiest optimization path.
The worst lineage shows where assumptions fail.

---

## 7. Best-Lineage Analytics

Best-lineage reporting should identify:

- which section improved,
- how many generations it took,
- which engine produced the winning step,
- which prompt template was involved,
- which optimization dimension succeeded,
- and what the net benchmark or quality gain was.

This reveals the easiest optimization pathways across the codebase.

These pathways should be used by Harvest Mode.

---

## 8. Hard-Nut Analytics

Hard-Nut Analytics exists to focus on the places where optimization repeatedly fails.

The system should maintain distinct classes:

- **most dangerous** — inherently risky code sections,
- **most destructive** — sections whose optimization attempts frequently break behavior,
- **most resistant** — sections that rarely break but show no measurable improvement,
- **most under-specified** — sections whose CPCs or test oracles are too weak to support reliable optimization.

The Analytics Layer must support narrowing future runs to any of these classes.

Example hard-nut targeting questions:

- Which validation functions repeatedly suffer behavior drift under speed optimization?
- Which persistence functions remain resistant to efficiency attempts?
- Which routing functions break determinism when refactored for clarity?

This data should support concentrated follow-up runs with hundreds or thousands of attempts where necessary.

---

## 9. Prompt Analytics

The system must track prompt-template performance as a first-class analytical object.

Each prompt template should record:

- attempts,
- accepted proposals,
- rejected proposals,
- review-queue proposals,
- dominant failure modes,
- most successful CPC classes,
- least successful CPC classes,
- engine pairings,
- and recommended revisions.

Example questions:

- Which prompt works best for `transform + speed` sections?
- Which prompt repeatedly fails on `validate + robustness` sections?
- Which prompts cause signature drift in routing code?

Prompt analytics should be used to derive improved future prompts.

---

## 10. Engine Analytics

The system should compare engines as workers, not as identities.

Track engine performance by:

- acceptance rate,
- review-queue rate,
- compile-failure rate,
- test-failure rate,
- benchmark-regression rate,
- no-improvement rate,
- mean benchmark gain on accepted proposals,
- mean lineage depth for winning proposals,
- and dominant failure modes.

Applicable engines include:

- Codex CLI,
- Claude Code CLI,
- local Llama / Ollama,
- scripted proposers,
- future custom agents.

The Analytics Layer should answer:

- Which engine is best for conservative local improvements?
- Which engine is best for multi-file refactors?
- Which engine is best for hard-nut exploration?
- Which engine is cheapest but still useful?

---

## 11. Research-Loop Analytics

The Analytics Layer must support prediction and attribution.

### 11.1 Prediction

Before a serious proposal, the system should record:

- expected improvement,
- expected risk,
- expected failure mode,
- and the rationale for why the proposal should help.

### 11.2 Attribution

After the result, the system should record:

- what actually happened,
- whether the prediction was right,
- what assumption failed,
- what invariant was violated,
- and what strategy should change next time.

This allows the system to improve its experimental policy, not just its code edits.

---

## 12. Noise-Floor Analytics

Small metric changes may be noise.

The Analytics Layer must track:

- benchmark variance,
- repeatability,
- minimum reliable delta,
- and confidence in the claimed win.

Possible verdicts:

- `STRONG_KEEP`
- `KEEP`
- `MARGINAL_RETEST`
- `REVIEW_QUEUE`
- `DISCARD`
- `CRASH`
- `POISONED_LINEAGE`

This prevents the system from treating tiny random movement as meaningful progress.

---

## 13. Pareto Analytics

A proposal should not be judged on one metric alone.

The Analytics Layer must compare:

### Primary metrics

- speed,
- throughput,
- latency,
- correctness,
- responsiveness,
- memory,
- accuracy.

### Secondary metrics

- complexity,
- line count,
- dependency count,
- risk score,
- maintainability,
- testability,
- agent-native readiness,
- rollback safety.

This enables Pareto-style reporting:

- improvement with lower complexity,
- improvement with unacceptable risk,
- simplification with no performance loss,
- speed win that is not worth added fragility.

---

## 14. Timeboxed Run Analytics

Runs should be analyzed as timeboxed searches rather than only fixed-count loops.

The Analytics Layer must support:

- total runtime,
- CPCs in scope,
- CPCs touched,
- full passes completed,
- revisits after full pass,
- branch depth over time,
- accepted proposals per hour,
- failure rates over time,
- and improvement stagnation detection.

The system should answer:

- Did the optimizer improve over the course of the run?
- Did it stall?
- Did later passes perform better than earlier passes?
- Which CPCs deserve revisits after first-pass coverage?

---

## 15. Revisit Analytics

If a run touches every CPC in scope and time remains, it should recycle through the portfolio.

The Analytics Layer should determine revisit priority based on:

- prior near-miss proposals,
- low-risk high-potential sections,
- recent dependency improvements,
- repeated but non-destructive failures,
- changes in prompt strategy,
- changes in engine selection,
- and stale-but-promising targets.

This allows later passes to be smarter than first-pass exploration.

---

## 16. Run Recommendation Analytics

Every major run should end with a recommendation for the next run.

Possible next-run recommendations:

- **Harvest Run** — follow the best lineages and exploit easy wins.
- **Survey Run** — broaden coverage across untouched or lightly touched CPCs.
- **Hard-Nut Run** — focus on destructive, resistant, or dangerous targets.
- **Research-Only Run** — gather data without merging changes.
- **Prompt-Tuning Run** — compare prompt strategies for a narrow CPC class.
- **Engine-Comparison Run** — compare Codex, Claude Code, and local models on the same CPC class.

The recommendation should be evidence-based.

---

## 17. Morning Brief

The Morning Brief is the primary human-facing analytics document.

At minimum it should report:

- duration,
- scope,
- CPCs in scope,
- CPCs touched,
- full passes completed,
- proposal attempts,
- accepted merges,
- rejected proposals,
- review queue size,
- reverted merges,
- best lineage,
- worst lineage,
- failure heatmap,
- engine comparison,
- prompt-template performance,
- hard-nut candidates,
- contract weaknesses,
- test weaknesses,
- and recommended next run.

This is the approval ledger in the morning during early-stage operation.

---

## 18. Required Artifacts

A mature analytics-enabled run should produce:

```text
ledger.jsonl
benchmark_history.tsv
failure_heatmap.json
prompt_analytics.json
engine_comparison.json
pareto_frontier.json
noise_floor_report.json
morning_brief.md
recommended_next_run.yaml
accepted/
rejected/
review_queue/
proposals/
lineages/
```

---

## 19. Minimum Ledger Fields

Each ledger row should include at minimum:

- `run_id`
- `iteration_id`
- `proposal_id`
- `parent_proposal_id`
- `cpc_id`
- `file`
- `language`
- `purpose_verb`
- `optimization_target`
- `optimization_dimension`
- `engine`
- `prompt_template`
- `risk_level`
- `authority`
- `section_size`
- `prediction_summary`
- `result`
- `failure_reason`
- `constraint_grade`
- `metric_before`
- `metric_after`
- `metric_delta`
- `noise_floor_verdict`
- `pareto_verdict`
- `tests_passed`
- `compile_passed`
- `merged`
- `rollback_checkpoint`
- `attribution_summary`

---

## 20. Strategic Role

The Analytics Layer is what turns Code Covenant from a one-off refactor tool into a learning system.

Without analytics, the optimizer can only try things.

With analytics, the system can:

- identify where optimization is easy,
- identify where it is dangerous,
- discover where CPCs are weak,
- discover where tests are insufficient,
- improve prompts,
- improve engine allocation,
- improve scheduling strategy,
- and intelligently choose the next run.

---

## 21. Final Principle

The Analytics Layer should preserve the following rule:

```text
Every proposal attempt is either:
- an accepted improvement,
- a rejected mistake,
- a warning about weak contracts or weak tests,
- or evidence that improves future optimization strategy.
```

Nothing should be wasted.

