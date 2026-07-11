# Publication Criteria — Code Covenant

This document is the gate this project set for itself before going public.
Every item below has been verified against a live run, not just read from
source. See **Status** for the evidence behind each checkmark.

## The Gate

Code Covenant may be open-sourced when:

- [x] It has a valid MIT license.
- [x] Its own source files pass CPC validation (`validate_cpc_format .`).
  Verified: `88 file(s): 88 ok, 0 failing`.
- [x] Its own test suite passes.
  Verified: `424 passed` (`python -m pytest -q`); `mypy code_covenant` clean
  across 82 source files.
- [x] It can contractize a real Python project (Stage 2 complete).
  Demo: [`examples/public_demo/click/`](../examples/public_demo/click/).
- [x] It can annotate without changing behavior (AST-equivalence check passes).
  Verified by `tests/test_contractize_injector.py` and by the click demo
  (all 17 annotated files AST-preserved).
- [x] It can run at least one gated optimization proposal (Stage 3 complete).
  Verified by `tests/test_gate_pipeline.py`, `tests/test_gate_gates.py`,
  `tests/test_gate_improvement.py`.
- [x] It can produce a `ledger.jsonl` and a `morning_brief.md` (Stage 4).
  Verified by `tests/test_gate_checkpoint_and_ledger.py` and
  `tests/test_portfolio_taxonomy_and_brief.py`.
- [x] It has documentation for safe and unsafe modes.
  README's "Try Piranha Lab (sandbox-only)" section and `docs/TUTORIAL.md`
  document which commands read-only annotate vs. which require an explicit
  `--i-understand-*-is-destructive` / `--i-understand-overnight-modifies-its-sandbox`
  confirmation flag.
- [x] Piranha Lab is clearly marked experimental and sandbox-only.
  README requires `--i-understand-piranha-is-destructive`; docs state the
  original source is byte-identical before and after every run.
- [x] The `README.md` shows a real end-to-end example on a public codebase.
  Demo: [`examples/public_demo/click/`](../examples/public_demo/click/)
  (click 8.3.1, 17 files, 543 CPCs drafted, AST preserved on every file,
  555 DECANTER candidates across all 6 hook levels).

## The Dogfood Rule

The public release must be able to say, truthfully:

> This project was contractized and optimized using its own tools.

Verified: all 82 files under `code_covenant/` carry CPC `module:` headers in
its own drafting format, and `scripts/check.sh` runs CPC validation against
the whole repository on every push via `.github/workflows/check.yml`.

## Status: Ready

Every item on the gate above has been verified against a live run (clean
venv, `pip install -e ".[dev]"`, `scripts/check.sh`, `scripts/install_smoke.sh`)
rather than assumed from source. Publication is authorized.

The `main` branch is the stable public baseline. The `lab` branch (once it
exists) holds experimental work, including Piranha-style aggressive autonomy
that would be unsafe to present as production-ready.

**Shipped:** Phases 0–11 complete (repository baseline, CPC core,
contractizer, proposal gate, CLI suite, proposal optimizer core,
single-target iterative runner, portfolio timebox runner, morning brief +
analytics retrofit, DECANTER, Piranha Lab, Analytics Research Loop), plus:

- LLM-driven layer — `code_covenant.llm` (`LLMAdapter` protocol,
  `ShellLLMAdapter`, `ScriptedLLMAdapter`), `code_covenant.gate.semantic`
  (opt-in semantic constraint grader), and `code_covenant.refine` +
  `code-covenant refine` for review-only LLM-driven CPC refinement.
- Automated prediction → attribution loop (`code_covenant.prediction`,
  `code_covenant.prediction_loop`; `LLMPredictor` / `ScriptedPredictor`).
- `mypy` wired into `scripts/check.sh`; 82 source files clean.
- [`docs/TUTORIAL.md`](TUTORIAL.md) — narrative end-to-end walkthrough
  against `click`, with an ASCII architecture diagram.
- GitHub Actions CI (`.github/workflows/check.yml`) runs `scripts/check.sh`
  on push / PR across Python 3.12 and 3.13.
- PyPI publish workflow (`.github/workflows/publish.yml`), gated behind the
  check suite and a no-op fallback until `PYPI_API_TOKEN` is configured.
- Pre-commit hook definition (`.pre-commit-hooks.yaml`) for downstream
  projects to embed `validate-cpc`.
- `scripts/install_smoke.sh` — ephemeral-venv install verification across
  all 13 console-script entry points.

No deferred work remains from the canonical roadmap. See
[`docs/ROADMAP.md`](ROADMAP.md) for the full phase-by-phase history.
