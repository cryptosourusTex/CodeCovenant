# Control — this room is governed by **fable-ops**

**`github.com/cryptosourusTex/fable-ops` is the control plane for any Fable (or
cheaper-model) run in this repo.** Before starting work here, read — at the source,
do **not** copy them in:

- **`_CONTROL_LAW.md`** — the operating law (regime isolation, resumability, reserved lanes, error protocol).
- **`_ROUTING.md`** — premium-time allocation (spend the window above the line).
- **`_SPRINT_PROTOCOL.md`** — the output contract (runnable verifier + landing-point line + base-commit line + no fabrication + token log) and the harvest rules.

To run a sprint: copy `fable-ops/templates/sprint/` into `room/sprints/<YYYY-MM-window>/`,
fill it, work, then fold RESULT into `room/STATE.md` + `room/LOG.md`.

*(Optional: pin a version by adding fable-ops as a git submodule at `room/control/`.)*
