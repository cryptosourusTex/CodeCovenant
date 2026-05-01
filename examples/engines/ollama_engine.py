"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       examples.engines.ollama_engine                 ║
# ║ purpose:      Adapter that wraps a local Ollama model as a   ║
# ║               Code Covenant ShellEngine. Reads the {before}  ║
# ║               source plus the {program} briefing, prompts    ║
# ║               the model, extracts the proposed file from a   ║
# ║               fenced code block, writes to {after}.          ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - --before, --after, --program (paths)                     ║
# ║   - --model (default llama3.2:latest)                        ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Writes the LLM's proposed Python source to --after       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must exit nonzero if the LLM response has no code fence  ║
# ║   - Must never modify --before                               ║
# ║   - Must keep the model invocation synchronous and bounded   ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - --after exists and is valid Python on success            ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Spawns `ollama run`                                      ║
# ║   - Writes --after                                           ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not silently fall back to copying --before on parse   ║
# ║     failure; the gate must see an engine error               ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] crisp errors when ollama fails              ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       engines                                        ║
# ║ super_cohort: code_covenant_examples                         ║
# ╚══════════════════════════════════════════════════════════════╝

Use:

    code-covenant overnight <repo> \\
      --sandbox-root /tmp/cc-overnight \\
      --i-understand-overnight-modifies-its-sandbox \\
      --until 05:00 \\
      --engine shell \\
      --engine-command "$(which python3) examples/engines/ollama_engine.py \\
                          --model llama3.2:latest \\
                          --before {before} --after {after} \\
                          --program {program}" \\
      --benchmark-command "..." \\
      --require-improvement --minimize render_us

The ShellEngine fills in {before}, {after}, {program} per attempt.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

_FENCE_RE = re.compile(r"```(?:python)?\n(.*?)```", re.DOTALL)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _strip_control(text: str) -> str:
    r"""Strip C0 control chars (except \t and \n) plus DEL from LLM output.

    Ollama occasionally leaks ANSI escapes (ESC = 0x1b) and other control
    bytes into the fenced body; the compile gate would reject them as a
    SyntaxError, costing a full round-trip in the overnight loop.

    >>> _strip_control("x\x00y\x1bz\x7f")
    'xyz'
    >>> _strip_control("keep\ttab\nand\nnewline")
    'keep\ttab\nand\nnewline'
    """
    return _CONTROL_RE.sub("", text)


_PROMPT_TEMPLATE = """\
You are refactoring a Python file under the Code Covenant gate. Read the
program briefing (constraints + optimization targets) and the original
source, then output a complete replacement file.

Output format: a single ```python code fence containing the entire
proposed file. Do not include any other text outside the fence.

Hard rules:
- Preserve the file's CPC header block at the top — do not alter it.
- Keep public function and class signatures unchanged.
- Preserve the imports and the module-level docstring layout.
- Do not introduce new external dependencies.

== Program briefing ==
{program}

== Original source ==
```python
{before}
```
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="ollama_engine",
        description="Ollama-backed engine adapter for `code-covenant overnight`.",
    )
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    parser.add_argument("--program", required=True)
    parser.add_argument("--model", default="llama3.2:latest")
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args()

    before_path = Path(args.before)
    after_path = Path(args.after)
    program_path = Path(args.program)
    if not before_path.exists() or not program_path.exists():
        print("missing --before or --program file", file=sys.stderr)
        return 2

    before_text = before_path.read_text(encoding="utf-8")
    program_text = program_path.read_text(encoding="utf-8")
    prompt = _PROMPT_TEMPLATE.format(program=program_text, before=before_text)

    try:
        completed = subprocess.run(
            ["ollama", "run", args.model],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=args.timeout,
            check=False,
        )
    except FileNotFoundError:
        print("ollama not found on $PATH; install or adjust the engine command",
              file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired:
        print(f"ollama timeout after {args.timeout}s", file=sys.stderr)
        return 1

    if completed.returncode != 0:
        print(f"ollama exit {completed.returncode}: {completed.stderr.strip()[-200:]}",
              file=sys.stderr)
        return 1

    response = completed.stdout
    match = _FENCE_RE.search(response)
    if match is None:
        print(
            "no ```python code fence in ollama response; cannot extract proposal",
            file=sys.stderr,
        )
        sys.stderr.write(f"--- response (last 400 chars) ---\n{response[-400:]}\n")
        return 1

    after_text = _strip_control(match.group(1))
    after_path.write_text(after_text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
