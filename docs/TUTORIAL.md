# Code Covenant — End-to-End Tutorial

This walkthrough takes you from "fresh install" to "running the full
governance + analytics loop against a real Python project." It uses
[`click`](https://github.com/pallets/click) as the target, the same
project we use for the public-codebase demo at
[`examples/public_demo/click/`](../examples/public_demo/click/).

The tutorial is linear: each section assumes the previous one has run.
Every command works against an unmodified clone of this repo. No external
LLM API key is required for sections 1–7. Sections 8 and 9 (LLM-driven
refinement and prediction) require a working LLM CLI on `$PATH` such as
`claude` or any compatible binary.

---

## Architecture map

Before the commands, here's the data flow:

```text
                                       ┌──────────────────────┐
                                       │   Source tree (.py)  │
                                       └──────────┬───────────┘
                                                  │
                       ┌──────────────────────────┼─────────────────────────┐
                       │                          │                         │
                       ▼                          ▼                         ▼
              ┌────────────────┐         ┌─────────────────┐        ┌────────────────┐
              │  contractize   │         │   inventory     │        │    report      │
              │ (drafts CPCs)  │         │  (table/JSON)   │        │ (cohort/risk   │
              └────────┬───────┘         └─────────────────┘        │  aggregates)   │
                       │                                            └────────────────┘
                       ▼
              ┌────────────────┐
              │   CPCs in      │
              │   source       │◄──────┐
              └────────┬───────┘       │
                       │               │
                       ▼               │
              ┌────────────────┐       │      ┌─────────────────────┐
              │  validate-cpc  │       │      │       refine        │
              └────────────────┘       │      │  (LLM rewrites      │
                                       │      │   editable fields)  │
                                       │      └──────────┬──────────┘
                                       │                 │
                                       └────────┐        │
                                                ▼        ▼
                                       ┌────────────────────────┐
                                       │   gate.evaluate        │
                                       │   ┌──────────────────┐ │
                                       │   │  compile gate    │ │
                                       │   │  test gate       │ │
                                       │   │  benchmark gate  │ │
                                       │   │  semantic grader │ │
                                       │   │     (opt-in LLM) │ │
                                       │   │  predictor       │ │
                                       │   │     (opt-in LLM) │ │
                                       │   │  attribute()     │ │
                                       │   └──────────────────┘ │
                                       └────────┬───────────────┘
                                                │
                                                ▼
                                       ┌────────────────┐
                                       │  proposal      │
                                       │  folder +      │
                                       │  ledger.jsonl  │
                                       └───┬────────┬───┘
                                           │        │
                          ┌────────────────┘        └──────────────┐
                          ▼                                        ▼
                ┌──────────────────┐                     ┌──────────────────┐
                │    iterate       │                     │    analytics     │
                │  (one target,    │                     │ (engine_compare  │
                │   N attempts)    │                     │  pareto, noise,  │
                └────────┬─────────┘                     │  next_run.yaml)  │
                         │                               └──────────────────┘
                         ▼
                ┌──────────────────┐                     ┌──────────────────┐
                │    portfolio     │────────────────────►│   morning_brief  │
                │  (many targets,  │                     │   failure_heatmap│
                │   timeboxed)     │                     │   prompt_analyt. │
                └────────┬─────────┘                     └──────────────────┘
                         │
                         ▼
                ┌──────────────────┐                     ┌──────────────────┐
                │     piranha      │                     │    decanter      │
                │ (sandbox-only,   │                     │   (hook level    │
                │  champion state, │                     │    0–6, agent    │
                │  best lineage)   │                     │    native map)   │
                └──────────────────┘                     └──────────────────┘
```

Every box is a CLI command. The arrows are file inputs/outputs.

---

## 0. Install

```bash
git clone <code-covenant repo>
cd code-covenant
pip install -e ".[dev]"
bash scripts/install_smoke.sh   # verifies all 12 entry points resolve
```

Run the gate once to confirm the tree is healthy:

```bash
bash scripts/check.sh
```

You should see CPC validator green, pytest 371 passed, compileall
silent, mypy clean.

---

## 1. Pick a target

We'll run against an installed copy of `click`. Copy it into a working
directory so we never modify the package itself:

```bash
mkdir -p /tmp/cc-tutorial
cp -r "$(python -c 'import click, pathlib; print(pathlib.Path(click.__file__).parent)')" \
      /tmp/cc-tutorial/click
rm -rf /tmp/cc-tutorial/click/__pycache__
```

---

## 2. Inventory and report

Both commands work even on a project that has zero CPCs — they tell you
what isn't covered.

```bash
code-covenant inventory /tmp/cc-tutorial/click
code-covenant report /tmp/cc-tutorial/click \
    --title "click — pre-contractize"
```

Expected: `inventory` says "(no targets)" because click has no CPCs;
`report` lists all 17 files under "Files without a CPC".

---

## 3. Contractize

Generate draft CPCs for every file, function, class, and method, and
write an annotated copy of the tree:

```bash
code-covenant contractize /tmp/cc-tutorial/click \
    --output /tmp/cc-tutorial/contractize \
    --mode annotate \
    --super-cohort click_suite
```

Outputs:

- `/tmp/cc-tutorial/contractize/cpc_inventory.json` — every CPC as JSON.
- `/tmp/cc-tutorial/contractize/manifest.json` — per-file metadata,
  including `ast_preserved` (always true; the annotator refuses to
  write a file whose AST changes) and `compile_ok`.
- `/tmp/cc-tutorial/contractize/report.md` — per-file report.
- `/tmp/cc-tutorial/contractize/annotated/...` — the annotated source
  tree.

Re-run inventory/report against the annotated tree:

```bash
ANNOT=/tmp/cc-tutorial/contractize/annotated
code-covenant inventory "$ANNOT"
code-covenant report "$ANNOT" --title "click — annotated"
```

Now every file has a CPC. The report aggregates cohort, risk, and
authority distributions.

---

## 4. Validate

```bash
code-covenant validate-cpc "$ANNOT"
```

Every annotated file should pass. The validator enforces the 15-field
schema, allowed enum values for `authority`, `risk_level`, `language`,
`source_basis`, and rejects placeholder strings (`TBD`, `TODO`, etc.).

---

## 5. DECANTER — agent-readiness

```bash
code-covenant decanter "$ANNOT" \
    --output /tmp/cc-tutorial/decanter
```

Emits:

- `agent_native_map.json` — every section classified into hook level
  0–6 (prohibited / pure / observable / local_read / network_read /
  local_write / external_or_destructive), plus tool-surface candidates
  and prohibited-zone reasons.
- `decanter_report.md` — human-readable summary.

For click 8.3.1 you should see ~499 pure functions, ~21 observable,
1 prohibited zone, and ~79 tool-surface candidates.

---

## 6. Run the proposal gate on one change

Stage a tiny change to demonstrate the gate. We'll target `click`'s
`globals.py`, since it's small.

```bash
TARGET="$ANNOT/globals.py"
AFTER="/tmp/cc-tutorial/after.py"
sed 's/_local = LocalStack/# Code Covenant tutorial change marker\n_local = LocalStack/' \
    "$TARGET" > "$AFTER"

code-covenant propose evaluate "$TARGET" \
    --after "$AFTER" \
    --proposals-dir /tmp/cc-tutorial/proposals \
    --ledger /tmp/cc-tutorial/ledger.jsonl \
    --merge-mode review
```

Outputs (under `proposals/<module>/<timestamp>/`):

- `before.py`, `after.py`, `diff.patch` — the change itself.
- `metrics.json` — compile/test/benchmark gate results.
- `constraint_grade.json` — per-constraint PASS/PARTIAL/FAIL.
- `decision.json` — merge / review / reject + reason.
- `rationale.md` — caller's rationale (empty by default).

The ledger entry records the analytics fields: `run_id`, `iteration_id`,
`engine`, `prompt_template`, `purpose_verb`, `optimization_dimension`,
`risk_level`, `authority`, `result`, plus null placeholders for
`metric_after`, `metric_before`, `metric_delta`, `noise_floor_verdict`,
`pareto_verdict`, `prediction_summary`, `attribution_summary` until the
LLM-driven layers fill them in.

To roll back a merged change later:

```bash
code-covenant propose rollback <module> <proposal_id> path/to/target.py \
    --proposals-dir /tmp/cc-tutorial/proposals
```

---

## 7. Iterate on one target

`iterate` runs the gate in a loop with a pluggable engine. Use a
scripted optimizer for the tutorial — replace `value * 2` with
`value + value` in any function body it sees:

```bash
cat > /tmp/cc-tutorial/optimizer.py <<'PYEOF'
import argparse, pathlib
p = argparse.ArgumentParser()
p.add_argument('--before', required=True)
p.add_argument('--after', required=True)
a = p.parse_args()
src = pathlib.Path(a.before).read_text()
src = src.replace('value * 2', 'value + value')
pathlib.Path(a.after).write_text(src)
PYEOF

code-covenant iterate /tmp/cc-tutorial/click/_textwrap.py \
    --engine shell \
    --engine-command "$(which python3) /tmp/cc-tutorial/optimizer.py --before {before} --after {after}" \
    --proposals-dir /tmp/cc-tutorial/proposals \
    --ledger /tmp/cc-tutorial/ledger.jsonl \
    --max-attempts 3 \
    --merge-mode auto
```

Each attempt goes through the full gate. Decisions are written to the
shared `ledger.jsonl`, and any merge produces a fresh proposal folder.
Use `--no-stop-on-merge` to keep iterating after a successful merge.

---

## 8. (Optional) LLM-driven CPC refinement

If you have `claude` (Anthropic Claude Code CLI) on your `$PATH`:

```bash
code-covenant refine "$ANNOT/globals.py" \
    --llm-command "claude -p" \
    --output /tmp/cc-tutorial/globals_refined.json
```

The LLM receives the draft CPC plus the source and returns a JSON object
of just the editable fields it wants to change. Locked fields (module,
language, authority, source_basis, cohort, super_cohort) are never
touched. Output is review-only — `refine` never writes back.

Use `--changes-only` to print only the proposed diff.

---

## 9. (Optional) Prediction → attribution loop

With both an engine and a predictor LLM:

```bash
code-covenant iterate /tmp/cc-tutorial/click/_textwrap.py \
    --engine shell \
    --engine-command "$(which python3) /tmp/cc-tutorial/optimizer.py --before {before} --after {after}" \
    --predictor-llm-command "claude -p" \
    --proposals-dir /tmp/cc-tutorial/proposals \
    --ledger /tmp/cc-tutorial/ledger.jsonl \
    --max-attempts 3 \
    --merge-mode auto
```

Before each attempt the predictor LLM forecasts the gate outcome
(decision, expected delta, expected failure mode, rationale). After the
gate runs, `attribute()` compares the forecast to actuals. Both fields
are written to the ledger:

```json
"prediction_summary": {
  "expected_decision": "merge",
  "rationale": "...",
  ...
},
"attribution_summary": {
  "prediction_was_correct": true,
  "predicted_decision": "merge",
  "actual_decision": "merge",
  "delta_assessment": "no_data",
  "notes": "decision matched (merge)"
}
```

LLM errors degrade to a captured-error record — the gate keeps running.

---

## 10. Portfolio run

For multi-target governance, `portfolio` walks the contractized tree,
picks the longest-idle target, hands it to the engine, gates the
proposal, classifies failures, and revisits in a longest-idle order
once every target has been attempted at least once.

```bash
code-covenant portfolio "$ANNOT" \
    --output /tmp/cc-tutorial/portfolio_out \
    --engine shell \
    --engine-command "$(which python3) /tmp/cc-tutorial/optimizer.py --before {before} --after {after}" \
    --duration 30 \
    --max-attempts 6 \
    --merge-mode review \
    --max-risk medium
```

Artifacts:

- `morning_brief.md` — wins, failures, dimensions, engine comparison,
  hard-nut candidates, contract weaknesses, prompt performance,
  not-visited targets, recommended next run.
- `failure_heatmap.json` — per-target + per-engine dimension counts.
- `prompt_analytics.json` — per-prompt attempts/merges/rejects/errors
  + average duration.

---

## 11. Analytics over the ledger

After any number of `propose`, `iterate`, or `portfolio` runs:

```bash
code-covenant analytics /tmp/cc-tutorial/ledger.jsonl \
    --output /tmp/cc-tutorial/analytics_out \
    --minimize latency_ms
```

Writes:

- `engine_comparison.json` — per-engine attempts / merges / rejects /
  engine-error rate.
- `pareto_frontier.json` — frontier across `metric_after` keys.
  **Note:** the frontier considers merged proposals only. Review-mode runs
  produce an empty frontier — that's by design. To populate the frontier,
  run at least one proposal under `--merge-mode auto` (or in a Piranha
  sandbox) so a merge with `metric_after` lands in the ledger.
- `noise_floor_report.json` — STRONG_KEEP / KEEP / MARGINAL_RETEST /
  DISCARD / INSUFFICIENT_DATA verdicts per metric.
- `recommended_next_run.yaml` — Harvest / Survey / Hard-Nut /
  Research-Only / Prompt-Tuning / Engine-Comparison.

---

## 12. (Optional) Piranha Lab — sandbox-only aggressive optimization

Piranha materializes a fresh copy of your source under a sandbox root,
then runs `merge_mode="auto"` portfolio rounds inside it. The original
source is byte-identical before and after. The CLI **refuses** to run
without the explicit safety flag or an immutable behavior oracle. Put the
oracle in the source tree so the confined evaluator can read it; files without
a CPC are not mutation targets. This small tutorial oracle imports the sandbox
copy of `click`, rather than the installed package:

```bash
cat > "$ANNOT/piranha_oracle.py" <<'PYEOF'
import importlib.util
import pathlib
import sys

root = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location(
    "click", root / "__init__.py", submodule_search_locations=[str(root)]
)
assert spec is not None and spec.loader is not None
click = importlib.util.module_from_spec(spec)
sys.modules["click"] = click
spec.loader.exec_module(click)
assert click.unstyle(click.style("ok", fg="red")) == "ok"
PYEOF
```

```bash
code-covenant piranha "$ANNOT" \
    --sandbox-root /tmp/cc-piranha-sandbox \
    --i-understand-piranha-is-destructive \
    --engine shell \
    --engine-command "$(which python3) /tmp/cc-tutorial/optimizer.py --before {before} --after {after}" \
    --test-command "$(which python3) piranha_oracle.py" \
    --rounds 2 \
    --duration 30 \
    --max-attempts-per-round 3
```

Use your complete project test suite for a real campaign. Receipt-backed tests
must be an explicit Python command (`python file.py`, `python -m module`, or
`python -m pytest`), not a shell wrapper.

Outputs (all inside `--sandbox-root`):

- `piranha_lab_report.md` — champion state, best lineage, worst lineage,
  poisoned lineages, per-target chain counts.
- `piranha_state.json` — champion / challenger state, persisted.
- `proposals/`, `ledger.jsonl`, `engine_workdirs/` — full run state.

---

## 13. Overnight orchestrator (sandbox + ratchet)

`code-covenant overnight` chains everything above into one command:
materialise a sandbox, contractize + analyse it, then run portfolio
passes under the improvement-aware merge gate until a deadline.

```bash
# Scripted-engine smoke test (no LLM, ~20 seconds):
code-covenant overnight /path/to/repo \
    --sandbox-root /tmp/cc-overnight \
    --i-understand-overnight-modifies-its-sandbox \
    --duration +20s \
    --engine shell \
    --engine-command "python3 examples/optimizers/whitespace_strip.py \
                        --before {before} --after {after}" \
    --benchmark-command "python3 examples/bench/bench_jinja2.py" \
    --max-attempts 6 \
    --minimize render_us
```

The CLI accepts either `--until 05:00` (wall-clock; rolls to tomorrow if
already past) or `--duration +6h` / `+45m` / `+30s`. Source repo is
**byte-identical** before and after; everything lands inside
`--sandbox-root`.

### Using a local LLM (Ollama) as the engine

If `ollama` is on `$PATH` and you have a model pulled (`ollama pull
llama3.2`), wire it in via the adapter at
[`examples/engines/ollama_engine.py`](../examples/engines/ollama_engine.py):

```bash
code-covenant overnight /path/to/repo \
    --sandbox-root /tmp/cc-overnight \
    --i-understand-overnight-modifies-its-sandbox \
    --until 05:00 \
    --engine shell \
    --engine-command "python3 examples/engines/ollama_engine.py \
                        --model llama3.2:latest \
                        --before {before} --after {after} \
                        --program {program}" \
    --benchmark-command "CC_SANDBOX_SRC=/tmp/cc-overnight/src \
                          python3 examples/bench/bench_jinja2.py" \
    --predictor-llm-command "ollama run llama3.2:latest" \
    --require-improvement \
    --minimize render_us \
    --max-attempts 200
```

Two practical notes:

1. **Local LLM costs nothing** but a local 1-3B parameter model produces
   a much wider variance in code-quality than a frontier model. Expect
   plenty of compile-fail and constraint-FAIL rejections. The ratchet
   filters those out cleanly.
2. **The benchmark must use the sandboxed source.** The
   `examples/bench/bench_jinja2.py` script reads `CC_SANDBOX_SRC` and
   prepends it to `sys.path` before importing — see the file for the
   pattern.

When the run ends (or you ^C it), `<sandbox>/overnight_summary.md` has
the digest and `<sandbox>/analytics/recommended_next_run.yaml` tells you
what to schedule next.

---

## What's next

You now have CPCs on the project, a ledger of every gated change, four
analytics artifacts, an agent-readiness map, and (optionally) an LLM
loop for prediction and refinement. The pieces compose:

- Use the analytics' `recommended_next_run.yaml` to schedule the next
  `portfolio` pass.
- Use DECANTER's `tool_surface_candidates` list to pick functions worth
  exposing as agent tools.
- Use Piranha's `best_lineage` to find the optimization paths that
  actually compounded.

Everything writes append-only artifacts. Nothing modifies your source
unless you explicitly opted into `merge_mode="auto"`. If a change does
land and you want to undo it, `propose rollback` restores the exact
bytes from the proposal's `before.py`.
