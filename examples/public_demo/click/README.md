# Code Covenant — Public Codebase Demo: `click` 8.3.1

This directory contains the artifacts produced by running Code Covenant's
tooling against [`click`](https://github.com/pallets/click) version 8.3.1.
Click was chosen because it's a well-known, idiomatic Python library we did
not write, and because it's small enough (~11k lines across 17 files) to
process end-to-end in a minute.

The demo is entirely read-only: click's source was copied into a working
directory and the tooling never touched the installed package.

## What was run

```bash
# 1. Inventory the project (empty — click has no CPCs yet).
code-covenant inventory /path/to/click

# 2. Contractize in annotate mode (generate draft CPCs for every file,
#    function, class, and method, and write an annotated copy of the tree).
code-covenant contractize /path/to/click \
    --output /tmp/cc_click/contractize \
    --mode annotate \
    --super-cohort click_suite

# 3. Inventory the annotated tree.
code-covenant inventory /tmp/cc_click/contractize/annotated

# 4. Aggregate report over the annotated tree.
code-covenant report /tmp/cc_click/contractize/annotated \
    --title "click 8.3.1 — Annotated Report"

# 5. Classify agent-readiness with DECANTER.
code-covenant decanter /tmp/cc_click/contractize/annotated \
    --output /tmp/cc_click/decanter
```

## Numbers

- **Files scanned:** 17
- **Total CPCs drafted:** 543 (file-level + function-level + class-level + methods)
- **AST preservation:** all 17 files (the annotator refuses to write a file
  whose AST would change)
- **Compile success:** all 17 files
- **DECANTER candidates:** 555 sections classified
  - level 0 (prohibited): 1
  - level 1 (pure): 499
  - level 2 (observable): 21
  - level 3 (local_read): 26
  - level 5 (local_write): 1
  - level 6 (external_or_destructive): 7
- **Prohibited zones:** 1
- **Passive-hook-safe sections:** 546
- **Tool-surface candidates:** 79

## Artifacts in this directory

- [`contractize_manifest.json`](contractize_manifest.json) — per-file manifest
  from the contractize run (module prefix, section count, AST-preserved flag,
  warnings, errors).
- [`contractize_report.md`](contractize_report.md) — human-readable
  per-file report.
- [`agent_native_map.json`](agent_native_map.json) — full DECANTER output:
  555 candidates with hook-level, reasoning, prohibited zones, tool-surface
  flags, and passive-hook suggestions.
- [`decanter_report.md`](decanter_report.md) — human-readable DECANTER
  summary.
(The annotated source tree itself is not committed — regenerate it with
the `contractize --mode annotate` command shown above.)

## Reproducibility

The exact invocation used is above. Regenerating these artifacts with a
different click version or a different Code Covenant version will produce
different numbers but the same shapes. The CPC content itself is
structurally derived (no LLM calls) so it is deterministic for a given
source tree.
