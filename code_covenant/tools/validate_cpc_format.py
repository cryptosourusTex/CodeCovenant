"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.validate_cpc_format        ║
# ║ purpose:      Scan a directory for Python and TypeScript     ║
# ║               files and fail if any file is missing a CPC    ║
# ║               header or has a malformed one. This is the     ║
# ║               completion gate for any Code Covenant task.    ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - path: str (file or directory to scan)                    ║
# ║   - --exclude: list of path fragments to skip                ║
# ║   - --quiet: suppress per-file output                        ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit code 0 on success, 1 on any validation failure      ║
# ║   - Stdout: human-readable issue listing                     ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Every scanned source file must have a file-level CPC     ║
# ║   - Every parsed CPC must pass code_covenant.contracts       ║
# ║     validation                                               ║
# ║   - Must return a non-zero exit code on any issue            ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Exit code is 0 only when the issue list is empty         ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads source files                                       ║
# ║   - Writes to stdout and stderr                              ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not allow --skip-all or similar bypass flags          ║
# ║   - Do not return exit code 0 when issues exist              ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] clear, grep-friendly output                    ║
# ║   - [robustness] handle unreadable files without crashing    ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       tools                                          ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from code_covenant.contracts.parser import parse_all_cpcs
from code_covenant.contracts.validator import ValidationIssue, validate_cpc

_DEFAULT_EXCLUDES: tuple[str, ...] = (
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    ".pytest_cache",
    ".ruff_cache",
    "tests",
    "cpc_bad",
    "invalid",
)

_PYTHON_EXTENSIONS: frozenset[str] = frozenset({".py"})
_TYPESCRIPT_EXTENSIONS: frozenset[str] = frozenset({".ts", ".tsx"})


@dataclass(frozen=True)
class FileReport:
    path: Path
    issues: list[str]

    @property
    def ok(self) -> bool:
        return not self.issues


def _iter_source_files(root: Path, excludes: tuple[str, ...]) -> list[Path]:
    if root.is_file():
        return [root]
    exts = _PYTHON_EXTENSIONS | _TYPESCRIPT_EXTENSIONS
    results: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix not in exts:
            continue
        if any(part in excludes for part in path.parts):
            continue
        results.append(path)
    return results


def _module_prefix_for(path: Path, root: Path) -> str | None:
    """Return the dotted module prefix a CPC in path must start with."""
    try:
        rel = path.resolve().relative_to(root.resolve())
    except ValueError:
        return None
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts:
        return None
    return ".".join(parts)


def _format_issues(issues: list[ValidationIssue]) -> list[str]:
    return [str(issue) for issue in issues]


def validate_file(path: Path, root: Path) -> FileReport:
    """Read the file at path, parse every CPC in it, validate each."""
    issues: list[str] = []
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return FileReport(path=path, issues=[f"unreadable: {exc}"])

    blocks = parse_all_cpcs(text)
    if not blocks:
        issues.append("no CPC header found in file")
        return FileReport(path=path, issues=issues)

    file_prefix = _module_prefix_for(path, root)
    for index, (start, _end, cpc) in enumerate(blocks):
        prefix = file_prefix if index == 0 else None
        block_issues = validate_cpc(cpc, module_prefix=prefix)
        for issue in _format_issues(block_issues):
            issues.append(f"line {start}: {issue}")
    return FileReport(path=path, issues=issues)


def validate_path(
    target: Path, root: Path, excludes: tuple[str, ...]
) -> list[FileReport]:
    """Scan target (file or directory) and validate every discovered source file."""
    files = _iter_source_files(target, excludes)
    return [validate_file(path, root) for path in files]


def _emit(reports: list[FileReport], quiet: bool) -> tuple[int, int]:
    ok_count = 0
    bad_count = 0
    for report in reports:
        if report.ok:
            ok_count += 1
            if not quiet:
                print(f"ok  {report.path}")
        else:
            bad_count += 1
            print(f"FAIL {report.path}")
            for issue in report.issues:
                print(f"     {issue}")
    return ok_count, bad_count


def _find_project_root(start: Path) -> Path:
    """Walk up from start looking for a pyproject.toml or .git directory."""
    for candidate in [start, *start.parents]:
        if (candidate / "pyproject.toml").exists() or (candidate / ".git").exists():
            return candidate
    return start


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="code-covenant-validate-cpc",
        description="Validate CPC headers in Python/TypeScript source files.",
    )
    parser.add_argument("path", nargs="?", default=".", help="File or directory to scan.")
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Path fragment to exclude (may be repeated).",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="Project root for module-path derivation (default: auto-detect).",
    )
    parser.add_argument("--quiet", action="store_true", help="Only print failures.")
    args = parser.parse_args(argv)

    target = Path(args.path).resolve()
    if not target.exists():
        print(f"path does not exist: {target}", file=sys.stderr)
        return 2

    if args.root:
        root = Path(args.root).resolve()
    else:
        start = target if target.is_dir() else target.parent
        root = _find_project_root(start)
    excludes = _DEFAULT_EXCLUDES + tuple(args.exclude)
    reports = validate_path(target, root, excludes)
    ok, bad = _emit(reports, quiet=args.quiet)
    total = ok + bad
    print(f"\nscanned {total} file(s): {ok} ok, {bad} failing")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
