# Publication Criteria — Code Covenant

This repository is **not** ready for public release until every item below is
checked and a human has signed off.

## The Gate

Code Covenant may be open-sourced when:

- [ ] It has a valid MIT license.
- [ ] Its own source files pass CPC validation (`validate_cpc_format .`).
- [ ] Its own test suite passes.
- [ ] It can contractize a real Python project (Stage 2 complete).
- [ ] It can annotate without changing behavior (AST-equivalence check passes).
- [ ] It can run at least one gated optimization proposal (Stage 3 complete).
- [ ] It can produce a `ledger.jsonl` and a `morning_brief.md` (Stage 4).
- [ ] It has documentation for safe and unsafe modes.
- [ ] Piranha Lab is clearly marked experimental and sandbox-only.
- [x] The `README.md` shows a real end-to-end example on a public codebase.
  Demo: [`examples/public_demo/click/`](../examples/public_demo/click/)
  (click 8.3.1, 17 files, 543 CPCs drafted, AST preserved on every file,
  555 DECANTER candidates across all 6 hook levels).

## The Dogfood Rule

The public release must be able to say, truthfully:

> This project was contractized and optimized using its own tools.

If that is not true, publication is not authorized.

## Until Then

This is a private repository. Do not push to any public remote. Do not
announce the project. Do not publish blog posts, screenshots, or demos that
imply public availability.

The `main` branch is the stable private baseline. The `lab` branch (once it
exists) holds experimental work, including Piranha-style aggressive autonomy
that would be unsafe to present as production-ready.

## Status

**Current phase:** Phases 0–11 complete. The full canonical Phase list
is shipped: repository baseline, CPC core, contractizer, proposal gate,
CLI suite, proposal optimizer core, single-target iterative runner,
portfolio timebox runner, morning brief + analytics retrofit, DECANTER,
Piranha Lab, Analytics Research Loop. A public-codebase demo has been
committed at [`examples/public_demo/click/`](../examples/public_demo/click/).

**Remaining deferred work** (optional polish before publication):

- Automated prediction → attribution loop (infrastructure present;
  engine emission of structured predictions is TODO)
- `mypy` config and fixes
- Narrative end-to-end tutorial, architecture diagram, agent-author
  guide

**LLM-driven layer (done as of this turn):**

- `code_covenant.llm` — `LLMAdapter` protocol with `ShellLLMAdapter`
  (subprocess via stdin) and `ScriptedLLMAdapter` (Python callable).
- `code_covenant.gate.semantic` — semantic constraint grader, opt-in
  via `ProposalConfig.semantic_grader`. Falls back to literal grader
  when no LLM is supplied.
- `code_covenant.refine` + `code-covenant refine` CLI — LLM-driven CPC
  refinement, review-only output, locked fields enforced, placeholders
  rejected.
- 32 new tests; `code-covenant-refine` is the 12th installed entry
  point.

**Productionization status (done as of this turn):**

- GitHub Actions CI config at `.github/workflows/check.yml` runs
  `scripts/check.sh` on push / PR across Python 3.12 and 3.13.
- PyPI publish workflow at `.github/workflows/publish.yml` triggers on
  release tag (no-op until `PYPI_API_TOKEN` is configured).
- Pre-commit hook definition at `.pre-commit-hooks.yaml` so downstream
  projects can embed `validate-cpc` in their own `.pre-commit-config.yaml`.
- `code_covenant.logging_setup` plus top-level `--verbose` / `--quiet`
  on the main CLI.
- `scripts/install_smoke.sh` verified live: `pip install -e .` works and
  all twelve console-script entry points resolve.
