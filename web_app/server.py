"""FastAPI workbench for local Gaussian and GauXTB calculations."""

import argparse
import asyncio
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from collections import deque
from contextlib import aclosing, asynccontextmanager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from urllib.request import urlopen
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from gauxtb_core import ase_tools, env, files, gjf, irc, prefs, runner

_LOG = logging.getLogger(__name__)
_STATIC_DIR = Path(__file__).resolve().parent / "static"
_VENDOR_NAME = "3Dmol-min.js"
_VENDOR_URL = "https://3Dmol.org/build/3Dmol-min.js"
_GAUXTB_STAGES = ("ts", "irc", "organize", "dft_ts")
_GAUXTB_ROUTE = "#p opt(nomicro,calcall,ts,noeigen) external='python runxtb.py'"
_GAUXTB_NPROC = "1"
_HEARTBEAT_SECONDS = 10


class DetectRequest(BaseModel):
    g16_override: str = ""
    persist: bool = False
    clear_saved: bool = False


class BrowseRequest(BaseModel):
    kind: Literal["dir", "gjf", "out", "g16"]
    initial_dir: str = ""


class GJFRequest(BaseModel):
    gjf_path: str


class HeaderFields(BaseModel):
    mem: str | None = None
    nproc: str | int | None = None
    chk: str | None = None
    route: str | None = None


class EditRequest(GJFRequest, HeaderFields):
    backup: bool = True
    mode: Literal["normal", "gauxtb"] = "normal"


class SubmitRequest(GJFRequest, HeaderFields):
    mode: Literal["normal", "gauxtb"]
    working_dir: str
    output_dir: str = ""
    g16_override: str = ""


class OrganizeRequest(BaseModel):
    working_dir: str
    output_dir: str = ""
    base_name: str
    g16_override: str = ""


class ConvertRequest(BaseModel):
    out_path: str
    original_gjf: str = ""
    output_dir: str = ""
    target: Literal["auto", "irc", "dft_ts"] = "auto"
    mem: str = "30GB"
    nproc: str | int = "20"
    method: str = "B3LYP"
    basis: str = "def2svp"


def _absolute_path(value: str, relative_to: Path | None = None) -> Path:
    if not value.strip():
        raise HTTPException(400, "A path is required.")
    try:
        path = Path(value).expanduser()
        return ((relative_to or Path.cwd()) / path).absolute()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, f"Invalid path: {value}") from exc


def _existing_file(value: str, suffix: str = "", relative_to: Path | None = None) -> Path:
    path = _absolute_path(value, relative_to)
    if not path.is_file():
        raise HTTPException(404, f"File not found: {path}")
    if suffix and path.suffix.lower() != suffix:
        raise HTTPException(400, f"Expected a {suffix} file: {path.name}")
    return path


def _working_directory(value: str) -> Path:
    path = _absolute_path(value)
    if not path.is_dir():
        raise HTTPException(404, f"Working directory not found: {path}")
    return path.resolve()


def _effective_override(override: str, saved: str) -> str:
    return override.strip() or saved


def _resolve_g16(selection: str) -> str | None:
    try:
        return runner.find_g16(gaussian_path=selection)
    except (OSError, RuntimeError, ValueError):
        return None


def _environment(override: str = "") -> dict:
    saved = prefs.load_prefs()["g16_path"]
    effective = _effective_override(override, saved)
    try:
        diagnostics = env.collect_environment_info(effective)
    except (OSError, RuntimeError, ValueError):
        if not effective:
            raise
        # A directory is always an invalid override and suppresses core PATH lookup.
        diagnostics = env.collect_environment_info(str(_STATIC_DIR.parent))
    return {**diagnostics, "override_g16": effective, "saved_g16": saved}


def _gaussian_executable(override: str) -> str | None:
    selected = _effective_override(override, prefs.load_prefs()["g16_path"])
    return _resolve_g16(selected)


def _header_values(request: HeaderFields, current: dict) -> dict:
    return {
        "mem": request.mem or current["mem"] or "30GB",
        "nproc": str(request.nproc or current["nproc"] or "20"),
        "chk_name": current["chk"] if request.chk is None else request.chk,
        "route_line": request.route if request.route is not None else current["route"],
    }


def _checkpoint_path(working_dir: Path, name: str, base_name: str) -> Path:
    name = name.strip().strip("\"'") or base_name
    if not name.lower().endswith(".chk"):
        name += ".chk"
    return (working_dir / name).resolve()


def _verify_checkpoints(input_path: Path, work: Path) -> None:
    # The header helper returns just the first Link1 step.
    with input_path.open(encoding="utf-8-sig", errors="replace") as stream:
        for line in stream:
            directive, separator, value = line.strip().partition("=")
            if (
                separator and directive.strip().lower() == "%chk"
                and not _checkpoint_path(work, value, input_path.stem).is_relative_to(work)
            ):
                raise ValueError("Gaussian checkpoints must stay inside the working directory.")


def _check_cancel(cancel: threading.Event) -> None:
    if cancel.is_set():
        raise _JobCancelled


def _run_formchk(
    executable: str | None,
    working_dir: Path,
    checkpoint: Path,
    output: Path,
    cancel: threading.Event,
    log,
) -> bool:
    if not checkpoint.resolve().is_relative_to(working_dir) or not checkpoint.is_file():
        return False
    formchk = env.resolve_formchk_path(executable)
    if not formchk:
        log("formchk was not found. The checkpoint can still be archived.")
        return False

    try:
        with tempfile.TemporaryDirectory(dir=working_dir) as temporary_dir:
            temporary = Path(temporary_dir) / output.name
            with subprocess.Popen(
                [str(Path(formchk).absolute()), str(checkpoint), str(temporary)],
                cwd=working_dir,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ) as process:
                deadline = time.monotonic() + 60
                while process.poll() is None:
                    if cancel.wait(0.1) or time.monotonic() >= deadline:
                        process.kill()
                        _check_cancel(cancel)
                        raise TimeoutError("formchk timed out")
                if process.returncode or not temporary.is_file() or not temporary.stat().st_size:
                    raise OSError(f"formchk did not produce a formatted checkpoint (exit {process.returncode})")
            _check_cancel(cancel)
            temporary.replace(output)
        return True
    except OSError as exc:
        log(f"Could not format {checkpoint.name}: {exc}")
        return False


def _organize_outputs(
    work: Path,
    output_dir: Path | None,
    base_name: str,
    executable: str | None,
    cancel: threading.Event,
    log,
    checkpoint: Path | None = None,
) -> tuple[dict, str]:
    _check_cancel(cancel)
    checkpoint = checkpoint or work / f"{base_name}.chk"
    fchk_created = _run_formchk(
        executable, work, checkpoint, work / f"{base_name}.fchk", cancel, log,
    )
    _check_cancel(cancel)
    ok, message, moved = files.auto_organize_outputs(
        str(work), str(output_dir) if output_dir else "", base_name,
    )
    log(message)
    error = message if any(line.startswith("[ERROR]") for line in message.splitlines()) else ""
    archive = (output_dir or work / "outputs") / base_name
    # The core archiver collects by stem. A custom %chk may use another name or directory.
    if (
        not error and checkpoint.is_file() and checkpoint.parent != archive.resolve()
        and (checkpoint.parent != work or checkpoint.stem != base_name)
    ):
        _check_cancel(cancel)
        try:
            moved.append(str(_move_to_directory(checkpoint, archive)))
            ok = True
        except OSError as exc:
            error = str(exc)
            log(error)
    return {"ok": ok and not error, "moved": moved, "fchk_created": fchk_created}, error


def _cleanup_workspace(work: Path, cancel: threading.Event) -> int:
    _check_cancel(cancel)
    return files.cleanup_intermediate_files(str(work)) + int(files.cleanup_scratch_dir(str(work)))


def _move_to_directory(output: Path, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / output.name
    counter = 1
    while target.exists() or target.is_symlink():
        target = destination / f"{output.stem}_{counter}{output.suffix}"
        counter += 1
    return Path(shutil.move(output, target))


def _output_stamp(path: Path) -> tuple[int, int, int, int] | None:
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


class _JobCancelled(Exception):
    """Leave the current job without entering further stages."""


@dataclass
class _Job:
    mode: str
    work: Path
    input_path: Path
    archive: Path | None
    executable: str
    checkpoint: Path
    header_update: dict | None
    dft_nproc: str = "20"


class _EventStream(StreamingResponse):
    async def stream_response(self, send):
        # Close the generator even when a disconnect interrupts sending a chunk.
        async with aclosing(self.body_iterator):
            await super().stream_response(send)


class JobManager:
    """Own one worker, its status, and a bounded history of SSE events."""

    def __init__(self):
        self._lock = threading.Lock()
        self._worker = None
        self._cancel = threading.Event()
        self._closing = False
        self._organizing = False
        self._events = deque(maxlen=500)
        self._event_id = 0
        self._listeners: dict[asyncio.Event, asyncio.AbstractEventLoop] = {}
        self._state = {
            "running": False, "job_id": "", "mode": "", "stage": "", "stages": {},
            "out_path": "", "irc_out_path": "", "dft_ts_gjf": "", "last_error": "",
            "latest_step": None, "latest_structure": None,
        }

    def _snapshot(self) -> dict:
        return {**self._state, "stages": self._state["stages"].copy()}

    def status(self) -> dict:
        with self._lock:
            return self._snapshot()

    def _wake_streams(self) -> None:
        for wake, loop in self._listeners.items():
            try:
                loop.call_soon_threadsafe(wake.set)
            except RuntimeError:
                if not loop.is_closed():
                    raise

    def _record(self, kind: str, payload: dict) -> None:
        self._event_id += 1
        payload = {**payload, "type": kind, "job_id": self._state["job_id"]}
        self._events.append((self._event_id, kind, payload))
        self._wake_streams()

    def _publish(self, job_id: str, kind: str, /, **payload) -> None:
        with self._lock:
            if job_id != self._state["job_id"] or not self._state["running"]:
                return
            if kind in {"step", "structure"}:
                self._state[f"latest_{kind}"] = {**payload, "type": kind}
            self._record(kind, payload)

    def _require_idle(self) -> None:
        if self._closing:
            raise HTTPException(503, "The server is shutting down.")
        if self._state["running"] or self._organizing:
            raise HTTPException(409, "A calculation or workspace cleanup is already in progress.")

    @contextmanager
    def organize_manually(self):
        with self._lock:
            self._require_idle()
            self._organizing = True
        try:
            yield
        finally:
            with self._lock:
                self._organizing = False

    def submit(self, request: SubmitRequest) -> str:
        with self._lock:
            self._require_idle()
            work = _working_directory(request.working_dir)
            path = _existing_file(request.gjf_path, ".gjf", work)
            archive = _absolute_path(request.output_dir, work).resolve() if request.output_dir else None
            executable = _gaussian_executable(request.g16_override)
            if not executable:
                raise HTTPException(400, "g16 was not found. Select a valid executable in Environment.")

            current = gjf.read_gjf_header(str(path))
            dft_nproc = current["nproc"] if current["nproc"] and current["nproc"] != "1" else "20"
            if request.mode == "gauxtb":
                update = _header_values(request, current)
                update["route_line"] = _GAUXTB_ROUTE
                update["nproc"] = _GAUXTB_NPROC
            else:
                has_update = any(
                    getattr(request, field) is not None for field in ("mem", "nproc", "chk", "route")
                )
                update = _header_values(request, current) if has_update else None
            chk_name = update["chk_name"] if update else current["chk"]
            checkpoint = _checkpoint_path(work, chk_name, path.stem)
            if not checkpoint.is_relative_to(work):
                raise HTTPException(400, "The Gaussian checkpoint must be inside the working directory.")
            ts_stem = path.stem if path.stem.endswith("_TS") else f"{path.stem}_TS"
            if request.mode == "gauxtb" and checkpoint in {
                _checkpoint_path(work, "", f"{path.stem}_IRC"),
                _checkpoint_path(work, "", f"{ts_stem}_IRC"),
            }:
                raise HTTPException(400, "The selected checkpoint would be overwritten by the IRC stage.")

            prefs.save_prefs(last_working_dir=str(work))
            modes = _GAUXTB_STAGES if request.mode == "gauxtb" else ("normal",)
            job_id = uuid4().hex
            cancel = threading.Event()
            job = _Job(request.mode, work, path, archive, executable, checkpoint, update, dft_nproc)
            worker = threading.Thread(
                target=self._run, args=(job_id, job, cancel), name="gauxtb-job", daemon=True,
            )
            worker.start()
            self._worker = worker
            self._cancel = cancel
            self._state.update(
                running=True, job_id=job_id, mode=request.mode, stage=modes[0],
                stages=dict.fromkeys(modes, "pending"), out_path=str(work / f"{path.stem}.out"),
                irc_out_path="", dft_ts_gjf="", last_error="", latest_step=None, latest_structure=None,
            )
            return job_id

    def stop(self) -> str:
        with self._lock:
            if not self._state["running"]:
                return "idle"
            self._cancel.set()
            return "cancelled"

    def reopen(self) -> None:
        with self._lock:
            self._closing = False

    def close(self) -> threading.Thread | None:
        with self._lock:
            self._closing = True
            self._cancel.set()
            self._wake_streams()
            return self._worker

    def _start_stage(self, stage: str, **paths) -> None:
        with self._lock:
            _check_cancel(self._cancel)
            states = self._state["stages"]
            previous = self._state["stage"]
            if stage != previous:
                states[previous] = "completed"
            states[stage] = "running"
            self._state.update(stage=stage, **paths)
            self._record("stage", {**self._snapshot(), "status": "running"})

    def _run_gaussian(self, job: _Job, path: Path, job_id: str, cancel: threading.Event) -> Path:
        def progress_event(event: dict) -> None:
            kind = event["type"]
            self._publish(job_id, kind, **{key: value for key, value in event.items() if key != "type"})

        def log(message: str) -> None:
            self._publish(job_id, "log", level="info", message=message)

        _check_cancel(cancel)
        _verify_checkpoints(path, job.work)
        existing_output = _output_stamp(job.work / f"{path.stem}.out")
        ok, message, output = runner.submit_gaussian(
            str(path), output_dir=str(job.work), g16_path=job.executable, working_dir=str(job.work),
            cancel_event=cancel, progress_callback=log, output_callback=log,
            progress_event_callback=progress_event,
        )
        _check_cancel(cancel)
        if not ok:
            raise RuntimeError(message)
        output_path = Path(output)
        written_output = _output_stamp(output_path)
        if written_output is None or not written_output[1] or written_output == existing_output:
            raise RuntimeError(f"Gaussian did not write a new output file: {output_path}")
        return output_path

    def _run(self, job_id: str, job: _Job, cancel: threading.Event) -> None:
        def log(message: str) -> None:
            self._publish(job_id, "log", level="info", message=message)

        error = ""
        try:
            gauxtb = job.mode == "gauxtb"
            self._start_stage("ts" if gauxtb else "normal")
            if job.header_update is not None:
                ok, message, _ = gjf.modify_single_gjf(str(job.input_path), **job.header_update)
                if not ok:
                    raise RuntimeError(message)
                log(message)
            if gauxtb:
                _check_cancel(cancel)
                runxtb = files.ensure_runxtb(str(job.work))
                log(f"Ensured Gaussian external helper: {runxtb}")
            ts_out = self._run_gaussian(job, job.input_path, job_id, cancel)
            if gauxtb:
                if not ts_out.stem.endswith("_TS"):
                    renamed = ts_out.with_stem(f"{ts_out.stem}_TS")
                    if renamed.is_symlink():
                        raise ValueError(f"TS output destination is a symbolic link: {renamed}")
                    shutil.move(str(ts_out), str(renamed))
                    log(f"Renamed TS output: {ts_out.name} -> {renamed.name}")
                    ts_out = renamed
                    with self._lock:
                        self._state["out_path"] = str(ts_out)
                self._run_pipeline(job_id, job, cancel, ts_out, log)
            elif job.archive is not None and job.archive != job.work:
                _check_cancel(cancel)
                ts_out = _move_to_directory(ts_out, job.archive)
                with self._lock:
                    self._state["out_path"] = str(ts_out)
        except _JobCancelled:
            pass
        except (OSError, RuntimeError, ValueError) as exc:
            error = str(exc)
        except Exception as exc:
            _LOG.exception("Unexpected job failure")
            error = str(exc) or type(exc).__name__
        finally:
            with self._lock:
                status = "cancelled" if cancel.is_set() else "failed" if error else "completed"
                error = error if status == "failed" else ""
                self._state["stages"][self._state["stage"]] = status
                self._state.update(running=False, last_error=error)
                kind = "error" if error else "done"
                message = error or ("Calculation cancelled." if status == "cancelled" else "Calculation completed.")
                self._record(kind, {**self._snapshot(), "status": status, "message": message})

    def _run_pipeline(self, job_id: str, job: _Job, cancel: threading.Event, ts_out: Path, log) -> None:
        self._start_stage("irc")
        original = str(job.input_path)
        header = gjf.read_gjf_header(original)
        mem = header["mem"] or "30GB"
        irc_target = job.work / f"{ts_out.stem}_IRC.gjf"
        if irc_target.is_symlink():
            raise ValueError(f"IRC input destination is a symbolic link: {irc_target}")
        ok, message, irc_input = ase_tools.out_to_gjf(
            str(ts_out), output_dir=str(job.work), original_gjf=original, mem=mem, nproc=_GAUXTB_NPROC,
        )
        if not ok:
            raise RuntimeError(message)
        log(message)
        irc_input = Path(irc_input)
        runxtb = files.ensure_runxtb(str(job.work))
        log(f"Verified external helper for IRC: {runxtb}")
        irc_out = job.work / f"{irc_input.stem}.out"
        with self._lock:
            self._state["irc_out_path"] = str(irc_out)
        irc_out = self._run_gaussian(job, irc_input, job_id, cancel)

        self._start_stage("organize")
        base = job.input_path.stem
        archive_root = job.archive or (job.work / "outputs")
        archive_dir = archive_root / base
        archive_dir.mkdir(parents=True, exist_ok=True)

        # Format TS & IRC checkpoints before archiving.
        for checkpoint, stem in (
            (job.checkpoint, job.input_path.stem),
            (job.work / f"{irc_out.stem}.chk", irc_out.stem),
        ):
            _check_cancel(cancel)
            _run_formchk(
                job.executable, job.work, checkpoint, job.work / f"{stem}.fchk", cancel, log,
            )

        # Export IRC PNG curve and CSV energy table directly into the unified archive folder.
        trajectory = None
        try:
            _check_cancel(cancel)
            png_bytes, plot_info = irc.plot_irc_curve(str(irc_out), title=f"IRC: {base}")
            if png_bytes:
                png_file = archive_dir / f"{irc_out.stem}_irc_curve.png"
                png_file.write_bytes(png_bytes)
                log(f"Saved IRC curve PNG: {png_file.name}")
            else:
                log(f"[WARN] {plot_info}")
        except Exception as exc:
            log(f"[WARN] Could not save IRC PNG: {exc}")

        try:
            _check_cancel(cancel)
            trajectory = irc.extract_irc_trajectory(str(irc_out))
            csv_file = archive_dir / "irc_path_energy.csv"
            csv_file.write_bytes(irc.export_irc_csv(trajectory["frames"]))
            log(f"Saved IRC energy CSV: {csv_file.name}")
        except Exception as exc:
            log(f"[WARN] Could not export IRC CSV: {exc}")

        # Preserve original .gjf in workspace and archive a copy.
        _check_cancel(cancel)
        gjf_copy = archive_dir / job.input_path.name
        if job.input_path.resolve() != gjf_copy.resolve():
            shutil.copy2(job.input_path, gjf_copy)
            log(f"[COPY] {job.input_path.name} -> {gjf_copy}")

        # Move TS and IRC outputs, generated IRC .gjf, and checkpoints into the same archive folder.
        archived_ts_out = ts_out
        archived_irc_out = irc_out
        move_candidates: list[Path] = []
        seen_resolved: set[Path] = set()
        for stem in dict.fromkeys((base, ts_out.stem, irc_out.stem)):
            for path in files.collect_output_files(str(job.work), stem):
                resolved = path.resolve()
                if resolved not in seen_resolved:
                    seen_resolved.add(resolved)
                    move_candidates.append(path)
        for extra in (irc_input, job.checkpoint):
            if extra.is_file():
                resolved = extra.resolve()
                if resolved not in seen_resolved:
                    seen_resolved.add(resolved)
                    move_candidates.append(extra)

        ts_resolved = ts_out.resolve()
        irc_resolved = irc_out.resolve()
        for src in move_candidates:
            _check_cancel(cancel)
            src_resolved = src.resolve()
            if src.parent.resolve() == archive_dir.resolve():
                continue
            moved_path = _move_to_directory(src, archive_dir)
            log(f"[MOVE] {src.name} -> {moved_path}")
            if src_resolved == ts_resolved:
                archived_ts_out = moved_path
            elif src_resolved == irc_resolved:
                archived_irc_out = moved_path

        irc_out = archived_irc_out
        with self._lock:
            self._state["out_path"] = str(archived_ts_out)
            self._state["irc_out_path"] = str(irc_out)

        cleaned = _cleanup_workspace(job.work, cancel)
        log(f"Cleaned {cleaned} workspace scratch entries.")

        self._start_stage("dft_ts")
        dft_target = archive_dir / f"{irc_out.stem}_TS.gjf"
        if dft_target.is_symlink():
            raise ValueError(f"DFT TS input destination is a symbolic link: {dft_target}")
        ok, message, dft_input = ase_tools.extract_irc_ts_to_gjf(
            str(irc_out), output_dir=str(archive_dir), original_gjf=original, mem=mem, nproc=job.dft_nproc,
        )
        if not ok:
            raise RuntimeError(message)
        log(message)
        with self._lock:
            self._state["dft_ts_gjf"] = dft_input
        _check_cancel(cancel)
        if trajectory is None:
            trajectory = irc.extract_irc_trajectory(str(irc_out))
        _check_cancel(cancel)
        self._publish(job_id, "irc", path=str(irc_out), **trajectory)

    async def stream(self, request: Request, after: int):
        wake = asyncio.Event()
        with self._lock:
            self._listeners[wake] = asyncio.get_running_loop()
            cursor = after if after <= self._event_id else 0
        try:
            while not await request.is_disconnected():
                with self._lock:
                    if self._closing:
                        return
                    events = [event for event in self._events if event[0] > cursor]
                    running = self._state["running"]
                    wake.clear()
                for cursor, kind, payload in events:
                    yield f"id: {cursor}\nevent: {kind}\ndata: {json.dumps(payload)}\n\n"
                if not running:
                    if not events:
                        yield 'event: ping\ndata: {"type":"ping","running":false}\n\n'
                    return
                try:
                    await asyncio.wait_for(wake.wait(), _HEARTBEAT_SECONDS)
                except asyncio.TimeoutError:
                    yield 'event: ping\ndata: {"type":"ping","running":true}\n\n'
        finally:
            with self._lock:
                del self._listeners[wake]


_TK_PICKER = """
import json
import sys

unsupported = {"path": "", "cancelled": False, "unsupported": True}
try:
    import tkinter as tk
    from tkinter import filedialog
except ImportError:
    print(json.dumps(unsupported))
    sys.exit()

kind, initial_dir = json.load(sys.stdin)
try:
    root = tk.Tk()
except tk.TclError:
    print(json.dumps(unsupported))
    sys.exit()

try:
    root.withdraw()
    options = {"parent": root}
    if initial_dir:
        options["initialdir"] = initial_dir
    if kind == "dir":
        selected = filedialog.askdirectory(mustexist=True, **options)
    else:
        filters = {
            "gjf": [("Gaussian input", "*.gjf")],
            "out": [("Gaussian output", "*.out")],
            "g16": [("Gaussian executable", ("g16", "g16.exe", "g09", "g09.exe", "*.exe"))],
        }
        selected = filedialog.askopenfilename(
            filetypes=filters[kind] + [("All files", "*")], **options
        )
    print(json.dumps({"path": selected or "", "cancelled": not selected}))
except tk.TclError:
    print(json.dumps(unsupported))
finally:
    root.destroy()
"""


def _browse(request: BrowseRequest) -> dict:
    unsupported = {"path": "", "cancelled": False, "unsupported": True}
    if sys.platform.startswith("linux") and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        return unsupported
    initial = str(_absolute_path(request.initial_dir)) if request.initial_dir else ""
    try:
        # Tk's event loop runs on the main thread of its own process.
        result = subprocess.run(
            [sys.executable, "-c", _TK_PICKER], input=json.dumps([request.kind, initial]),
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return unsupported


def _attachment(content: bytes | str, media_type: str, filename: str) -> Response:
    encoded = quote(filename, safe="")
    disposition = (
        f'attachment; filename="{filename}"' if encoded == filename
        else f"attachment; filename*=UTF-8''{encoded}"
    )
    return Response(content, media_type=media_type, headers={"Content-Disposition": disposition})


def _load_irc(path: Path) -> dict:
    try:
        return irc.extract_irc_trajectory(str(path))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def create_app() -> FastAPI:
    jobs = JobManager()
    vendor_lock = threading.Lock()
    vendor_attempted = False

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        jobs.reopen()
        try:
            yield
        finally:
            worker = jobs.close()
            if worker is not None:
                await asyncio.to_thread(worker.join, 8)

    application = FastAPI(title="GauXTB Studio", lifespan=lifespan)
    application.state.jobs = jobs
    if _STATIC_DIR.is_dir():
        application.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

    @application.exception_handler(OSError)
    async def filesystem_error(_request: Request, exc: OSError) -> JSONResponse:
        status = 404 if isinstance(exc, FileNotFoundError) else 400
        return JSONResponse({"detail": str(exc)}, status_code=status)

    @application.get("/")
    def index():
        page = _STATIC_DIR / "index.html"
        if not page.is_file():
            raise HTTPException(404, "The GauXTB Studio frontend is unavailable.")
        return FileResponse(page, media_type="text/html")

    @application.get("/vendor/3Dmol-min.js")
    def vendor():
        nonlocal vendor_attempted
        bundled = _STATIC_DIR / "vendor" / _VENDOR_NAME
        if bundled.is_file():
            return FileResponse(bundled, media_type="text/javascript")
        cached = Path.home() / ".cache" / "gauxtb_gui" / _VENDOR_NAME
        with vendor_lock:
            if not cached.is_file() and not vendor_attempted:
                vendor_attempted = True
                temp_path = None
                try:
                    with urlopen(_VENDOR_URL, timeout=10) as download:
                        cached.parent.mkdir(parents=True, exist_ok=True)
                        with tempfile.NamedTemporaryFile(dir=cached.parent, delete=False) as stream:
                            temp_path = Path(stream.name)
                            shutil.copyfileobj(download, stream)
                    if not temp_path.stat().st_size:
                        raise OSError("Empty 3Dmol response")
                    temp_path.replace(cached)
                except OSError as exc:
                    _LOG.info("Could not cache 3Dmol.js: %s", exc)
                finally:
                    if temp_path is not None:
                        temp_path.unlink(missing_ok=True)
            if cached.is_file():
                return FileResponse(cached, media_type="text/javascript")
        raise HTTPException(404, "3Dmol.js is unavailable offline and no local copy was found.")

    @application.get("/api/env")
    def get_env():
        return _environment()

    @application.post("/api/env/detect")
    def detect(request: DetectRequest | None = None):
        request = request or DetectRequest()
        if request.clear_saved:
            prefs.clear_g16_pref()
        result = _environment(request.g16_override)
        if request.persist and not request.clear_saved and request.g16_override.strip() and result["paths"]["g16"]:
            executable = str(Path(result["paths"]["g16"]).absolute())
            result["saved_g16"] = prefs.save_prefs(g16_path=executable)["g16_path"]
        return result

    @application.get("/api/prefs")
    def get_prefs():
        return prefs.load_prefs()

    @application.post("/api/dialog/browse")
    def browse(request: BrowseRequest):
        return _browse(request)

    @application.get("/api/workspace/scan")
    def scan_workspace(dir: str):
        work = _working_directory(dir)
        inputs, outputs = [], []
        for path in sorted(work.iterdir()):
            if not path.is_file():
                continue
            if path.suffix.lower() == ".gjf":
                inputs.append(str(path))
            elif path.suffix.lower() == ".out":
                outputs.append(str(path))
        prefs.save_prefs(last_working_dir=str(work))
        return {"dir": str(work), "gjf_files": inputs, "out_files": outputs}

    @application.post("/api/gjf/read")
    def read_header(request: GJFRequest):
        path = _existing_file(request.gjf_path, ".gjf")
        return gjf.read_gjf_header(str(path))

    @application.post("/api/gjf/edit")
    def edit_header(request: EditRequest):
        path = _existing_file(request.gjf_path, ".gjf")
        values = _header_values(request, gjf.read_gjf_header(str(path)))
        runxtb_path = ""
        if request.mode == "gauxtb":
            values["route_line"] = _GAUXTB_ROUTE
            values["nproc"] = _GAUXTB_NPROC
            runxtb_path = str(files.ensure_runxtb(str(path.parent)))
        ok, message, _ = gjf.modify_single_gjf(str(path), backup=request.backup, **values)
        backup_path = str(path.with_suffix(".gjf.bak")) if ok and request.backup else ""
        return {"ok": ok, "message": message, "backup_path": backup_path, "runxtb_path": runxtb_path}

    @application.post("/api/jobs/submit")
    def submit_job(request: SubmitRequest):
        return {"job_id": jobs.submit(request), "status": "running"}

    @application.post("/api/jobs/stop")
    def stop_job():
        return {"ok": True, "status": jobs.stop()}

    @application.get("/api/jobs/status")
    def job_status():
        return jobs.status()

    @application.get("/api/jobs/stream")
    async def job_stream(request: Request):
        try:
            after = max(0, int(request.headers.get("last-event-id", "0")))
        except ValueError:
            after = 0
        return _EventStream(
            jobs.stream(request, after), media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @application.post("/api/files/organize")
    def organize_files(request: OrganizeRequest):
        work = _working_directory(request.working_dir)
        base = request.base_name
        if not base.strip() or base in {".", ".."} or Path(base).name != base or "\\" in base:
            raise HTTPException(400, "base_name must be a filename stem.")
        output_dir = _absolute_path(request.output_dir, work) if request.output_dir else None
        with jobs.organize_manually():
            executable = _gaussian_executable(request.g16_override)
            cancel = threading.Event()
            source_input = work / f"{base}.gjf"
            if not source_input.is_file():
                source_input = next((
                    path for path in sorted(work.iterdir())
                    if path.stem == base and path.suffix.lower() == ".gjf" and path.is_file()
                ), None)
            chk_name = gjf.read_gjf_header(str(source_input))["chk"] if source_input else ""
            checkpoint = _checkpoint_path(work, chk_name, base)
            result, error = _organize_outputs(
                work, output_dir, base, executable, cancel, _LOG.info,
                checkpoint if checkpoint.is_relative_to(work) else work / f"{base}.chk",
            )
            result["cleaned_count"] = 0 if error else _cleanup_workspace(work, cancel)
        return result

    @application.post("/api/convert/out-to-gjf")
    def convert_output(request: ConvertRequest):
        path = _existing_file(request.out_path, ".out")
        target = request.target
        if target == "auto":
            energies, _ = irc.parse_irc_table(str(path))
            target = "dft_ts" if energies else "irc"
        convert = ase_tools.extract_irc_ts_to_gjf if target == "dft_ts" else ase_tools.out_to_gjf
        original = str(_existing_file(request.original_gjf, ".gjf")) if request.original_gjf else ""
        output = str(_absolute_path(request.output_dir)) if request.output_dir else ""
        ok, message, converted = convert(
            str(path), original_gjf=original, output_dir=output,
            method=request.method, basis=request.basis, mem=request.mem, nproc=str(request.nproc),
        )
        return {"ok": ok, "gjf_path": converted, "message": message}

    @application.get("/api/preview/molecule")
    def preview_molecule(path: str, frame: int = -1):
        source = _existing_file(path)
        try:
            return irc.parse_molecule_xyz(str(source), frame_index=frame)
        except (ValueError, IndexError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @application.get("/api/irc/load")
    def load_irc(path: str):
        return _load_irc(_existing_file(path, ".out"))

    @application.get("/api/irc/export/{fmt}")
    def export_irc(fmt: str, path: str):
        source = _existing_file(path, ".out")
        if fmt == "png":
            image, message = irc.plot_irc_curve(str(source))
            if image is None:
                raise HTTPException(400, message)
            return _attachment(image, "image/png", f"{source.stem}_irc_curve.png")
        if fmt in {"csv", "xyz"}:
            frames = _load_irc(source)["frames"]
            if fmt == "csv":
                return _attachment(irc.export_irc_csv(frames), "text/csv", f"{source.stem}_irc.csv")
            return _attachment(irc.export_trajectory_xyz(frames), "chemical/x-xyz", "IRC_trajectory.xyz")
        raise HTTPException(404, f"Unknown IRC export format: {fmt}")

    return application


app = create_app()


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="Run the local GauXTB Studio web application.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=os.getenv("GAUXTB_WEB_PORT", "8868"))
    parser.add_argument("--open", dest="open_browser", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    class WorkbenchServer(uvicorn.Server):
        async def shutdown(self, sockets=None):
            # Uvicorn waits for open responses before sending lifespan shutdown.
            app.state.jobs.close()
            await super().shutdown(sockets)

    server = WorkbenchServer(uvicorn.Config(
        app, host=args.host, port=args.port, timeout_graceful_shutdown=2,
    ))
    if args.open_browser:
        def open_when_ready():
            deadline = time.monotonic() + 30
            while not server.started and not server.should_exit and time.monotonic() < deadline:
                time.sleep(0.05)
            if server.started and not server.should_exit:
                host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(args.host, args.host)
                if ":" in host and not host.startswith("["):
                    host = f"[{host}]"
                webbrowser.open(f"http://{host}:{args.port}")

        threading.Thread(target=open_when_ready, name="gauxtb-browser", daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
