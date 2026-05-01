"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       examples.bench.bench_template                  ║
# ║ purpose:      Editable benchmark skeleton emitting METRIC:   ║
# ║               lines for the overnight ratchet to consume.    ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - CC_SANDBOX_SRC env var (path to sandboxed source)        ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - METRIC: <name> <value> lines on stdout                   ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must complete fast enough to run hundreds of times       ║
# ║   - Must import from CC_SANDBOX_SRC when set                 ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Exits 0 on success                                       ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes to stdout                                         ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change the METRIC: line format expected by the    ║
# ║     analytics layer                                          ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] one obvious benchmark loop                     ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       bench                                          ║
# ║ super_cohort: code_covenant_examples                         ║
# ╚══════════════════════════════════════════════════════════════╝

Bench template for `code-covenant overnight`. Edit and save as your own.

The overnight runner spawns this as a subprocess between the engine and
the merge gate. Anything printed to stdout matching `METRIC: <name>
<value>` becomes a metric_after entry on the proposal's ledger row, and
feeds the improvement ratchet (`--require-improvement --minimize <name>`).

Constraints worth honoring:

  1. **Fast.** This runs once per attempt. If the night needs ~200 attempts,
     a 5-second bench means ~17 minutes of pure benchmarking. Aim for
     under 1 second.

  2. **Use the SANDBOXED source.** Code Covenant copies your repo into a
     piranha sandbox and runs the engine + this bench from inside it.
     If the package you're optimizing is also installed system-wide, a
     bare `import foo` will load the system copy, not the sandboxed one
     — your benchmark will measure the wrong code.

     Two ways to point at the sandboxed source:
       a) Set the env var CC_SANDBOX_SRC when you launch overnight:
              CC_SANDBOX_SRC=/tmp/cc-overnight/src code-covenant-overnight ...
          and read it here (the snippet below does that).
       b) Hard-code the absolute path. Less portable, fine for one run.

  3. **Deterministic-ish.** A noisy bench means the ratchet rejects real
     wins as noise. Average enough iterations that a 5% improvement in
     the underlying code is bigger than your wall-clock variance.

  4. **Skip cold-start cost.** Do a warmup pass before the timed loop —
     module import, JIT, OS file cache. Those costs aren't the thing
     you're optimizing.
"""

from __future__ import annotations

import os
import sys
import time

SANDBOX_SRC = os.environ.get("CC_SANDBOX_SRC")
if SANDBOX_SRC:
    sys.path.insert(0, SANDBOX_SRC)


# ---------------------------------------------------------------------------
# 1. EDIT: import the package you're optimising.
# ---------------------------------------------------------------------------
# import your_package
# from your_package import some_function


# ---------------------------------------------------------------------------
# 2. EDIT: warmup the things you don't want to measure (imports,
# class construction, file caches).
# ---------------------------------------------------------------------------
def warmup() -> None:
    pass


# ---------------------------------------------------------------------------
# 3. EDIT: the timed inner loop. Should call into the modified module
# enough times that timing variance < expected improvement.
# ---------------------------------------------------------------------------
def timed_loop(iterations: int = 1000) -> int:
    total = 0
    for _i in range(iterations):
        # replace with calls into your_package
        total += 1
    return total


def main() -> int:
    warmup()
    iterations = 5_000
    start = time.perf_counter()
    result = timed_loop(iterations)
    elapsed_us = (time.perf_counter() - start) * 1_000_000

    # Lower latency = better ⇒ pass `--minimize loop_us` to overnight.
    print(f"METRIC: loop_us {elapsed_us:.2f}")
    print(f"METRIC: iterations {iterations}")
    print(f"METRIC: per_call_ns {(elapsed_us * 1000) / iterations:.2f}")
    # Side-effect anchor (deterministic, prevents the optimiser from
    # silently no-op'ing the loop).
    print(f"# loop_total={result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
