import asyncio
import csv
import io
import json
import os
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# The pytest console script needs the checkout on sys.path when it is uninstalled.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from web_app import server
from web_app.server import create_app

DA_DIR = ROOT / "test" / "DA" / "outputs"
DA_GJF = DA_DIR / "DA.gjf"
DA_TS_OUT = DA_DIR / "DA_TS.out"
DA_IRC_OUT = DA_DIR / "DA_TS_IRC.out"
SIMPLE_GJF = "#p hf/3-21g\n\nHydrogen\n\n0 1\nH 0 0 0\n\n"
OPT_OUTPUT = """Entering Gaussian System
 Input orientation:
 ---------------------------------------------------------------------
 Center     Atomic      Atomic             Coordinates (Angstroms)
 Number     Number       Type             X           Y           Z
 ---------------------------------------------------------------------
      1          1           0        0.000000    0.000000    0.000000
 ---------------------------------------------------------------------
 SCF Done: E(RHF) = -1.117000 A.U.
 Maximum Force            0.000120     0.000450     YES
 RMS     Force            0.000040     0.000300     YES
 Maximum Displacement     0.002100     0.001800     NO
 RMS     Displacement     0.000420     0.001200     YES
"""


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("GAUXTB_PREFS_PATH", str(tmp_path / "prefs.json"))
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "matplotlib"))
    with TestClient(create_app()) as test_client:
        yield test_client


def test_static_app_is_optional(tmp_path, monkeypatch):
    static = tmp_path / "static"
    monkeypatch.setattr(server, "_STATIC_DIR", static)
    with TestClient(create_app()) as test_client:
        assert test_client.get("/").status_code == 404
        assert test_client.get("/api/jobs/status").status_code == 200

    static.mkdir()
    (static / "index.html").write_text("<title>GauXTB Studio</title>", encoding="utf-8")
    (static / "app.css").write_text("body { color: red; }", encoding="utf-8")
    with TestClient(create_app()) as test_client:
        index = test_client.get("/")
        assert index.status_code == 200
        assert "text/html" in index.headers["content-type"]
        assert "GauXTB Studio" in index.text
        assert test_client.get("/static/app.css").text == "body { color: red; }"


@pytest.fixture
def vendor_paths(tmp_path, monkeypatch):
    static = tmp_path / "static"
    home = tmp_path / "home"
    monkeypatch.setattr(server, "_STATIC_DIR", static)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    return static / "vendor" / "3Dmol-min.js", home / ".cache" / "gauxtb_gui" / "3Dmol-min.js"


def test_vendor_uses_bundle_cache_then_https(client, vendor_paths, monkeypatch):
    bundled, cached = vendor_paths
    for path, data in ((bundled, b"/* bundled */"), (cached, b"/* cached */")):
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
    downloads = []

    def fetch(url, timeout):
        downloads.append((url, timeout))
        return io.BytesIO(b"/* downloaded */")

    monkeypatch.setattr(server, "urlopen", fetch)
    route = "/vendor/3Dmol-min.js"
    assert client.get(route).content == b"/* bundled */"
    bundled.unlink()
    assert client.get(route).content == b"/* cached */"
    assert not downloads

    cached.unlink()
    downloaded = client.get(route)
    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"].startswith("text/javascript")
    assert downloaded.content == client.get(route).content == cached.read_bytes() == b"/* downloaded */"
    assert downloads == [("https://3Dmol.org/build/3Dmol-min.js", 10)]


def test_vendor_reports_offline_after_one_attempt(client, vendor_paths, monkeypatch):
    _, cached = vendor_paths
    requests = []

    def fetch(url, timeout):
        requests.append(url)
        raise OSError("offline")

    monkeypatch.setattr(server, "urlopen", fetch)
    for _ in range(2):
        response = client.get("/vendor/3Dmol-min.js")
        assert response.status_code == 404
        assert "offline" in response.json()["detail"]
    assert len(requests) == 1
    assert not cached.exists()


def test_env_and_prefs_endpoints(client, tmp_path, monkeypatch):
    path_bin = tmp_path / "bin"
    path_bin.mkdir()
    path_g16 = path_bin / ("g16.exe" if os.name == "nt" else "g16")
    path_g16.touch(mode=0o755)
    monkeypatch.setenv("PATH", str(path_bin))
    env = client.get("/api/env").json()
    assert {"paths", "checks", "critical_ok", "python_mismatch", "override_g16"} <= env.keys()
    assert Path(env["paths"]["g16"]) == path_g16

    explicit_g16 = tmp_path / "g16.exe"
    explicit_g16.touch()
    detected = client.post("/api/env/detect", json={"g16_override": str(explicit_g16), "persist": True})
    assert detected.status_code == 200
    assert detected.json()["paths"]["g16"] == str(explicit_g16)
    assert client.get("/api/env").json()["paths"]["g16"] == str(explicit_g16)
    assert client.get("/api/prefs").json()["g16_path"] == str(explicit_g16)

    invalid = client.post(
        "/api/env/detect", json={"g16_override": str(tmp_path / "missing"), "persist": True}
    )
    assert invalid.status_code == 200
    assert invalid.json()["paths"]["g16"] is None
    assert invalid.json()["checks"]["g16"] is False
    assert client.get("/api/prefs").json()["g16_path"] == str(explicit_g16)

    gjf = tmp_path / "sample.gjf"
    gjf.write_text(SIMPLE_GJF, encoding="utf-8")
    rejected = client.post("/api/jobs/submit", json={
        "mode": "normal", "working_dir": str(tmp_path), "gjf_path": str(gjf),
        "g16_override": str(tmp_path / "missing"),
    })
    assert rejected.status_code == 400
    assert "g16" in rejected.json()["detail"]
    assert client.get("/api/jobs/status").json()["running"] is False

    cleared = client.post("/api/env/detect", json={"clear_saved": True})
    assert cleared.status_code == 200
    assert Path(cleared.json()["paths"]["g16"]) == path_g16
    assert client.get("/api/prefs").json()["g16_path"] == ""


def test_workspace_scan_gjf_read_edit_and_preview(client, tmp_path):
    work = tmp_path / "calculation directory"
    work.mkdir()
    gjf = Path(shutil.copyfile(DA_GJF, work / "molecule.GJF"))
    out = Path(shutil.copyfile(DA_IRC_OUT, work / "trajectory.OUT"))
    (work / "ignored.txt").touch()

    scan = client.get("/api/workspace/scan", params={"dir": str(work)})
    assert scan.status_code == 200
    assert scan.json() == {"dir": str(work), "gjf_files": [str(gjf)], "out_files": [str(out)]}
    assert client.get("/api/prefs").json()["last_working_dir"] == str(work)

    original = gjf.read_bytes()
    read = client.post("/api/gjf/read", json={"gjf_path": str(gjf)})
    assert read.status_code == 200
    assert read.json()["route"].startswith("#")
    assert (read.json()["charge"], read.json()["mult"]) == (0, 1)

    new_header = {"mem": "12GB", "nproc": "6", "chk": "custom.chk", "route": "#p b3lyp/def2svp freq"}
    edited = client.post("/api/gjf/edit", json={"gjf_path": str(gjf), **new_header, "backup": True})
    assert edited.status_code == 200
    assert edited.json()["ok"] is True
    backup = gjf.with_suffix(".gjf.bak")
    assert Path(edited.json()["backup_path"]) == backup
    assert backup.read_bytes() == original
    header = client.post("/api/gjf/read", json={"gjf_path": str(gjf)}).json()
    assert {key: header[key] for key in new_header} == new_header

    molecule = client.get("/api/preview/molecule", params={"path": str(gjf)})
    assert molecule.status_code == 200
    assert molecule.json()["filename"] == gjf.name
    assert molecule.json()["atom_count"] == 16
    assert molecule.json()["frame_count"] == 1
    assert len(molecule.json()["xyz"].splitlines()) == 18
    frame = client.get("/api/preview/molecule", params={"path": str(out), "frame": 0})
    assert frame.status_code == 200
    assert (frame.json()["frame_index"], frame.json()["frame_count"]) == (0, 47)


def test_irc_load_and_exports(client, tmp_path):
    params = {"path": str(DA_IRC_OUT)}
    response = client.get("/api/irc/load", params=params)
    assert response.status_code == 200
    data = response.json()
    assert (data["total_points"], data["ts_index"], data["n_reverse"], data["n_forward"]) == (46, 24, 24, 21)
    frames = data["frames"]
    assert len(frames) == 46
    assert frames[0]["rxcoord"] < frames[24]["rxcoord"] == 0 < frames[-1]["rxcoord"]
    assert frames[24]["is_ts"] is True

    exports = {}
    for fmt in ("png", "csv", "xyz"):
        export = client.get(f"/api/irc/export/{fmt}", params=params)
        assert export.status_code == 200
        assert export.headers["content-disposition"].startswith("attachment;")
        assert f".{fmt}" in export.headers["content-disposition"]
        exports[fmt] = export.content

    assert exports["png"].startswith(b"\x89PNG\r\n\x1a\n")
    assert exports["csv"].startswith(b"\xef\xbb\xbfStep,RxCoord,Energy_Ha,Energy_kcal_mol")
    rows = list(csv.DictReader(io.StringIO(exports["csv"].decode("utf-8-sig"))))
    assert len(rows) == 46
    assert float(rows[24]["RxCoord"]) == 0
    xyz = exports["xyz"].decode().splitlines()
    assert len(xyz) == 46 * 18
    assert xyz[24 * 18 + 1].startswith("IRC Frame 25/46 | RxCoord=")
    assert xyz[24 * 18 + 2:25 * 18] == frames[24]["xyz"].splitlines()[2:]

    incomplete = {"path": str(DA_TS_OUT)}
    assert client.get("/api/preview/molecule", params=incomplete).status_code == 200
    assert client.get("/api/irc/load", params=incomplete).status_code == 400
    assert client.get("/api/irc/export/xyz", params=incomplete).status_code == 400
    assert client.get("/api/irc/load", params={"path": str(tmp_path / "missing.out")}).status_code == 404


def _write_executable(path, script):
    path.write_text(f"#!{sys.executable}\n{script}", encoding="utf-8")
    path.chmod(0o755)
    return path


def _sse_events(wire):
    for record in wire.replace("\r\n", "\n").split("\n\n"):
        fields = dict(line.split(": ", 1) for line in record.splitlines() if ": " in line)
        if {"id", "event", "data"} <= fields.keys():
            yield int(fields["id"]), fields["event"], json.loads(fields["data"])


@asynccontextmanager
async def _open_job_stream(app, last_event_id=None):
    """Keep ASGI response chunks visible while the stream is still open."""
    messages = asyncio.Queue()
    requests = asyncio.Queue()
    requests.put_nowait({"type": "http.request", "body": b"", "more_body": False})

    headers = [(b"accept", b"text/event-stream")]
    if last_event_id is not None:
        headers.append((b"last-event-id", str(last_event_id).encode("ascii")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/jobs/stream",
        "query_string": b"",
        "headers": headers,
    }
    task = asyncio.create_task(app(scope, requests.get, messages.put))

    async def events():
        buffer = b""
        while True:
            message = await asyncio.wait_for(messages.get(), timeout=8)
            assert message["type"] == "http.response.body"
            buffer += message.get("body", b"").replace(b"\r\n", b"\n")
            while b"\n\n" in buffer:
                record, buffer = buffer.split(b"\n\n", 1)
                for event in _sse_events(record.decode()):
                    yield event
            if not message.get("more_body", False):
                return

    try:
        start = await asyncio.wait_for(messages.get(), timeout=5)
        assert start["type"] == "http.response.start" and start["status"] == 200
        assert dict(start["headers"])[b"content-type"].startswith(b"text/event-stream")
        yield events()
    finally:
        requests.put_nowait({"type": "http.disconnect"})
        await asyncio.wait_for(task, timeout=5)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux headless environment")
def test_dialog_browse_reports_headless_session(client, monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    response = client.post("/api/dialog/browse", json={"kind": "g16"})
    assert response.status_code == 200
    assert response.json() == {"path": "", "cancelled": False, "unsupported": True}


@pytest.mark.skipif(os.name == "nt", reason="POSIX fake Gaussian executable")
def test_job_submit_live_sse_conflict_stop_and_replay(client, tmp_path):
    work = tmp_path / "job directory"
    work.mkdir()
    gjf = work / "demo.gjf"
    gjf.write_text(SIMPLE_GJF, encoding="utf-8")
    fake = _write_executable(tmp_path / "fake_g16", f"""\
import json
import os
import sys
import time
from pathlib import Path

scratch = Path(os.environ["GAUSS_SCRDIR"])
(scratch / "Gau-1001.rwf").touch()
Path("gaussian-env.json").write_text(json.dumps({{
    "cwd": os.getcwd(), "scratch": str(scratch), "exedir": os.environ["GAUSS_EXEDIR"]
}}), encoding="utf-8")
Path(sys.argv[2]).write_text({OPT_OUTPUT!r}, encoding="utf-8")
time.sleep(30)
""")
    body = {"mode": "normal", "working_dir": str(work), "gjf_path": str(gjf), "g16_override": str(fake)}
    submitted = client.post("/api/jobs/submit", json=body)
    assert submitted.status_code == 200
    job_id = submitted.json()["job_id"]

    async def observe_and_cancel():
        async with _open_job_stream(client.app) as events:
            seen = []
            async for event in events:
                seen.append(event)
                if event[1] == "step":
                    break
            step_id, kind, step = seen[-1]
            assert kind == "step"
            assert step["job_id"] == job_id
            assert step["kind"] == "opt" and step["step"] == 1
            assert step["energy_ha"] == pytest.approx(-1.117)
            assert step["converged_count"] == 3
            assert step["convergence"]["max_disp"]["ok"] is False
            assert any(kind == "structure" and data["atom_count"] == 1 for _, kind, data in seen)
            status = await asyncio.to_thread(client.get, "/api/jobs/status")
            assert status.json()["running"] is True
            assert status.json()["job_id"] == job_id

        assert (await asyncio.to_thread(client.get, "/api/jobs/status")).json()["running"] is True
        duplicate = await asyncio.to_thread(client.post, "/api/jobs/submit", json=body)
        assert duplicate.status_code == 409
        async with _open_job_stream(client.app) as events:
            stopped = await asyncio.to_thread(client.post, "/api/jobs/stop")
            assert stopped.status_code == 200
            assert stopped.json() == {"ok": True, "status": "cancelled"}
            async for event_id, kind, data in events:
                if kind == "done":
                    assert data["job_id"] == job_id and data["status"] == "cancelled"
                    assert event_id > step_id
                    return step_id, event_id
            pytest.fail("No cancellation event arrived on the job stream")

    try:
        step_id, done_id = asyncio.run(asyncio.wait_for(observe_and_cancel(), timeout=15))
    finally:
        client.post("/api/jobs/stop")

    status = client.get("/api/jobs/status").json()
    assert status["running"] is False
    assert status["job_id"] == job_id and status["mode"] == "normal"
    assert status["stage"] == "normal"
    assert Path(status["out_path"]).read_text(encoding="utf-8") == OPT_OUTPUT
    assert gjf.read_text(encoding="utf-8") == SIMPLE_GJF
    assert client.get("/api/prefs").json()["last_working_dir"] == str(work)
    assert json.loads((work / "gaussian-env.json").read_text(encoding="utf-8")) == {
        "cwd": str(work), "scratch": str(work / ".gauxtb_scratch"), "exedir": str(tmp_path),
    }
    assert (work / ".gauxtb_scratch" / "Gau-1001.rwf").is_file()

    async def replay_events():
        async with _open_job_stream(client.app, last_event_id=step_id) as events:
            return [event async for event in events]

    replayed = asyncio.run(asyncio.wait_for(replay_events(), timeout=10))
    assert replayed and all(event_id > step_id for event_id, _, _ in replayed)
    assert any(event_id == done_id and kind == "done" for event_id, kind, _ in replayed)


@pytest.mark.skipif(os.name == "nt", reason="POSIX fake Gaussian executable")
def test_lifespan_shutdown_stops_job_and_closes_stream(tmp_path, monkeypatch):
    monkeypatch.setenv("GAUXTB_PREFS_PATH", str(tmp_path / "prefs.json"))
    gjf = tmp_path / "demo.gjf"
    gjf.write_text(SIMPLE_GJF, encoding="utf-8")
    executable = _write_executable(tmp_path / "fake_g16", f"""\
import sys
import time
from pathlib import Path

Path(sys.argv[2]).write_text({OPT_OUTPUT!r}, encoding="utf-8")
time.sleep(30)
""")
    app = create_app()

    async def shutdown_running_job():
        ready = asyncio.Event()

        async def consume_stream():
            async with _open_job_stream(app) as events:
                async for _, kind, _ in events:
                    if kind == "step":
                        ready.set()

        with TestClient(app) as test_client:
            submitted = test_client.post("/api/jobs/submit", json={
                "mode": "normal", "working_dir": str(tmp_path), "gjf_path": str(gjf),
                "g16_override": str(executable),
            })
            assert submitted.status_code == 200
            stream = asyncio.create_task(consume_stream())
            await asyncio.wait_for(ready.wait(), timeout=8)
            assert test_client.get("/api/jobs/status").json()["running"] is True
        await asyncio.wait_for(stream, timeout=5)

    asyncio.run(shutdown_running_job())
    test_client = TestClient(app)
    try:
        status = test_client.get("/api/jobs/status").json()
        assert status["running"] is False
        assert status["stages"]["normal"] == "cancelled"
        assert Path(status["out_path"]).read_text(encoding="utf-8") == OPT_OUTPUT
    finally:
        test_client.close()


@pytest.mark.skipif(os.name == "nt", reason="POSIX fake formchk executable")
@pytest.mark.parametrize("checkpoint_name", ["molecule.chk", "custom.chk"])
def test_organize_runs_formchk_and_cleans_workspace(client, tmp_path, checkpoint_name):
    work = tmp_path / "work"
    work.mkdir()
    scratch = work / ".gauxtb_scratch"
    scratch.mkdir()
    (scratch / "Gau-1001.rwf").touch()
    (work / "xtbrestart").touch()
    (work / "molecule.out").write_text("Calculation output", encoding="utf-8")
    (work / checkpoint_name).write_text("Checkpoint", encoding="utf-8")
    source = work / ("molecule.gjf" if checkpoint_name == "molecule.chk" else "molecule.GJF")
    source.write_text(f"%chk={checkpoint_name}\n{SIMPLE_GJF}", encoding="utf-8")
    (work / "notes.txt").write_text("Keep me", encoding="utf-8")
    fake_g16 = tmp_path / "g16.exe"
    fake_g16.touch()
    _write_executable(tmp_path / "formchk", """\
import sys
from pathlib import Path

Path(sys.argv[2]).write_bytes(b"Formatted " + Path(sys.argv[1]).read_bytes())
""")

    output = tmp_path / "archives"
    response = client.post("/api/files/organize", json={
        "working_dir": str(work), "output_dir": str(output), "base_name": "molecule",
        "g16_override": str(fake_g16),
    })
    assert response.status_code == 200
    result = response.json()
    assert result["ok"] is True and result["fchk_created"]
    assert result["cleaned_count"] >= 1
    archived = {Path(path) for path in result["moved"]}
    target = output / "molecule"
    assert {target / "molecule.out", target / checkpoint_name} <= archived
    formatted, = [path for path in archived if path.suffix in {".fch", ".fchk"}]
    assert formatted.read_text(encoding="utf-8") == "Formatted Checkpoint"
    assert {path.name for path in work.iterdir()} == {source.name, "notes.txt"}


@pytest.fixture
def ase_io():
    pytest.importorskip("ase.io")


@pytest.mark.parametrize(
    ("source", "target", "filename", "route_fragment"),
    [
        (DA_TS_OUT, "irc", "DA_TS_IRC.gjf", "IRC(maxpoint=25"),
        (DA_IRC_OUT, "auto", "DA_TS_IRC_TS.gjf", "m062x def2tzvp opt=(ts,calcfc,noeigen)"),
    ],
)
def test_convert_out_to_gjf(client, ase_io, tmp_path, source, target, filename, route_fragment):
    response = client.post("/api/convert/out-to-gjf", json={
        "out_path": str(source), "original_gjf": str(DA_GJF), "output_dir": str(tmp_path),
        "target": target, "mem": "16GB", "nproc": "8", "method": "M062X", "basis": "def2tzvp",
    })
    assert response.status_code == 200
    result = response.json()
    assert result["ok"] is True, result["message"]
    assert Path(result["gjf_path"]) == tmp_path / filename
    header = client.post("/api/gjf/read", json={"gjf_path": result["gjf_path"]}).json()
    assert (header["mem"], header["nproc"], header["charge"], header["mult"]) == ("16GB", "8", 0, 1)
    assert route_fragment in header["route"]
    preview = client.get("/api/preview/molecule", params={"path": result["gjf_path"]}).json()
    assert preview["atom_count"] == 16


@pytest.mark.skipif(os.name == "nt", reason="POSIX fake Gaussian executable")
@pytest.mark.parametrize("archive_failure", [False, True], ids=["archive", "archive-error"])
def test_gauxtb_job_pipeline_and_stream(client, ase_io, tmp_path, archive_failure):
    work = tmp_path / "workspace"
    work.mkdir()
    gjf = Path(shutil.copyfile(DA_GJF, work / "DA_TS.gjf"))
    archive = tmp_path / "archives"
    if archive_failure:
        archive.touch()
    fake = _write_executable(tmp_path / "g16", f"""\
import shutil
import sys
from pathlib import Path

source = Path(sys.argv[1])
output = {str(DA_IRC_OUT)!r} if source.stem.endswith("_IRC") else {str(DA_TS_OUT)!r}
shutil.copyfile(output, sys.argv[2])
Path("xtbrestart").touch()
source.with_suffix(".chk").touch()
""")
    submitted = client.post("/api/jobs/submit", json={
        "mode": "gauxtb", "working_dir": str(work), "gjf_path": str(gjf),
        "output_dir": str(archive), "g16_override": str(fake),
    })
    assert submitted.status_code == 200

    async def read_job_events():
        async with _open_job_stream(client.app) as events:
            seen = []
            async for event in events:
                seen.append(event)
                if event[1] in {"done", "error"}:
                    return seen
            return seen

    try:
        seen = asyncio.run(asyncio.wait_for(read_job_events(), timeout=15))
    finally:
        client.post("/api/jobs/stop")

    _, terminal_kind, terminal = seen[-1]
    if archive_failure:
        assert terminal_kind == "error" and terminal["stage"] == "organize"
        assert terminal["stages"]["dft_ts"] == "pending"
        assert terminal["last_error"]
        assert (work / "DA_TS.out").is_file()
        assert (work / "DA_TS_IRC.out").is_file()
        assert (work / ".gauxtb_scratch").is_dir()
        return
    assert terminal_kind == "done", terminal
    assert terminal["status"] == "completed"
    stage_names = list(dict.fromkeys(data["stage"] for _, kind, data in seen if kind == "stage"))
    assert stage_names == ["ts", "irc", "organize", "dft_ts"]
    assert any(kind == "step" and data["kind"] == "irc" for _, kind, data in seen)
    payload, = [data for _, kind, data in seen if kind == "irc"]
    assert payload["total_points"] == 46 and payload["ts_index"] == 24

    status = client.get("/api/jobs/status").json()
    assert status["running"] is False
    assert status["job_id"] == submitted.json()["job_id"]
    assert Path(status["out_path"]).read_bytes() == DA_TS_OUT.read_bytes()
    irc_output = Path(status["irc_out_path"])
    assert irc_output.is_relative_to(archive) and irc_output.read_bytes() == DA_IRC_OUT.read_bytes()
    dft_ts = Path(status["dft_ts_gjf"])
    assert dft_ts.is_file() and "opt=(ts,calcfc,noeigen)" in dft_ts.read_text(encoding="utf-8")
    assert (work / "runxtb.py").is_file()
    assert not (work / ".gauxtb_scratch").exists()
    assert not (work / "xtbrestart").exists()
    # gauxtb mode must automatically rewrite the input GJF header to nproc=1 + external runxtb.py
    rewritten = gjf.read_text(encoding="utf-8")
    assert "%nproc=1" in rewritten
    assert "#p opt(nomicro,calcall,ts,noeigen) external='python runxtb.py'" in rewritten
    assert (work / "DA_TS.gjf.bak").is_file()


def test_static_frontend_assets_and_liquid_glass_contracts(client):
    from html.parser import HTMLParser

    class FrontendMarkup(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids = []
            self.assets = []
            self.translation_keys = set()

        def handle_starttag(self, tag, attrs):
            self.handle_startendtag(tag, attrs)

        def handle_startendtag(self, tag, attrs):
            attrs = dict(attrs)
            if "id" in attrs:
                self.ids.append(attrs["id"])
            if tag == "script" and "src" in attrs:
                self.assets.append(attrs["src"])
            if tag == "link" and attrs.get("rel") == "stylesheet":
                self.assets.append(attrs["href"])
            self.translation_keys.update(value for name, value in attrs.items() if name.startswith("data-i18n"))

    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    markup = FrontendMarkup()
    markup.feed(response.text)
    assert len(markup.ids) == len(set(markup.ids))
    assert {
        "mode-switch", "page-switch", "page-setup", "page-monitor", "irc-chart-card", "gauxtb-lock-note",
        "lang-switch", "env-pill", "browse-g16-btn", "working-dir-input",
        "viewer-3d", "irc-chart-svg", "irc-player", "step-strip", "console-log",
    } <= set(markup.ids)
    assert "/static/styles.css" in markup.assets
    assert "/static/app.js" in markup.assets
    assert "/vendor/3Dmol-min.js" in markup.assets
    assert all(asset.startswith(("/static/", "/vendor/")) for asset in markup.assets)

    css = client.get("/static/styles.css")
    assert css.status_code == 200
    assert "@supports not (backdrop-filter: blur(1px))" in css.text
    assert "@media (prefers-reduced-motion: reduce)" in css.text

    translations = _frontend_translations(client)
    assert markup.translation_keys <= translations["en"].keys()
    script = client.get("/static/app.js")
    assert script.status_code == 200
    assert 'from "./i18n.js"' in script.text


def _frontend_translations(client):
    from re import DOTALL, search

    script = client.get("/static/i18n.js")
    assert script.status_code == 200
    # The translation tables are JSON literals so these checks also run without Node.
    declaration = search(r"export const dictionaries = (\{.*?\});", script.text, flags=DOTALL)
    assert declaration is not None
    return json.loads(declaration[1])


def test_frontend_i18n_key_parity(client):
    from re import findall

    translations = _frontend_translations(client)
    assert set(translations) == {"en", "zh"}
    assert translations["en"]
    assert translations["en"].keys() == translations["zh"].keys()
    for key, english in translations["en"].items():
        chinese = translations["zh"][key]
        assert english.strip() and chinese.strip(), key
        assert sorted(findall(r"\{\w+\}", english)) == sorted(findall(r"\{\w+\}", chinese)), key


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is optional for the zero-build frontend")
@pytest.mark.parametrize("filename", ["app.js", "i18n.js"])
def test_frontend_javascript_syntax(client, filename):
    import subprocess

    script = client.get(f"/static/{filename}")
    assert script.status_code == 200
    result = subprocess.run(
        ["node", "--input-type=module", "--check"],
        input=script.text, encoding="utf-8", capture_output=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_frontend_vendored_3dmol_is_served_without_network(client, monkeypatch):
    def unexpected_download(*args, **kwargs):
        pytest.fail("The bundled 3Dmol.js must be served without a network request")

    monkeypatch.setattr(server, "urlopen", unexpected_download)
    bundled = ROOT / "web_app" / "static" / "vendor" / "3Dmol-min.js"
    assert bundled.is_file() and bundled.stat().st_size > 0
    response = client.get("/vendor/3Dmol-min.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
    assert response.content == bundled.read_bytes()
    assert b"createViewer" in response.content


@pytest.mark.skipif(os.name == "nt", reason="POSIX fake Gaussian executable")
def test_gauxtb_submit_auto_rewrites_gjf_header_without_manual_save(client, tmp_path):
    import time

    work = tmp_path / "work"
    work.mkdir()
    gjf = work / "react.gjf"
    gjf.write_text(
        "%mem=16GB\n%nproc=20\n%chk=react.chk\n#p b3lyp/def2svp opt freq\n\nNormal DFT\n\n0 1\nH 0.0 0.0 0.0\n",
        encoding="utf-8",
    )
    original_text = gjf.read_text(encoding="utf-8")
    assert "external='python runxtb.py'" not in original_text

    # Fake g16 exits with error after recording the gjf content it received
    seen_file = work / "seen_gjf.txt"
    fake = _write_executable(tmp_path / "fake_g16", f"""\
import shutil, sys
from pathlib import Path
shutil.copyfile(sys.argv[1], {str(seen_file)!r})
Path(sys.argv[2]).write_text("Entering Gaussian System\\nError termination\\n", encoding="utf-8")
sys.exit(1)
""")
    resp = client.post("/api/jobs/submit", json={
        "mode": "gauxtb", "working_dir": str(work), "gjf_path": str(gjf),
        "g16_override": str(fake),
    })
    assert resp.status_code == 200
    for _ in range(50):
        if not client.get("/api/jobs/status").json()["running"]:
            break
        time.sleep(0.05)

    assert seen_file.is_file()
    rewritten = seen_file.read_text(encoding="utf-8")
    assert "%nproc=1" in rewritten
    assert "#p opt(nomicro,calcall,ts,noeigen) external='python runxtb.py'" in rewritten
    assert (work / "react.gjf.bak").is_file()
    assert (work / "runxtb.py").is_file()


def test_gauxtb_edit_header_locks_route_and_generates_runxtb(client, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    gjf = work / "react.gjf"
    gjf.write_text(
        "%mem=16GB\n%nproc=20\n%chk=react.chk\n#p b3lyp/def2svp opt freq\n\nNormal DFT\n\n0 1\nH 0.0 0.0 0.0\n",
        encoding="utf-8",
    )
    resp = client.post("/api/gjf/edit", json={
        "gjf_path": str(gjf), "mode": "gauxtb", "mem": "24GB", "nproc": "12",
        "route": "#p b3lyp/6-31g", "backup": True,
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert Path(data["runxtb_path"]) == work / "runxtb.py"
    assert (work / "runxtb.py").is_file()
    content = gjf.read_text(encoding="utf-8")
    assert "%mem=24GB" in content
    assert "%nproc=1" in content
    assert "#p opt(nomicro,calcall,ts,noeigen) external='python runxtb.py'" in content


@pytest.mark.skipif(os.name == "nt", reason="POSIX fake Gaussian executable")
def test_gauxtb_pipeline_ts_rename_unified_archive_and_dft_nproc(client, tmp_path, monkeypatch):
    import time

    work = tmp_path / "work"
    work.mkdir()
    archive = tmp_path / "archives"
    gjf = work / "DA.gjf"
    gjf.write_text(
        "%mem=16GB\n%nproc=16\n%chk=DA.chk\n#p b3lyp/def2svp opt\n\nDiels-Alder\n\n0 1\nH 0.0 0.0 0.0\n",
        encoding="utf-8",
    )

    recorded_calls = {}

    def fake_out_to_gjf(out_path, output_dir="", original_gjf="", mem="30GB", nproc="20", **_kwargs):
        recorded_calls["irc"] = {"out_path": out_path, "output_dir": output_dir, "mem": mem, "nproc": nproc}
        target = Path(output_dir) / f"{Path(out_path).stem}_IRC.gjf"
        target.write_text(
            f"%mem={mem}\n%nproc={nproc}\n%chk={target.stem}.chk\n"
            "#p IRC(maxpoint=25,lqa,calcall) external='python runxtb.py'\n\nIRC\n\n0 1\nH 0 0 0\n",
            encoding="utf-8",
        )
        return True, f"[OK] Converted -> {target.name}", str(target)

    def fake_extract_irc_ts(irc_out_path, output_dir="", original_gjf="", mem="30GB", nproc="20", **_kwargs):
        recorded_calls["dft_ts"] = {"irc_out_path": irc_out_path, "output_dir": output_dir, "mem": mem, "nproc": nproc}
        target = Path(output_dir) / f"{Path(irc_out_path).stem}_TS.gjf"
        target.write_text(
            f"%mem={mem}\n%nproc={nproc}\n%chk={target.stem}.chk\n"
            "#p b3lyp def2svp opt=(ts,calcfc,noeigen) freq em=gd3bj scf=xqc\n\nDFT TS\n\n0 1\nH 0 0 0\n",
            encoding="utf-8",
        )
        return True, f"[OK] Extracted -> {target.name}", str(target)

    monkeypatch.setattr(server.ase_tools, "out_to_gjf", fake_out_to_gjf)
    monkeypatch.setattr(server.ase_tools, "extract_irc_ts_to_gjf", fake_extract_irc_ts)

    fake = _write_executable(tmp_path / "g16", f"""\
import shutil, sys
from pathlib import Path

source = Path(sys.argv[1])
assert (Path.cwd() / "runxtb.py").is_file(), "runxtb.py missing!"
output = {str(DA_IRC_OUT)!r} if source.stem.endswith("_IRC") else {str(DA_TS_OUT)!r}
shutil.copyfile(output, sys.argv[2])
Path("xtbrestart").touch()
source.with_suffix(".chk").write_text("chk", encoding="utf-8")
""")

    resp = client.post("/api/jobs/submit", json={
        "mode": "gauxtb", "working_dir": str(work), "gjf_path": str(gjf),
        "output_dir": str(archive), "g16_override": str(fake),
    })
    assert resp.status_code == 200
    for _ in range(100):
        status = client.get("/api/jobs/status").json()
        if not status["running"]:
            break
        time.sleep(0.05)

    assert status["last_error"] == ""
    assert status["stages"] == {"ts": "completed", "irc": "completed", "organize": "completed", "dft_ts": "completed"}

    # TS output renamed DA.out -> DA_TS.out before IRC conversion
    assert Path(recorded_calls["irc"]["out_path"]).name == "DA_TS.out"
    assert recorded_calls["irc"]["nproc"] == "1"
    # DFT TS extraction keeps original non-1 nproc (16) instead of locked 1
    assert recorded_calls["dft_ts"]["nproc"] == "16"

    # Everything archived together under <archive>/DA/
    bundle = archive / "DA"
    assert (bundle / "DA.gjf").is_file()
    assert (bundle / "DA_TS.out").is_file()
    assert (bundle / "DA_TS_IRC.gjf").is_file()
    assert (bundle / "DA_TS_IRC.out").is_file()
    assert (bundle / "DA_TS_IRC_TS.gjf").is_file()
    assert (bundle / "DA_TS_IRC_irc_curve.png").is_file()
    assert (bundle / "irc_path_energy.csv").is_file()
    assert (bundle / "DA.chk").is_file()
    assert (bundle / "DA_TS_IRC.chk").is_file()
    assert Path(status["out_path"]) == bundle / "DA_TS.out"
    assert Path(status["irc_out_path"]) == bundle / "DA_TS_IRC.out"
    assert Path(status["dft_ts_gjf"]) == bundle / "DA_TS_IRC_TS.gjf"
    assert (work / "DA.gjf").is_file()
    assert (work / "runxtb.py").is_file()
    assert not (work / "xtbrestart").exists()
    assert not (work / ".gauxtb_scratch").exists()
