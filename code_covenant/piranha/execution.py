"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.piranha.execution                ║
# ║ purpose:      Run untrusted Piranha subprocesses behind a    ║
# ║               fail-closed operating-system confinement       ║
# ║               boundary with a scrubbed environment.          ║
# ║ inputs:                                                      ║
# ║   - argv, cwd, timeout, ConfinementPolicy                    ║
# ║ outputs:                                                     ║
# ║   - subprocess.CompletedProcess                              ║
# ║ constraints:                                                 ║
# ║   - No supported backend means no execution                  ║
# ║   - Network is denied unless explicitly enabled              ║
# ║   - Writes are limited to one declared run directory         ║
# ║ invariants:                                                   ║
# ║   - The command receives no ambient credential environment   ║
# ║ side_effects:                                                 ║
# ║   - Spawns and supervises a confined process group           ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add a silent unconfined fallback                  ║
# ║ optimization_targets:                                        ║
# ║   - [security] least-authority subprocess execution          ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       piranha                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
import os
import resource
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence


class ConfinementError(RuntimeError):
    """Raised when an untrusted process cannot be safely confined."""


@dataclass(frozen=True)
class ConfinementPolicy:
    """Least-authority policy for one generator or evaluator subprocess."""

    read_roots: tuple[Path, ...]
    write_root: Path
    allow_network: bool = False
    extra_env: Mapping[str, str] = field(default_factory=dict)
    # CPython on macOS maps a large virtual address space before user code; a
    # 1 GiB RLIMIT_AS can abort the interpreter even when resident memory is
    # tiny. Four GiB remains bounded without producing that false failure.
    max_memory_mb: int = 1024
    max_file_bytes: int = 32 * 1024 * 1024
    max_total_write_bytes: int = 64 * 1024 * 1024
    max_write_files: int = 1024
    max_open_files: int = 128
    max_output_bytes: int = 2 * 1024 * 1024
    require_completion_receipt: bool = False


@dataclass(frozen=True)
class _CompletionReceipt:
    control_dir: Path
    path: Path
    token: str
    runner: Path


def run_confined(
    argv: Sequence[str],
    *,
    cwd: Path,
    timeout_s: float,
    policy: ConfinementPolicy,
) -> subprocess.CompletedProcess[str]:
    """Run argv under the supported OS backend or fail without launching it."""
    if not argv:
        raise ConfinementError("refusing to execute an empty command")
    _validate_policy(policy, timeout_s)
    require_confinement_backend()

    cwd = _safe_existing_directory(cwd, "cwd")
    write_root = _safe_write_root(policy.write_root)
    requested_executable = _locate_executable(argv[0])
    executable, launcher_env = _launch_executable(requested_executable)
    read_roots = _read_roots(
        policy.read_roots,
        cwd,
        executable,
        requested_executable=requested_executable,
    )
    if policy.require_completion_receipt and not _is_python_executable(
        requested_executable, executable
    ):
        raise ConfinementError("completion receipts require an explicit Python test command")
    receipt = _prepare_completion_receipt(write_root) if policy.require_completion_receipt else None
    try:
        profile = _sandbox_profile(
            read_roots=read_roots,
            metadata_read_paths=(cwd.parent,),
            write_root=write_root,
            allow_network=policy.allow_network,
            executable=executable,
            receipt=receipt,
        )
        payload_args = [str(item) for item in argv[1:]]
        if receipt is not None:
            payload_args.insert(0, str(receipt.runner))
        command = [
            "/usr/bin/sandbox-exec",
            "-p",
            profile,
            str(executable),
            *payload_args,
        ]
        internal_env = dict(launcher_env)
        env = _sanitized_env(write_root, policy.extra_env, internal_env)
        limiter = _resource_limiter(policy, timeout_s)
        with (
            tempfile.TemporaryFile(mode="w+b", dir=write_root) as stdout_file,
            tempfile.TemporaryFile(mode="w+b", dir=write_root) as stderr_file,
        ):
            try:
                process = subprocess.Popen(  # noqa: S603 - wrapped by sandbox-exec
                    command,
                    cwd=str(cwd),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=stdout_file,
                    stderr=stderr_file,
                    text=False,
                    close_fds=True,
                    start_new_session=True,
                    preexec_fn=limiter,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise ConfinementError(f"could not start confined process: {exc}") from exc
            _supervise_process(
                process,
                command=command,
                timeout_s=timeout_s,
                write_root=write_root,
                stdout_file=stdout_file,
                stderr_file=stderr_file,
                policy=policy,
            )
            stdout = _read_bounded_output(stdout_file, policy.max_output_bytes)
            remaining = policy.max_output_bytes - len(stdout.encode("utf-8"))
            stderr = _read_bounded_output(stderr_file, max(0, remaining))
        if receipt is not None:
            _verify_completion_receipt(receipt, stderr=stderr)
        return subprocess.CompletedProcess(
            args=command,
            returncode=process.returncode,
            stdout=stdout,
            stderr=stderr,
        )
    finally:
        if receipt is not None:
            _cleanup_completion_receipt(receipt)


def require_confinement_backend() -> None:
    """Fail before campaign setup when no reviewed process backend exists."""
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        raise ConfinementError(
            "no supported Piranha confinement backend; run inside a dedicated "
            "VM/container or on macOS with /usr/bin/sandbox-exec"
        )


def _validate_policy(policy: ConfinementPolicy, timeout_s: float) -> None:
    if timeout_s <= 0:
        raise ConfinementError("confinement timeout must be positive")
    limits = {
        "max_memory_mb": policy.max_memory_mb,
        "max_file_bytes": policy.max_file_bytes,
        "max_total_write_bytes": policy.max_total_write_bytes,
        "max_write_files": policy.max_write_files,
        "max_open_files": policy.max_open_files,
        "max_output_bytes": policy.max_output_bytes,
    }
    invalid = [name for name, value in limits.items() if value <= 0]
    if invalid:
        raise ConfinementError("confinement limits must be positive: " + ", ".join(sorted(invalid)))
    if policy.max_memory_mb < 64:
        raise ConfinementError("max_memory_mb must be at least 64")


def _safe_existing_directory(path: Path, label: str) -> Path:
    raw = path.expanduser().absolute()
    if raw.is_symlink():
        raise ConfinementError(f"{label} must not be a symlink: {raw}")
    resolved = raw.resolve()
    if not resolved.is_dir():
        raise ConfinementError(f"{label} is not a directory: {resolved}")
    return resolved


def _safe_write_root(path: Path) -> Path:
    raw = path.expanduser().absolute()
    if raw.exists() and raw.is_symlink():
        raise ConfinementError(f"write_root must not be a symlink: {raw}")
    raw.mkdir(parents=True, exist_ok=True)
    root = raw.resolve()
    if root in {Path("/"), Path.home().resolve()}:
        raise ConfinementError(f"unsafe write_root: {root}")
    (root / "home").mkdir(exist_ok=True)
    (root / "tmp").mkdir(exist_ok=True)
    return root


def _locate_executable(value: str) -> Path:
    candidate = Path(value).expanduser()
    resolved = shutil.which(value) if not candidate.is_absolute() else str(candidate)
    if not resolved:
        raise FileNotFoundError(value)
    path = Path(resolved).absolute()
    if not path.is_file():
        raise FileNotFoundError(value)
    return path


def _launch_executable(requested: Path) -> tuple[Path, dict[str, str]]:
    """Avoid macOS framework launchers that posix_spawn a second binary."""
    resolved = requested.resolve()
    if sys.platform != "darwin":
        return resolved, {}
    version_root = resolved.parent.parent
    inner = version_root / "Resources" / "Python.app" / "Contents" / "MacOS" / "Python"
    if "Python.framework" in resolved.parts and inner.is_file():
        return inner.resolve(), {"__PYVENV_LAUNCHER__": str(requested)}
    return resolved, {}


def _is_python_executable(requested: Path, launched: Path) -> bool:
    return requested.name.lower().startswith("python") or "Python.framework" in launched.parts


def _read_roots(
    declared: tuple[Path, ...],
    cwd: Path,
    executable: Path,
    *,
    requested_executable: Path,
) -> tuple[Path, ...]:
    roots: set[Path] = {cwd, executable.parent, Path(sys.prefix).resolve()}
    roots.add(Path(sys.base_prefix).resolve())
    roots.update(path.expanduser().resolve() for path in declared)
    # A selected venv launcher resolves to the base interpreter, but its
    # packages remain under the venv root. Treat that root as an explicit
    # executable dependency only when the ordinary ``bin/python`` layout and
    # pyvenv marker both prove it is a virtual environment.
    requested_parent = requested_executable.parent
    requested_venv = requested_parent.parent
    if requested_parent.name == "bin" and (requested_venv / "pyvenv.cfg").is_file():
        roots.add(requested_venv.resolve())
    for system_root in (
        Path("/bin"),
        Path("/sbin"),
        Path("/usr"),
        Path("/System"),
        Path("/Library/Apple"),
        Path("/opt/homebrew"),
        Path("/dev"),
    ):
        if system_root.exists():
            roots.add(system_root.resolve())
    return tuple(sorted(roots, key=str))


def _sandbox_profile(
    *,
    read_roots: tuple[Path, ...],
    metadata_read_paths: tuple[Path, ...],
    write_root: Path,
    allow_network: bool,
    executable: Path,
    receipt: _CompletionReceipt | None,
) -> str:
    read_rules = " ".join(f"(subpath {_sb(path)})" for path in read_roots)
    metadata_rules = " ".join(f"(literal {_sb(path)})" for path in metadata_read_paths)
    receipt_read = f"(subpath {_sb(receipt.control_dir)})" if receipt is not None else ""
    receipt_write = f"(literal {_sb(receipt.path)})" if receipt is not None else ""
    network_rule = "(allow network*)" if allow_network else "(deny network*)"
    return " ".join(
        (
            "(version 1)",
            # Let the language runtime perform ordinary non-I/O operations,
            # then take filesystem, network, and child-process authority away
            # explicitly. This is materially narrower than cwd-only execution
            # while remaining usable by CPython on supported macOS releases.
            "(allow default)",
            "(deny process-fork)",
            "(deny process-exec)",
            f"(allow process-exec (literal {_sb(executable)}))",
            "(deny signal (target others))",
            "(deny appleevent-send)",
            "(deny authorization-right-obtain)",
            "(deny darwin-notification-post)",
            "(deny distributed-notification-post)",
            "(deny dynamic-code-generation)",
            "(deny generic-issue-extension)",
            "(deny iokit*)",
            "(deny ipc-posix*)",
            "(deny job-creation)",
            "(deny lsopen)",
            "(deny mach-cross-domain-lookup)",
            "(deny mach-issue-extension)",
            "(deny mach-lookup)",
            "(deny mach-per-user-lookup)",
            "(deny mach-priv-host-port)",
            "(deny mach-register)",
            "(deny mach-task-name)",
            "(deny mach-task-read)",
            "(deny mach-task-special-port*)",
            "(deny managed-preference-read)",
            "(deny nvram*)",
            "(deny process-info*)",
            "(deny pseudo-tty)",
            "(deny qtn-user)",
            "(deny system-kext*)",
            "(deny system-privilege)",
            "(deny system-suspend-resume)",
            "(deny user-preference*)",
            "(deny file-clone)",
            "(deny file-link)",
            # Deny ambient user homes, mounted volumes, and neighboring temp
            # runs. macOS/CPython needs assorted system reads at startup, so
            # declared roots are specifically re-allowed instead of attempting
            # an unusable global read deny.
            "(deny file-read*)",
            # Homebrew's macOS framework launcher reads the root directory
            # itself while looking for pyvenv.cfg. A literal rule grants that
            # one directory entry without granting any descendant path.
            f'(allow file-read* (literal "/") {read_rules} '
            f"(subpath {_sb(write_root)}) {receipt_read})",
            f"(allow file-read-metadata {metadata_rules})",
            "(deny file-write*)",
            '(allow file-write-data (literal "/dev/null"))',
            f"(allow file-write* (subpath {_sb(write_root)}) {receipt_write})",
            network_rule,
        )
    )


def _sb(path: Path) -> str:
    return json.dumps(str(path))


def _sanitized_env(
    write_root: Path,
    extra: Mapping[str, str],
    internal: Mapping[str, str] | None = None,
) -> dict[str, str]:
    env = {
        "HOME": str(write_root / "home"),
        "TMPDIR": str(write_root / "tmp"),
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
    }
    reserved = {
        "HOME",
        "PATH",
        "PYTHONDONTWRITEBYTECODE",
        "PYTHONHOME",
        "PYTHONNOUSERSITE",
        "PYTHONPATH",
        "TMPDIR",
        "__PYVENV_LAUNCHER__",
    }
    for key, value in extra.items():
        if not key or "\x00" in key or "=" in key:
            raise ConfinementError(f"invalid environment key: {key!r}")
        if key in reserved or key.startswith(("DYLD_", "LD_", "PYTHON")):
            raise ConfinementError(f"reserved environment key: {key}")
        env[str(key)] = str(value)
    env.update({str(key): str(value) for key, value in (internal or {}).items()})
    return env


def _prepare_completion_receipt(write_root: Path) -> _CompletionReceipt:
    """Install a trusted wrapper that acknowledges regained test-runner control."""
    token = secrets.token_hex(32)
    control_dir = write_root.parent / (f".piranha-control-{write_root.name}-{secrets.token_hex(8)}")
    try:
        control_dir.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise ConfinementError(
            f"completion control directory already exists: {control_dir}"
        ) from exc
    receipt_path = control_dir / "receipt.txt"
    runner = control_dir / "runner.py"
    runner_source = (
        "import os as _os\n"
        "import runpy as _runpy\n"
        "import sys as _sys\n"
        f"_PATH = {str(receipt_path)!r}\n"
        f"_TOKEN = {token!r}\n"
        "def _emit():\n"
        "    flags = _os.O_WRONLY | _os.O_TRUNC\n"
        "    if hasattr(_os, 'O_NOFOLLOW'):\n"
        "        flags |= _os.O_NOFOLLOW\n"
        "    fd = _os.open(_PATH, flags, 0o600)\n"
        "    try:\n"
        "        _os.write(fd, _TOKEN.encode('ascii'))\n"
        "    finally:\n"
        "        _os.close(fd)\n"
        "def _execute(args):\n"
        "    if not args:\n"
        "        raise RuntimeError('missing Python test target')\n"
        "    _sys.path.insert(0, _os.getcwd())\n"
        "    if args[0] == '-m' and len(args) >= 2:\n"
        "        if args[1] == 'pytest':\n"
        "            import pytest as _pytest\n"
        "            code = _pytest.main(args[2:])\n"
        "            if code:\n"
        "                raise SystemExit(code)\n"
        "            return\n"
        "        _sys.argv = [args[1], *args[2:]]\n"
        "        _runpy.run_module(args[1], run_name='__main__', alter_sys=True)\n"
        "        return\n"
        "    if args[0] == '-c' and len(args) >= 2:\n"
        "        _sys.argv = ['-c', *args[2:]]\n"
        "        exec(compile(args[1], '<string>', 'exec'), {'__name__': '__main__'})\n"
        "        return\n"
        "    if args[0].startswith('-'):\n"
        "        raise RuntimeError('unsupported Python test-runner option')\n"
        "    _sys.argv = list(args)\n"
        "    _runpy.run_path(args[0], run_name='__main__')\n"
        "try:\n"
        "    _execute(_sys.argv[1:])\n"
        "except SystemExit as _exit:\n"
        "    if _exit.code not in (None, 0):\n"
        "        _emit()\n"
        "    raise\n"
        "except BaseException:\n"
        "    _emit()\n"
        "    raise\n"
        "else:\n"
        "    _emit()\n"
    )
    try:
        receipt_path.touch(mode=0o600, exist_ok=False)
        runner.write_text(runner_source, encoding="utf-8")
        runner.chmod(0o400)
        control_dir.chmod(0o500)
    except OSError as exc:
        raise ConfinementError(f"could not prepare completion receipt: {exc}") from exc
    return _CompletionReceipt(
        control_dir=control_dir,
        path=receipt_path,
        token=token,
        runner=runner,
    )


def _verify_completion_receipt(receipt: _CompletionReceipt, *, stderr: str = "") -> None:
    try:
        info = receipt.path.lstat()
    except FileNotFoundError as exc:
        diagnostic = stderr.strip()[-500:]
        suffix = f"; runtime stderr: {diagnostic}" if diagnostic else ""
        raise ConfinementError(
            "runtime exited without the independent completion receipt" + suffix
        ) from exc
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ConfinementError("runtime completion receipt is not a single regular file")
    try:
        value = receipt.path.read_text(encoding="ascii")
    except (OSError, UnicodeError) as exc:
        raise ConfinementError(f"could not verify runtime completion receipt: {exc}") from exc
    if value != receipt.token:
        raise ConfinementError("runtime completion receipt did not authenticate")


def _cleanup_completion_receipt(receipt: _CompletionReceipt) -> None:
    """Best-effort removal of the per-run control artifacts after supervision."""
    try:
        receipt.control_dir.chmod(0o700)
    except OSError:
        return
    for path in (receipt.runner, receipt.path):
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            return
    try:
        receipt.control_dir.rmdir()
    except OSError:
        pass


def _supervise_process(
    process: subprocess.Popen[bytes],
    *,
    command: list[str],
    timeout_s: float,
    write_root: Path,
    stdout_file,
    stderr_file,
    policy: ConfinementPolicy,
) -> None:
    try:
        _supervise_process_inner(
            process,
            command=command,
            timeout_s=timeout_s,
            write_root=write_root,
            stdout_file=stdout_file,
            stderr_file=stderr_file,
            policy=policy,
        )
    except BaseException:
        if process.poll() is None:
            _terminate_and_wait(process)
        raise


def _supervise_process_inner(
    process: subprocess.Popen[bytes],
    *,
    command: list[str],
    timeout_s: float,
    write_root: Path,
    stdout_file,
    stderr_file,
    policy: ConfinementPolicy,
) -> None:
    deadline = time.monotonic() + timeout_s
    next_rss_check = 0.0
    while process.poll() is None:
        now = time.monotonic()
        if now >= deadline:
            _terminate_and_wait(process)
            output = _read_bounded_output(stdout_file, policy.max_output_bytes)
            error = _read_bounded_output(stderr_file, policy.max_output_bytes)
            raise subprocess.TimeoutExpired(
                command,
                timeout_s,
                output=output,
                stderr=error,
            )
        output_bytes = (
            os.fstat(stdout_file.fileno()).st_size + os.fstat(stderr_file.fileno()).st_size
        )
        if output_bytes > policy.max_output_bytes:
            _terminate_and_wait(process)
            raise ConfinementError(f"confined output exceeded {policy.max_output_bytes} bytes")
        written_bytes, written_files = _tree_usage(
            write_root,
            max_bytes=policy.max_total_write_bytes,
            max_entries=policy.max_write_files,
            deadline=deadline,
        )
        if written_bytes > policy.max_total_write_bytes:
            _terminate_and_wait(process)
            raise ConfinementError(
                f"confined writable tree exceeded {policy.max_total_write_bytes} bytes"
            )
        if written_files > policy.max_write_files:
            _terminate_and_wait(process)
            raise ConfinementError(
                f"confined writable tree exceeded {policy.max_write_files} entries"
            )
        if now >= next_rss_check:
            rss = _rss_bytes(process.pid)
            if rss is not None and rss > policy.max_memory_mb * 1024 * 1024:
                _terminate_and_wait(process)
                raise ConfinementError(
                    f"confined resident memory exceeded {policy.max_memory_mb} MiB"
                )
            next_rss_check = now + 0.02
        time.sleep(0.02)
    process.wait()
    output_bytes = os.fstat(stdout_file.fileno()).st_size + os.fstat(stderr_file.fileno()).st_size
    if output_bytes > policy.max_output_bytes:
        raise ConfinementError(f"confined output exceeded {policy.max_output_bytes} bytes")
    written_bytes, written_files = _tree_usage(
        write_root,
        max_bytes=policy.max_total_write_bytes,
        max_entries=policy.max_write_files,
    )
    if written_bytes > policy.max_total_write_bytes:
        raise ConfinementError(
            f"confined writable tree exceeded {policy.max_total_write_bytes} bytes"
        )
    if written_files > policy.max_write_files:
        raise ConfinementError(f"confined writable tree exceeded {policy.max_write_files} entries")


def _terminate_and_wait(process: subprocess.Popen[bytes]) -> None:
    _kill_process_group(process.pid)
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _read_bounded_output(stream, max_bytes: int) -> str:
    stream.flush()
    stream.seek(0)
    data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ConfinementError(f"confined output exceeded {max_bytes} bytes")
    return data.decode("utf-8", errors="replace")


def _tree_usage(
    root: Path,
    *,
    max_bytes: int | None = None,
    max_entries: int | None = None,
    deadline: float | None = None,
) -> tuple[int, int]:
    """Boundedly count bytes and entries without following symlinks."""
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    total_bytes = 0
    total_entries = 0
    pending = [root]
    while pending:
        if deadline is not None and time.monotonic() >= deadline:
            raise ConfinementError("writable-tree inspection reached the runtime deadline")
        directory = pending.pop()
        try:
            directory_fd = os.open(directory, flags)
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise ConfinementError(f"unsafe directory in confined write root: {directory}") from exc
        try:
            with os.scandir(directory_fd) as entries:
                for entry in entries:
                    if deadline is not None and time.monotonic() >= deadline:
                        raise ConfinementError(
                            "writable-tree inspection reached the runtime deadline"
                        )
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    total_entries += 1
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(directory / entry.name)
                    elif stat.S_ISREG(info.st_mode):
                        total_bytes += info.st_size
                    if max_entries is not None and total_entries > max_entries:
                        return total_bytes, total_entries
                    if max_bytes is not None and total_bytes > max_bytes:
                        return total_bytes, total_entries
        except ConfinementError:
            raise
        except OSError as exc:
            raise ConfinementError(f"could not inspect confined writable tree: {exc}") from exc
        finally:
            os.close(directory_fd)
    return total_bytes, total_entries


def _rss_bytes(pid: int) -> int | None:
    """Read resident memory from the reviewed macOS system process table."""
    try:
        completed = subprocess.run(  # noqa: S603
            ["/bin/ps", "-o", "rss=", "-p", str(pid)],
            capture_output=True,
            text=True,
            timeout=0.5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ConfinementError(f"could not supervise confined resident memory: {exc}") from exc
    if completed.returncode != 0:
        return None
    value = completed.stdout.strip()
    if not value:
        return None
    try:
        return int(value.splitlines()[-1].strip()) * 1024
    except ValueError as exc:
        raise ConfinementError("could not parse confined resident memory") from exc


def _resource_limiter(policy: ConfinementPolicy, timeout_s: float):
    def _limit() -> None:
        memory = max(64, policy.max_memory_mb) * 1024 * 1024
        file_size = max(1024, policy.max_file_bytes)
        open_files = max(16, policy.max_open_files)
        cpu_seconds = max(1, int(timeout_s) + 1)
        for name, value in (
            ("RLIMIT_AS", memory),
            ("RLIMIT_DATA", memory),
            ("RLIMIT_RSS", memory),
            ("RLIMIT_FSIZE", min(file_size, max(1024, policy.max_output_bytes))),
            ("RLIMIT_NOFILE", open_files),
            ("RLIMIT_CPU", cpu_seconds),
        ):
            if sys.platform == "darwin" and name in {
                "RLIMIT_AS",
                "RLIMIT_DATA",
                "RLIMIT_RSS",
            }:
                # macOS either accounts CPython's large reserved VM regions or
                # rejects these three memory-limit updates. Resident memory is
                # instead sampled and enforced by the supervising parent.
                continue
            limit = getattr(resource, name, None)
            if limit is None:
                continue
            resource.setrlimit(limit, (value, value))

    return _limit


def _kill_process_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
