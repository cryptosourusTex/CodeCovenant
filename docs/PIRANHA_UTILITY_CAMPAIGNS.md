# Piranha utility campaigns

Piranha now separates discovery from promotion. An engine may suggest a
surprising full-file replacement, but it has no authority over tests, metrics,
the ledger, the champion table, or the merge decision.

## Safe default

```bash
python -m code_covenant.cli piranha path/to/contractized/project \
  --sandbox-root /tmp/my-piranha-run \
  --i-understand-piranha-is-destructive \
  --engine utility \
  --test-command "python -m pytest -q -p no:cacheprovider" \
  --rounds 3 \
  --max-attempts-per-round 10
```

The source is copied. The original checkout is never the evaluator workspace.
The sandbox root must either not exist or carry Piranha's exact ownership
marker from a prior run.

The built-in engine currently explores four conservative strategy families:

- boolean branch collapse;
- lazy guard-return collapse into a bounded conditional expression;
- short-circuit loops converted to `any()`;
- direct or filtered list accumulation converted to comprehensions.

Each candidate records a stable hash, strategy, novelty tags, touched line
range, source hash, and estimated line reduction. Rejected hashes are fed back
to the engine. The ledger retains the complete seen-hash set across the
campaign while keeping the latest 20 detailed rejection records in the prompt,
so long runs do not cycle through old failures.

## Promotion law

A candidate cannot become champion unless all of these are green:

1. bounded, parseable Python;
2. every CPC block byte-for-byte unchanged;
3. public functions, classes, methods, and signatures unchanged;
4. no new filesystem, network, process, native-code, dynamic-code,
   environment, or unsafe-deserialization capability, and no change inside an
   authority-bearing function or expression;
5. mandatory behavior tests pass inside the confined evaluator;
6. every required trusted metric is present and finite;
7. strict Pareto improvement over the source that produced the candidate.

The default trusted metrics are source bytes, branch nodes, and bytecode
instructions, all minimized. They are calculated by the control plane without
executing the candidate, so candidate code cannot omit or forge them. An
optional benchmark command runs in a separate confinement cell and is still a
hard gate: any nonzero exit rejects. If `--require-improvement` is also set,
its benchmark ratchet applies in addition to the built-in utility policy; one
does not replace the other.

Capability-expanding and non-improving proposals remain evidence, not
champions. Security failures reject before candidate execution; safe but tied
utility results route to review.

The risk ceiling is also part of promotion law. Utility campaigns default to
`medium`; a broader command-line scope cannot relax that ceiling. A caller may
choose a stricter ceiling, but not a looser one.

## Metric selection

The default metric set is deliberately broad. A specialized campaign may
predeclare a smaller trusted set with repeated `--utility-metric` flags when a
CPC names a narrower objective, but the set must be chosen before candidate
generation. Do not remove a regressing metric after seeing a proposal merely
to promote it; that is metric shopping, not improvement.

For example, this self-hosted default-metric campaign targets a low-risk helper
and uses a stdlib-only behavior oracle:

```bash
python -m code_covenant.tools.piranha . \
  --sandbox-root /tmp/piranha-logging \
  --allow-repo-root \
  --i-understand-piranha-is-destructive \
  --module code_covenant.logging_setup \
  --test-command "python -m tests.piranha_logging_oracle" \
  --rounds 1 \
  --max-attempts-per-round 1
```

The retained mutation reduces source size while holding branch count and
bytecode instruction count flat. The host checkout remains byte-identical.

## Behavior-oracle commands

Receipt-backed behavior tests must start with an explicit Python executable.
Supported forms are `python file.py`, `python -m module`, `python -m pytest`,
and `python -c ...`. The runner regains control after the test and writes the
completion receipt itself. A custom oracle must therefore finish by returning
normally; `raise SystemExit(0)`, `sys.exit(0)`, and abrupt interpreter exit are
treated as incomplete, even though their operating-system status is zero.

`python -m pytest` is handled specially so a successful pytest session returns
to the receipt runner. Shell wrappers are refused for behavior tests. Benchmark
commands may be non-Python, but do not receive this same completion proof; they
run in their own confined cell and remain protected by the pre-execution
authority-integrity gate. Keep both commands in the copied project and keep
oracles free of credentials. If the selected Python is from a virtual
environment, that explicit environment becomes a read-only runtime dependency;
other home-directory paths remain unavailable.

## Model-backed discovery

The gate does not trust a model more than the built-in mutator. A local,
offline model CLI can be used as a discovery engine if it prints the complete
candidate source to standard output:

```bash
python -m code_covenant.tools.piranha path/to/contractized/project \
  --sandbox-root /tmp/piranha-model-run \
  --i-understand-piranha-is-destructive \
  --engine model \
  --engine-command "local-model-cli --prompt-file {program} --source-file {before}" \
  --test-command "python -m pytest -q -p no:cacheprovider" \
  --rounds 2
```

Available command-template fields are `{before}`, `{after}`, `{cpc}`,
`{program}`, `{workdir}`, and `{target}`. The engine runs with credential
variables scrubbed, network disabled, no child-process authority, and a
sandbox-local working directory. Consequently, a hosted model CLI that needs
network access or ambient authentication will fail closed; use a local model or
place the whole control plane in a separately governed environment. Never put
secrets in the command template.

## Confinement boundary

Generation and evaluation are separate authority cells. The macOS evaluator:

- scrubs ambient credentials from the environment;
- denies reads from user homes, mounted volumes, and neighboring temp runs
  except explicitly declared roots;
- denies writes outside its one runtime directory;
- denies network, child processes, hard links, clones, and macOS broker paths
  such as LaunchServices, Apple Events, authorization, Mach/XPC, and IOKit;
- requires a trusted-return receipt for behavior tests, so early successful
  interpreter exit does not impersonate a completed suite, then removes the
  one-run control artifacts;
- supervises the complete process group with wall/CPU/file/output limits.

On macOS, resident-memory enforcement is supervisory because the platform does
not provide a usable hard address-space limit for CPython. Piranha samples RSS
frequently and terminates over-limit jobs, but hostile native code can allocate
between samples. Use a memory-capped VM/container for native extensions or
truly adversarial generators; this host backend is intended for Python mutation
campaigns, not as a general malware sandbox.

There is no silent unconfined fallback. On unsupported hosts, run Piranha in a
dedicated VM/container or add a reviewed backend before enabling subprocess
engines. Remote-model networking is not exposed by the Piranha CLI.

Custom `Engine` objects and `ScriptedEngine` callables embedded directly in a
Python process are trusted control-plane code; they are not magically confined
after they have already entered the host interpreter. Keep untrusted generators
behind the CLI-backed subprocess adapters, or run the entire control plane in a
dedicated VM/container.

## Proof command

```bash
python -m code_covenant.tools.piranha_utility_verify

# Or retain the complete verification cell and evidence JSON:
python -m code_covenant.tools.piranha_utility_verify --root /new/evidence/path
```

The verifier must print `PIRANHA-UTILITY-VERIFY: PASS`. It demonstrates a useful
mutation winning, a filesystem-capability mutation being rejected before
execution, source immutability, and live denial of secret reads, outside writes,
networking, child-process creation, symlink and hard-link write-through, and
false-success interpreter exits while a declared runtime write succeeds. It
also proves that completion-control artifacts are cleaned after supervision.
