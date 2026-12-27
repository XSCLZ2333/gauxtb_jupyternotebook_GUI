"""Run Gaussian in a workspace and stream incremental output events."""

import logging
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from .chemistry import _GAUSSIAN_NUMBER, _POINT_MARKER, _OrientationParser, _gaussian_float, atoms_to_xyz
from .env import resolve_gaussian_path
from .files import SCRATCH_DIR_NAME

_LOG = logging.getLogger(__name__)
_ENERGY = re.compile(rf"^\s*(?:SCF Done:.*?=\s*|Energy\s*=\s*)({_GAUSSIAN_NUMBER})")
_CONVERGENCE = re.compile(
    rf"^\s*(Maximum|RMS)\s+(Force|Displacement)\s+({_GAUSSIAN_NUMBER})"
    rf"\s+({_GAUSSIAN_NUMBER})\s+(YES|NO)\b", re.IGNORECASE
)
_CRITERIA = ["max_force", "rms_force", "max_disp", "rms_disp"]

if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    _KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _WIN_CREATE_FILE = _KERNEL32.CreateFileW
    _WIN_CREATE_FILE.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    _WIN_CREATE_FILE.restype = wintypes.HANDLE
    _WIN_CLOSE_HANDLE = _KERNEL32.CloseHandle
    _WIN_CLOSE_HANDLE.argtypes = [wintypes.HANDLE]
    _WIN_CLOSE_HANDLE.restype = wintypes.BOOL
    _WIN_INVALID_HANDLE = ctypes.c_void_p(-1).value
    _WIN_GENERIC_READ = 0x80000000
    _WIN_FILE_SHARE_ALL = 0x00000001 | 0x00000002 | 0x00000004  # READ | WRITE | DELETE
    _WIN_OPEN_EXISTING = 3
    _WIN_FILE_ATTRIBUTE_NORMAL = 0x00000080


def _open_shared_read(path: Path):
    """Open a file for reading with full sharing flags on Windows so G16W links are never blocked."""
    if os.name != "nt":
        return path.open("rb")
    handle = _WIN_CREATE_FILE(
        str(path), _WIN_GENERIC_READ, _WIN_FILE_SHARE_ALL, None,
        _WIN_OPEN_EXISTING, _WIN_FILE_ATTRIBUTE_NORMAL, None,
    )
    if handle == _WIN_INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        _WIN_CLOSE_HANDLE(handle)
        raise
    try:
        return os.fdopen(fd, "rb")
    except Exception:
        os.close(fd)
        raise


def find_g16(g16_path: str | None = None, gaussian_path: str = "") -> str | None:
    """Prefer the caller's selected executable over configuration and PATH."""
    if g16_path:
        return resolve_gaussian_path(g16_path)
    return resolve_gaussian_path(gaussian_path)


def _check_gaussian_termination(out_path: Path) -> tuple[bool, str]:
    """Check Gaussian termination markers while allowing wrappers with no Gaussian log."""
    try:
        with Path(out_path).open("rb") as stream:
            head = stream.read(4096)
            size = stream.seek(0, os.SEEK_END)
            stream.seek(max(0, size - 65536))
            tail = stream.read()
    except OSError:
        return True, ""

    if b"Error termination" in tail:
        return False, "Gaussian output contains 'Error termination'"
    if b"Entering Gaussian System" in head and b"Normal termination" not in tail:
        return False, "Gaussian output is missing 'Normal termination'"
    return True, ""


def _build_gaussian_env(g16_path: str | None = None, scratch_dir: str | None = None) -> dict[str, str]:
    env = os.environ.copy()
    # Resolving the executable symlink would lose the active virtualenv's bin directory.
    python_dir = Path(sys.executable).absolute().parent
    extra = [str(python_dir)]
    for relative in ("Scripts", "Library/bin"):
        candidate = python_dir / relative
        if candidate.is_dir():
            extra.append(str(candidate))
    if g16_path:
        gaussian_dir = str(Path(g16_path).expanduser().absolute().parent)
        env["GAUSS_EXEDIR"] = gaussian_dir
        extra.append(gaussian_dir)
    if scratch_dir:
        scratch = Path(scratch_dir).expanduser().absolute()
        scratch.mkdir(parents=True, exist_ok=True)
        env["GAUSS_SCRDIR"] = str(scratch)
    inherited = env["PATH"].split(os.pathsep) if env.get("PATH") else []
    env["PATH"] = os.pathsep.join(dict.fromkeys(extra + inherited))
    return env


class OutProgressParser:
    """Convert successive complete Gaussian output lines into structured events."""

    def __init__(self):
        self._orientation = _OrientationParser()
        self._energy = None
        self._convergence: dict[str, dict] = {}
        self._step = 0

    def feed_lines(self, lines: list[str]) -> list[dict]:
        events = []
        for line in lines:
            orientation = self._orientation.feed_line(line)
            if orientation:
                _, atoms = orientation
                events.append({"type": "structure", "xyz": atoms_to_xyz(atoms), "atom_count": len(atoms)})

            if match := _ENERGY.match(line):
                self._energy = _gaussian_float(match[1])
                self._convergence.clear()
            if match := _CONVERGENCE.match(line):
                stat, quantity, value, threshold, converged = match.groups()
                prefix = "max" if stat.lower() == "maximum" else "rms"
                key = f"{prefix}_{'force' if quantity.lower() == 'force' else 'disp'}"
                if key == _CRITERIA[0]:
                    self._convergence.clear()
                if len(self._convergence) < len(_CRITERIA) and key == _CRITERIA[len(self._convergence)]:
                    self._convergence[key] = {
                        "value": _gaussian_float(value),
                        "threshold": _gaussian_float(threshold),
                        "ok": converged.upper() == "YES",
                    }
                else:
                    self._convergence.clear()
                if len(self._convergence) == len(_CRITERIA):
                    self._step += 1
                    events.append({
                        "type": "step",
                        "kind": "opt",
                        "step": self._step,
                        "energy_ha": self._energy,
                        "convergence": self._convergence,
                        "converged_count": sum(criterion["ok"] for criterion in self._convergence.values()),
                    })
                    self._convergence = {}
            if match := _POINT_MARKER.search(line):
                self._convergence.clear()
                events.append({"type": "step", "kind": "irc", "path": int(match[2]), "point": int(match[1])})
            stripped = line.strip()
            if stripped.startswith(("Normal termination", "Error termination")):
                level = "error" if stripped.startswith("Error") else "info"
                events.append({"type": "log", "level": level, "message": stripped})
                self._energy = None
                self._convergence.clear()
        return events


def _notify(callback, value) -> None:
    if callback is not None:
        try:
            callback(value)
        except Exception:
            _LOG.exception("Gaussian callback failed")


class OutTailWatcher:
    """Read only appended bytes, buffering a partial line until it is complete."""

    def __init__(
        self,
        out_path: Path,
        event_callback,
        poll_interval: float = 1.0,
        quiet_window: float | None = None,
    ):
        self._path = Path(out_path)
        self._callback = event_callback
        self._poll_interval = max(0.01, poll_interval)
        # Windows G16W closes/reopens .out between links; wait for writes to settle before reading.
        self._quiet_window = (0.6 if os.name == "nt" else 0.0) if quiet_window is None else max(0.0, quiet_window)
        self._stop = threading.Event()
        self._thread = None
        self._parser = OutProgressParser()
        self._offset = 0
        self._identity = None
        self._mtime = None
        self._anchor = b""
        self._partial = b""
        self._pending_structure = None
        self._structure_time = -float("inf")
        self._deferred_poll = False
        self._seen_change_sig = None
        self._seen_change_at = 0.0

    def _skip_existing_output(self) -> None:
        """Start a new submission without replaying a previous run's output."""
        try:
            with _open_shared_read(self._path) as stream:
                stat = os.fstat(stream.fileno())
                self._offset = stat.st_size
                self._identity = (stat.st_dev, stat.st_ino)
                self._mtime = stat.st_mtime_ns
                stream.seek(max(0, self._offset - 64))
                self._anchor = stream.read(64)
        except OSError:
            pass

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="gaussian-out-tail", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join()

    def _run(self) -> None:
        while not self._stop.is_set():
            self._drain()
            wait_for = (
                min(self._poll_interval, max(0.05, self._quiet_window))
                if self._deferred_poll else self._poll_interval
            )
            self._stop.wait(wait_for)
        self._drain(final=True)

    def _publish_structure(self) -> None:
        if self._pending_structure is not None:
            _notify(self._callback, self._pending_structure)
            self._pending_structure = None
            self._structure_time = time.monotonic()

    def _drain(self, final: bool = False) -> None:
        self._deferred_poll = False
        appended = b""
        try:
            # Query metadata first so idle ticks never open a file handle.
            pre_stat = self._path.stat()
            pre_identity = (pre_stat.st_dev, pre_stat.st_ino)
            unchanged = (
                self._identity is not None
                and pre_identity == self._identity
                and pre_stat.st_size == self._offset
                and pre_stat.st_mtime_ns == self._mtime
            )
            should_read = final or not unchanged
            if should_read and not final and self._quiet_window > 0:
                now_wall = time.time()
                now_mono = time.monotonic()
                sig = (pre_identity, pre_stat.st_size, pre_stat.st_mtime_ns)
                if sig != self._seen_change_sig:
                    self._seen_change_sig = sig
                    self._seen_change_at = now_mono
                age = now_wall - pre_stat.st_mtime
                quiet_elapsed = (now_mono - self._seen_change_at) if age < -1.0 else age
                if quiet_elapsed < self._quiet_window:
                    self._deferred_poll = True
                    should_read = False

            if should_read:
                with _open_shared_read(self._path) as stream:
                    stat = os.fstat(stream.fileno())
                    identity = (stat.st_dev, stat.st_ino)
                    stream.seek(max(0, self._offset - len(self._anchor)))
                    previous = stream.read(len(self._anchor))
                    if self._identity is not None and (
                        identity != self._identity
                        or stat.st_size < self._offset
                        or previous != self._anchor
                        or (stat.st_size == self._offset and stat.st_mtime_ns != self._mtime)
                    ):
                        self._offset = 0
                        self._anchor = self._partial = b""
                        self._parser = OutProgressParser()
                        self._pending_structure = None
                        self._structure_time = -float("inf")
                    self._identity = identity
                    self._mtime = stat.st_mtime_ns
                    stream.seek(self._offset)
                    appended = stream.read(stat.st_size - self._offset)
                    self._offset += len(appended)
                    self._anchor = (self._anchor + appended)[-64:]
        except OSError:
            appended = b""

        lines = (self._partial + appended).split(b"\n")
        self._partial = b"" if final else lines.pop()
        for event in self._parser.feed_lines([line.decode("utf-8", errors="replace") for line in lines]):
            if event["type"] == "structure":
                self._pending_structure = event
                if time.monotonic() - self._structure_time >= 1.5:
                    self._publish_structure()
            else:
                if event["type"] in {"step", "log"}:
                    self._publish_structure()
                _notify(self._callback, event)
        if final or time.monotonic() - self._structure_time >= 1.5:
            self._publish_structure()


def _terminate_process(process: subprocess.Popen) -> None:
    """Terminate the Gaussian process group and escalate after a short grace period."""
    if os.name != "nt":
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=3)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            pass
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif process.poll() is None:
        try:
            process.send_signal(signal.CTRL_BREAK_EVENT)
            process.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            # taskkill handles Gaussian link executables and external xTB children.
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3, check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
            if process.poll() is None:
                process.kill()
    process.wait()


def _drain_stdout(stream, callback) -> None:
    with stream:
        for line in stream:
            _notify(callback, line.rstrip())


def submit_gaussian(
    gjf_path: str,
    output_dir: str = "",
    g16_path: str | None = None,
    gaussian_path: str = "",
    timeout: int | None = None,
    working_dir: str | None = None,
    cancel_event: threading.Event | None = None,
    progress_callback=None,
    output_callback=None,
    progress_event_callback=None,
    poll_interval: float = 1.0,
) -> tuple[bool, str, str]:
    """Run Gaussian synchronously and return (success, message, output path)."""
    gjf = Path(gjf_path).expanduser()
    cwd = Path(working_dir).expanduser().resolve() if working_dir else gjf.absolute().parent.resolve()
    if working_dir and not gjf.is_absolute() and (cwd / gjf).is_file():
        gjf = cwd / gjf
    gjf = gjf.absolute()
    if not gjf.is_file():
        return False, f"GJF file not found: {gjf_path}", ""
    if not cwd.is_dir():
        return False, f"Working directory not found: {cwd}", ""
    executable = find_g16(g16_path, gaussian_path)
    if executable is None:
        return False, "[ERROR] g16 not found. Select the executable or add Gaussian to PATH.", ""

    out_dir = Path(output_dir).expanduser().resolve() if output_dir else cwd
    out_path = out_dir / f"{gjf.stem}.out"
    cmd = [str(Path(executable).absolute()), str(gjf), str(out_path)]
    cancel = cancel_event if cancel_event is not None else threading.Event()
    ok = False
    process = reader = watcher = None
    message = "[CANCELLED] Calculation cancelled"
    try:
        if not cancel.is_set():
            out_dir.mkdir(parents=True, exist_ok=True)
            scratch = cwd / SCRATCH_DIR_NAME
            if scratch.resolve() != scratch:
                raise OSError(f"Scratch directory must be inside the working directory: {scratch}")
            if out_path.is_symlink():
                raise OSError(f"Output file is a symbolic link: {out_path}")
            env = _build_gaussian_env(cmd[0], scratch)
            if progress_event_callback is not None:
                watcher = OutTailWatcher(out_path, progress_event_callback, poll_interval)
                watcher._skip_existing_output()
            _notify(progress_callback, f"Submitting job: {' '.join(cmd)}")
            process = subprocess.Popen(
                cmd,
                cwd=cwd,
                env=env,
                stdout=subprocess.PIPE if output_callback is not None else subprocess.DEVNULL,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                start_new_session=os.name != "nt",
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
            )
            deadline = None if timeout is None else time.monotonic() + timeout
            if watcher is not None:
                watcher.start()
            if process.stdout is not None:
                reader = threading.Thread(target=_drain_stdout, args=(process.stdout, output_callback), daemon=True)
                reader.start()

            while process.poll() is None:
                if cancel.is_set():
                    _terminate_process(process)
                    break
                wait_time = 0.1
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        message = f"[TIMEOUT] Calculation timed out ({timeout}s)"
                        _terminate_process(process)
                        break
                    wait_time = min(wait_time, remaining)
                cancel.wait(wait_time)
            else:
                if process.returncode == 0:
                    ok, reason = _check_gaussian_termination(out_path)
                    message = f"[OK] Calculation completed -> {out_path}" if ok else (
                        f"[WARN] g16 exited with code 0, but {reason}\n   Output: {out_path}"
                    )
                else:
                    message = f"[WARN] g16 exited with non-zero code: {process.returncode}\n   Output: {out_path}"
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        message = f"[ERROR] Execution failed: {exc}"
    finally:
        if process is not None and process.poll() is None:
            _terminate_process(process)
        if reader is not None:
            reader.join(timeout=1)
        if watcher is not None:
            watcher.stop()

    _notify(progress_callback, message)
    return ok, message, str(out_path)
