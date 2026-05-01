"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       examples.bench.bench_jinja2                    ║
# ║ purpose:      Concrete benchmark for an overnight run        ║
# ║               targeting jinja2: render a moderately complex  ║
# ║               template repeatedly and emit METRIC: lines.    ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - CC_SANDBOX_SRC env var (path to the sandboxed jinja2)    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - METRIC: render_us, renders, per_render_us on stdout      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Imports jinja2 from CC_SANDBOX_SRC when set              ║
# ║   - Warms up before the timed loop                           ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Exits 0 on success                                       ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes to stdout                                         ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change the METRIC: line format                    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] one obvious render loop                        ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       bench                                          ║
# ║ super_cohort: code_covenant_examples                         ║
# ╚══════════════════════════════════════════════════════════════╝

Concrete bench script for an overnight run targeting jinja2.

Renders a moderately complex template repeatedly, times the loop. Imports
jinja2 from the sandboxed source (set via CC_SANDBOX_SRC) so the metric
reflects the modified code, not the system-installed version.

Usage with code-covenant-overnight:

    code-covenant overnight /path/to/jinja2-source \\
      --sandbox-root /tmp/cc-overnight \\
      --i-understand-overnight-modifies-its-sandbox \\
      --until 05:00 \\
      --engine shell \\
      --engine-command "ollama run llama3.2:latest" \\
      --benchmark-command "CC_SANDBOX_SRC=/tmp/cc-overnight/src \\
                            python3 examples/bench/bench_jinja2.py" \\
      --require-improvement \\
      --minimize render_us

Notes:

  - The CC_SANDBOX_SRC env var has to be set when overnight invokes the
    benchmark. The simplest way is to put it in the --benchmark-command
    string itself (as above).
  - The template in this script is hand-picked for moderate complexity:
    a loop, conditionals, a filter chain, and string concatenation —
    enough that real changes to jinja2's compiler/runtime show up.
  - Iteration count is tuned so wall-clock variance is small relative
    to a 5% real improvement. Increase `RENDERS` if you see noisy runs.
"""

from __future__ import annotations

import os
import sys
import time

SANDBOX_SRC = os.environ.get("CC_SANDBOX_SRC")
if SANDBOX_SRC:
    sys.path.insert(0, SANDBOX_SRC)

from jinja2 import Environment  # noqa: E402  (after sys.path edit)


_TEMPLATE = """
{%- set greetings = ["hello", "hola", "bonjour", "namaste"] -%}
{%- for name in names -%}
{%- if loop.index0 % 2 == 0 -%}
{{ greetings | random }} {{ name | upper }}, {{ loop.index }} of {{ loop.length }}.
{% else -%}
{{ greetings[0] }} {{ name | lower | reverse }}!
{% endif -%}
{%- endfor -%}
""".strip()

_NAMES = [f"name-{i:03d}" for i in range(40)]
_RENDERS = 1000


def main() -> int:
    env = Environment(autoescape=False, trim_blocks=True, lstrip_blocks=True)
    template = env.from_string(_TEMPLATE)

    # Warmup: render once, prime any caches.
    template.render(names=_NAMES)

    start = time.perf_counter()
    last_len = 0
    for _ in range(_RENDERS):
        last_len = len(template.render(names=_NAMES))
    elapsed_us = (time.perf_counter() - start) * 1_000_000

    print(f"METRIC: render_us {elapsed_us:.2f}")
    print(f"METRIC: renders {_RENDERS}")
    print(f"METRIC: per_render_us {elapsed_us / _RENDERS:.4f}")
    # Anchor: stops the optimiser from silently no-op'ing the loop body.
    print(f"# render_chars={last_len}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
