import csv
import io
import json
import os
import sys
import threading
import time
import types
from pathlib import Path

import pytest

# The pytest console script does not put an uninstalled checkout on sys.path.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gauxtb_core import (
    ATOMIC_SYMBOLS,
    HARTREE_TO_KCAL,
    OutProgressParser,
    OutTailWatcher,
    atoms_to_xyz,
    auto_organize_outputs,
    check_python,
    check_python_package,
    cleanup_intermediate_files,
    cleanup_scratch_dir,
    clear_g16_pref,
    collect_environment_info,
    collect_output_files,
    ensure_runxtb,
    export_irc_csv,
    export_trajectory_xyz,
    extract_charge_mult_from_gjf,
    extract_irc_trajectory,
    extract_irc_ts_to_gjf,
    extract_ts_energy,
    find_g16,
    find_title_line,
    find_ts_output,
    get_prefs_path,
    list_output_folder,
    load_prefs,
    modify_gjf_batch,
    modify_single_gjf,
    move_output_files,
    out_to_gjf,
    parse_irc_summary,
    parse_irc_table,
    parse_molecule_xyz,
    parse_orientation_block,
    plot_irc_curve,
    read_gjf_header,
    resolve_formchk_path,
    resolve_gaussian_path,
    save_prefs,
    submit_gaussian,
)
from gauxtb_core.ase_tools import _parse_int_charge_mult
from gauxtb_core.gjf import _is_charge_mult_line
from gauxtb_core.runner import _build_gaussian_env, _check_gaussian_termination

DA_DIR = ROOT / "test" / "DA" / "outputs"
DA_IRC_OUT = DA_DIR / "DA_TS_IRC.out"
DA_GJF = DA_DIR / "DA.gjf"
SIMPLE_GJF = "#p hf/3-21g\n\ntitle\n\n0 1\nH 0 0 0\n\n"
CONVERGENCE = """\
 Maximum Force            0.000120     0.000450     YES
 RMS     Force            0.000040     0.000300     YES
 Maximum Displacement     0.002100     0.001800     NO
 RMS     Displacement     0.000420     0.001200     YES
"""


def _orientation(name="Input", z=1.089):
    return f"""\
                          {name} orientation:
 ---------------------------------------------------------------------
 Center     Atomic      Atomic             Coordinates (Angstroms)
 Number     Number       Type             X           Y           Z
 ---------------------------------------------------------------------
      1          6           0        0.000000    0.000000    0.000000
      2          1           0        0.000000    0.000000    {z:.6f}
 ---------------------------------------------------------------------
"""


@pytest.fixture
def gjf(tmp_path):
    path = tmp_path / "mol.gjf"
    path.write_text(SIMPLE_GJF, encoding="utf-8")
    return path


def test_prefs_roundtrip_and_clear(monkeypatch, tmp_path):
    monkeypatch.delenv("GAUXTB_PREFS_PATH", raising=False)
    assert get_prefs_path() == Path.home() / ".gauxtb_studio" / "prefs.json"
    path = tmp_path / "nested" / "prefs.json"
    monkeypatch.setenv("GAUXTB_PREFS_PATH", str(path))
    assert get_prefs_path() == path
    assert load_prefs() == {"g16_path": "", "last_working_dir": ""}
    expected = {"g16_path": "/opt/g16/g16", "last_working_dir": "/work/分子"}
    assert save_prefs(**expected) == expected
    assert json.loads(path.read_text(encoding="utf-8")) == load_prefs() == expected
    assert clear_g16_pref() == {"g16_path": "", "last_working_dir": expected["last_working_dir"]}
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("invalid_json", [b"{oops", b'"invalid shape"', b"\xff"])
def test_prefs_recovers_from_malformed_json(monkeypatch, tmp_path, invalid_json):
    path = tmp_path / "prefs.json"
    path.write_bytes(invalid_json)
    monkeypatch.setenv("GAUXTB_PREFS_PATH", str(path))
    assert load_prefs() == {"g16_path": "", "last_working_dir": ""}
    assert save_prefs(last_working_dir="/work") == {"g16_path": "", "last_working_dir": "/work"}


def test_environment_resolution_and_explicit_override(monkeypatch, tmp_path):
    path_dir = tmp_path / "path"
    path_dir.mkdir()
    path_g16 = path_dir / ("g16.exe" if os.name == "nt" else "g16")
    path_g16.touch(mode=0o755)
    monkeypatch.setenv("PATH", str(path_dir))

    g16 = tmp_path / "g16.exe"
    formchk = tmp_path / "formchk.exe"
    g16.touch()
    formchk.touch()
    assert resolve_gaussian_path(tmp_path) is None
    assert resolve_gaussian_path(g16) == str(g16)
    assert resolve_formchk_path(g16) == str(formchk)
    assert resolve_gaussian_path("") == str(path_g16)
    assert find_g16(gaussian_path=str(path_g16)) == str(path_g16)
    assert find_g16(str(g16), gaussian_path=str(path_g16)) == str(g16)

    missing = str(tmp_path / "missing")
    assert find_g16(gaussian_path=missing) is None
    assert collect_environment_info(gaussian_path=missing)["paths"]["g16"] is None
    info = collect_environment_info(gaussian_path=str(g16))
    assert info["paths"]["g16"] == str(g16)
    assert info["paths"]["formchk"] == str(formchk)
    assert info["checks"]["g16"] is True
    assert {"ase", "matplotlib", "gauxtb_pkg", "numpy"} <= info["checks"].keys()


def test_python_environment_checks(monkeypatch):
    ok, message = check_python()
    assert ok and sys.executable in message
    assert check_python_package("display name", "json")
    assert not check_python_package("gauxtb_nonexistent_package")

    def broken_import(_name):
        raise OSError("could not load shared library")

    monkeypatch.setattr("gauxtb_core.env.importlib.import_module", broken_import)
    assert not check_python_package("broken")


def test_gjf_read_and_edit_preserves_numeric_title_oldchk_and_link1(tmp_path):
    path = tmp_path / "ts.gjf"
    second_link = "--Link1--\n%chk=ts.chk\n#p freq geom=allcheck\n"
    original = (
        "%mem=8GB\n%nprocshared=4\n%oldchk=prev.chk\n%chk=ts.chk\n"
        "#p b3lyp/def2svp\n   opt=(ts,calcfc)\n\n"
        "100 200\nSecond title line\n\n-1 2\nH 0.0 0.0 0.0\n\n"
        + second_link
    )
    raw = original.replace("\n", "\r\n").encode()
    path.write_bytes(raw)
    assert find_title_line(original.splitlines()) == 7
    assert read_gjf_header(path) == {
        "mem": "8GB", "nproc": "4", "chk": "ts.chk", "route": "#p b3lyp/def2svp opt=(ts,calcfc)",
        "charge": -1, "mult": 2, "title": "100 200\nSecond title line",
    }
    assert extract_charge_mult_from_gjf(path) == (-1, 2)
    assert _parse_int_charge_mult("-1 2") == (-1, 2)
    assert not _is_charge_mult_line("1.5 2.0")
    assert not _is_charge_mult_line("0 0")

    ok, message, previous_route = modify_single_gjf(
        path, "16GB", "12", "#p m062x/def2tzvp freq", chk_name="updated.chk"
    )
    assert ok, message
    assert previous_route == "#p b3lyp/def2svp opt=(ts,calcfc)"
    assert path.with_suffix(".gjf.bak").read_bytes() == raw
    assert path.read_text(encoding="utf-8") == (
        "%mem=16GB\n%nproc=12\n%oldchk=prev.chk\n%chk=updated.chk\n"
        "#p m062x/def2tzvp freq\n\n100 200\nSecond title line\n\n-1 2\nH 0.0 0.0 0.0\n\n"
        + second_link
    )


def test_gjf_batch_handles_subdirectories_and_reports_errors(gjf):
    folder = gjf.parent / "nested"
    folder.mkdir()
    nested = folder / "nested.GJF"
    nested.write_text(SIMPLE_GJF, encoding="utf-8")
    bad = folder / "bad.gjf"
    bad.write_text("invalid", encoding="utf-8")

    count, details = modify_gjf_batch(gjf.parent, mem="4GB", backup=False)
    assert count == 2
    assert "1 failed" in details[-1]
    assert "%mem=4GB" in nested.read_text(encoding="utf-8")
    assert not gjf.with_suffix(".gjf.bak").exists()
    assert bad.read_text(encoding="utf-8") == "invalid"


def test_files_cleanup_and_runxtb_isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    work = tmp_path / "work"
    runxtb = ensure_runxtb(work)
    assert runxtb == work / "runxtb.py"
    assert "GauXTB" in runxtb.read_text(encoding="utf-8")
    assert not (tmp_path / "runxtb.py").exists()
    runxtb.write_text("# custom helper\n", encoding="utf-8")
    ensure_runxtb(work)
    assert runxtb.read_text(encoding="utf-8") == "# custom helper\n"

    scratch = work / ".gauxtb_scratch"
    scratch.mkdir()
    (scratch / "Gau-1001.rwf").touch()
    artifacts = ["xtbrestart", "xtbhess.xyz", "gau_xtb.xyz", "Gau-12345.EIn", "mol.rwf"]
    user_files = ["mol.gjf", "mol.gjf.bak", "other.out", "notes.txt"]
    for filename in artifacts + user_files:
        (work / filename).touch()
    (work / "xtb.out").mkdir()

    assert cleanup_intermediate_files(work, "mol") == len(artifacts)
    assert all(not (work / name).exists() for name in artifacts)
    assert all((work / name).is_file() for name in user_files)
    assert (work / "xtb.out").is_dir()
    assert cleanup_scratch_dir(work) is True
    assert not scratch.exists()
    assert cleanup_scratch_dir(work) is False


@pytest.mark.skipif(os.name == "nt", reason="Creating symlinks on Windows can require privileges")
def test_cleanup_scratch_does_not_follow_symlinks(tmp_path):
    other = tmp_path / "data"
    other.mkdir()
    sample = other / "research.out"
    sample.touch()
    (tmp_path / ".gauxtb_scratch").symlink_to(other, target_is_directory=True)
    assert cleanup_scratch_dir(tmp_path) is False
    assert sample.is_file()


def test_output_archiving_preserves_collisions_and_unrelated_files(gjf):
    source = gjf.parent
    out = source / "mol.OUT"
    out.write_text("new output", encoding="utf-8")
    (source / "mol.chk").touch()
    (source / "other.out").touch()
    archive = source / "archive"
    archive.mkdir()
    collision = archive / out.name
    collision.write_text("old output", encoding="utf-8")

    assert collect_output_files(source, "mol") == [out, source / "mol.chk"]
    count, details = move_output_files([out], archive, copy_mode=True)
    assert count == 1 and "mol_1.OUT" in details[0]
    assert collision.read_text(encoding="utf-8") == "old output"

    ok, message, moved = auto_organize_outputs(source, archive, "mol")
    assert ok, message
    assert set(map(Path, moved)) == {archive / "mol" / "mol.OUT", archive / "mol" / "mol.chk"}
    assert not out.exists() and gjf.is_file() and (source / "other.out").is_file()
    items = {item["name"]: item for item in list_output_folder(archive)}
    assert items["mol"]["is_dir"] and items[str(Path("mol") / "mol.OUT")]["size"] == len("new output")


def test_build_gaussian_env_sets_exedir_and_scrdir(tmp_path, monkeypatch):
    g16 = tmp_path / "g16bin" / "g16.exe"
    g16.parent.mkdir()
    g16.touch()
    scratch = tmp_path / "work" / ".gauxtb_scratch"
    python_dir = str(Path(sys.executable).absolute().parent)
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path), python_dir]))
    env = _build_gaussian_env(str(g16), str(scratch))
    assert env["GAUSS_EXEDIR"] == str(g16.parent)
    assert env["GAUSS_SCRDIR"] == str(scratch) and scratch.is_dir()
    assert env["PATH"].split(os.pathsep)[:2] == [python_dir, str(g16.parent)]
    assert os.environ["PATH"].split(os.pathsep)[0] == str(tmp_path)


def test_orientation_parser_periodic_table_and_xyz():
    orientation = _orientation().splitlines()
    assert parse_orientation_block(orientation[:-1]) == []
    atoms = parse_orientation_block(orientation)
    assert atoms == [("C", 0, 0, 0), ("H", 0, 0, 1.089)]
    assert sorted(ATOMIC_SYMBOLS) == list(range(1, 119))
    assert parse_orientation_block(["1 118 0 0.00D+00 1.00D+00 0.0"]) == [("Og", 0, 1, 0)]
    assert atoms_to_xyz(atoms, "Geometry").splitlines()[:2] == ["2", "Geometry"]


def test_progress_parser_handles_incremental_opt_irc_xyz_and_termination():
    orientation = _orientation().splitlines()
    parser = OutProgressParser()
    assert parser.feed_lines(orientation[:-1]) == []
    structures = parser.feed_lines(orientation[-1:])
    assert len(structures) == 1 and structures[0]["atom_count"] == 2
    assert "C " in structures[0]["xyz"]

    scf = " SCF Done:  E(RB3LYP) = -40.5183892 A.U. after 7 cycles"
    convergence = CONVERGENCE.splitlines()
    assert parser.feed_lines([scf, *convergence[:3]]) == []
    events = parser.feed_lines([
        convergence[-1],
        " Energy= -1.1700D+01 NIter=0",
        *CONVERGENCE.replace("NO", "YES").splitlines(),
        " Point Number:  3  Path Number:  1",
        " Normal termination of Gaussian 16",
        " Error termination via Lnk1e",
    ])
    first, second, irc, normal, error = events
    assert first["type"] == "step" and first["kind"] == "opt"
    assert first["step"] == 1 and first["energy_ha"] == pytest.approx(-40.5183892)
    assert first["converged_count"] == 3
    assert first["convergence"]["max_disp"] == {"value": 0.0021, "threshold": 0.0018, "ok": False}
    assert second["step"] == 2 and second["energy_ha"] == pytest.approx(-11.7)
    assert second["converged_count"] == 4
    assert irc == {"type": "step", "kind": "irc", "path": 1, "point": 3}
    assert [normal["level"], error["level"]] == ["info", "error"]


def test_tail_watcher_drains_unterminated_last_line_on_stop(tmp_path):
    path = tmp_path / "live.out"
    events = []
    watcher = OutTailWatcher(path, events.append, poll_interval=60)
    watcher.start()
    try:
        path.write_bytes(b"Point Number: 2 Path Number: 1\r\nNormal termination of Gaussian 16")
    finally:
        watcher.stop()
    assert events == [
        {"type": "step", "kind": "irc", "path": 1, "point": 2},
        {"type": "log", "level": "info", "message": "Normal termination of Gaussian 16"},
    ]


def test_tail_watcher_respects_quiet_window_and_skips_idle_opens(tmp_path, monkeypatch):
    from gauxtb_core import runner

    path = tmp_path / "live.out"
    path.write_bytes(b"Point Number: 1 Path Number: 1\n")
    opens = 0
    real_open = runner._open_shared_read

    def counting_open(target):
        nonlocal opens
        opens += 1
        return real_open(target)

    monkeypatch.setattr(runner, "_open_shared_read", counting_open)
    events = []
    watcher = OutTailWatcher(path, events.append, poll_interval=0.05, quiet_window=0.2)

    # Freshly written file must NOT be opened during the quiet window.
    watcher._drain()
    assert opens == 0
    assert events == []
    assert watcher._deferred_poll is True

    # Once the quiet window passes, it opens once and parses the point.
    time.sleep(0.25)
    watcher._drain()
    assert opens == 1
    assert events == [{"type": "step", "kind": "irc", "path": 1, "point": 1}]

    # Subsequent idle ticks must NOT open the file again.
    watcher._drain()
    watcher._drain()
    assert opens == 1


def _write_executable(path, script):
    path.write_text(script, encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.mark.skipif(os.name == "nt", reason="POSIX fake Gaussian executable")
def test_submit_gaussian_isolates_workspace_and_streams_live_events(gjf, tmp_path):
    work = tmp_path / "target workspace"
    work.mkdir()
    (work / "mol.out").write_text("Error termination from an old run\n", encoding="utf-8")
    energy_and_progress = "Entering Gaussian System\nSCF Done: E(RHF) = -1.117000 A.U.\n" + CONVERGENCE
    fake = _write_executable(tmp_path / "fake g16", f"""#!{sys.executable}
import json
import os
import sys
import time
from pathlib import Path

Path("env.json").write_text(json.dumps({{
    "cwd": os.getcwd(), "scratch": os.environ["GAUSS_SCRDIR"], "exe": os.environ["GAUSS_EXEDIR"],
    "input": sys.argv[1],
}}))
Path(os.environ["GAUSS_SCRDIR"], "Gau-1001.rwf").touch()
print("Gaussian stdout", flush=True)
with open(sys.argv[2], "wb", buffering=0) as stream:
    progress = {energy_and_progress.encode()!r}
    stream.write(progress[:-2])
    time.sleep(0.1)
    stream.write(progress[-2:])
    deadline = time.monotonic() + 4
    while not Path("event-received").exists():
        if time.monotonic() >= deadline:
            raise SystemExit("optimization event did not arrive while Gaussian was running")
        time.sleep(0.02)
    stream.write(b"Normal termination of Gaussian 16")
""")
    seen, stdout, status = [], [], []

    def on_event(event):
        seen.append(event)
        if event["type"] == "step":
            (work / "event-received").touch()

    ok, message, output = submit_gaussian(
        str(gjf), g16_path=str(fake), working_dir=str(work), timeout=8,
        progress_callback=status.append, output_callback=stdout.append,
        progress_event_callback=on_event, poll_interval=0.02,
    )
    assert ok, message
    assert Path(output) == work / "mol.out"
    assert json.loads((work / "env.json").read_text(encoding="utf-8")) == {
        "cwd": str(work), "exe": str(tmp_path), "scratch": str(work / ".gauxtb_scratch"), "input": str(gjf),
    }
    assert not (tmp_path / ".gauxtb_scratch").exists()
    assert (work / ".gauxtb_scratch" / "Gau-1001.rwf").is_file()
    assert stdout == ["Gaussian stdout"]
    assert len(status) == 2
    assert len(seen) == 2 and seen[0]["energy_ha"] == pytest.approx(-1.117)
    assert seen[0]["converged_count"] == 3
    assert seen[1]["message"] == "Normal termination of Gaussian 16"


@pytest.mark.skipif(os.name == "nt", reason="POSIX fake Gaussian process tree")
@pytest.mark.parametrize("cancel_job", [True, False])
def test_submit_gaussian_cancels_or_times_out(gjf, cancel_job):
    fake = _write_executable(gjf.parent / "fake_g16", """#!/bin/sh
sleep 15 &
printf 'Point Number: 1 Path Number: 1\n' > "$2"
wait
""")
    cancel = threading.Event()
    seen = []

    def on_event(event):
        seen.append(event)
        if cancel_job:
            cancel.set()

    start = time.monotonic()
    ok, message, output = submit_gaussian(
        gjf.name, g16_path=str(fake), working_dir=str(gjf.parent), cancel_event=cancel, timeout=1,
        progress_event_callback=on_event, output_callback=lambda line: None, poll_interval=0.02,
    )
    assert not ok and Path(output).is_file()
    assert ("cancelled" if cancel_job else "timed out") in message.lower()
    assert time.monotonic() - start < 5
    assert seen == [{"type": "step", "kind": "irc", "path": 1, "point": 1}]


@pytest.mark.skipif(os.name == "nt", reason="POSIX fake Gaussian executable")
def test_submit_gaussian_checks_termination_even_on_zero_exit(gjf):
    fake = _write_executable(gjf.parent / "fake_g16", """#!/bin/sh
printf 'Entering Gaussian System\nError termination via Lnk1e\n' > "$2"
""")
    ok, message, output = submit_gaussian(gjf, g16_path=str(fake))
    assert not ok and "Error termination" in message
    assert not _check_gaussian_termination(Path(output))[0]
    (gjf.parent / "mol.out").write_text("Entering Gaussian System\n", encoding="utf-8")
    assert "missing" in _check_gaussian_termination(Path(output))[1]


def test_parse_molecule_xyz_supports_gjf_and_out():
    input_frame = parse_molecule_xyz(DA_GJF)
    assert input_frame["atom_count"] == 16
    assert input_frame["frame_count"] == 1 and input_frame["frame_index"] == 0
    first = parse_molecule_xyz(DA_IRC_OUT, frame_index=0)
    last = parse_molecule_xyz(DA_IRC_OUT)
    assert first["atom_count"] == input_frame["atom_count"]
    assert first["frame_count"] == 47 and last["frame_index"] == 46
    with pytest.raises(IndexError):
        parse_molecule_xyz(DA_IRC_OUT, frame_index=47)


def test_parse_molecule_xyz_accepts_atomic_numbers_and_freeze_flags(tmp_path):
    path = tmp_path / "geom.gjf"
    path.write_text(
        "#p hf/3-21g\n\n100 200\n\n0 1\n6 -1 1.0 2.0 3.0\nH 0 0 1\n\n",
        encoding="utf-8",
    )
    result = parse_molecule_xyz(path)
    assert result["xyz"].splitlines()[2:] == [
        "C 1.00000000 2.00000000 3.00000000", "H 0.00000000 0.00000000 1.00000000",
    ]


def test_extract_irc_trajectory_orders_46_real_da_frames_and_exports():
    from PIL import Image

    data = extract_irc_trajectory(DA_IRC_OUT)
    assert {key: value for key, value in data.items() if key != "frames"} == {
        "total_points": 46, "n_reverse": 24, "n_forward": 21, "ts_index": 24, "warning": None,
    }
    frames = data["frames"]
    assert len(frames) == 46
    assert [(f["path"], f["point"]) for f in frames] == (
        [(2, p) for p in range(24, 0, -1)] + [(1, p) for p in range(22)]
    )
    energies, coords = parse_irc_table(DA_IRC_OUT)
    assert coords == [f["rxcoord"] for f in frames] and energies == [f["energy_ha"] for f in frames]
    assert coords[0] < -6.8 and coords[24] == 0 and coords[-1] > 6.0
    assert all(a < b for a, b in zip(coords, coords[1:]))
    assert [frame["index"] for frame in frames if frame["is_ts"]] == [24]
    assert all(frame["energy_kcal"] == pytest.approx(frame["energy_ha"] * HARTREE_TO_KCAL) for frame in frames)

    # Verify the association with geometry, including that the recap is excluded.
    for ordered_index, printed_index in [(0, 45), (23, 22), (24, 0), (25, 1), (45, 21)]:
        preview = parse_molecule_xyz(DA_IRC_OUT, frame_index=printed_index)
        assert frames[ordered_index]["xyz"].splitlines()[2:] == preview["xyz"].splitlines()[2:]

    xyz_lines = export_trajectory_xyz(frames).splitlines()
    assert len(xyz_lines) == 46 * 18
    for index, frame in enumerate(frames):
        atom_count, comment, *geometry = xyz_lines[index * 18:(index + 1) * 18]
        assert atom_count == "16"
        assert comment.startswith(f"IRC Frame {index + 1}/46 | RxCoord=")
        assert geometry == frame["xyz"].splitlines()[2:]
    csv_bytes = export_irc_csv(frames)
    assert csv_bytes.startswith(b"\xef\xbb\xbfStep,RxCoord,Energy_Ha,Energy_kcal_mol")
    csv_rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
    assert len(csv_rows) == 46 and csv_rows[24]["Step"] == "25"
    assert float(csv_rows[0]["Energy_Ha"]) == frames[0]["energy_ha"]

    png, message = plot_irc_curve(DA_IRC_OUT, "DA Benchmark")
    assert png is not None and png.startswith(b"\x89PNG\r\n\x1a\n"), message
    with Image.open(io.BytesIO(png)) as image:
        image.verify()
        assert image.info["dpi"] == pytest.approx((300, 300), abs=0.1)


@pytest.mark.parametrize("reverse", [False, True])
def test_single_branch_irc_prefers_standard_orientation_and_ignores_recap(tmp_path, reverse):
    path = tmp_path / "one-way.out"
    ts = "    0.0     0.0"
    point = "   -0.1    -0.5" if reverse else "   -0.1     0.5"
    ordered = (point, ts) if reverse else (ts, point)
    path.write_text(
        _orientation("Z-Matrix", 1) + "Point Number: 0 Path Number: 1\n"
        + _orientation("Standard", 2) + _orientation("Input", 3)
        + "Point Number: 1 Path Number: 1\n" + _orientation("Input", 4)
        + "\nSummary of reaction path following\n---\nEnergy   RxCoord\n"
        + f"1 {ordered[0]}\n2 {ordered[1]}\n---\n",
        encoding="utf-8",
    )

    data = extract_irc_trajectory(path)
    assert data["warning"] is None
    assert data["ts_index"] == int(reverse)
    other = data["frames"][int(not reverse)]
    assert other["path"] == 1 and other["point"] == 1
    assert other["xyz"].splitlines()[-1].endswith("2.00000000")


def test_irc_missing_geometry_keeps_summary_alignment(tmp_path):
    path = tmp_path / "incomplete.out"
    path.write_text(
        _orientation() + "Point Number: 0 Path Number: 2\n"
        "Point Number: 1 Path Number: 1\n" + _orientation(z=2)
        + "Point Number: 2 Path Number: 1\n"
        "Summary of reaction path following\nEnergy RxCoord\n---\n"
        "1 0.0 0.0\n2 -0.01 0.5\n3 -0.02 1.0\n---\n",
        encoding="utf-8",
    )

    result = extract_irc_trajectory(path)
    assert "1 missing" in result["warning"]
    ts, missing, present = result["frames"]
    assert ts["path"] == 2 and ts["xyz"]
    assert missing["energy_ha"] == -0.01 and missing["xyz"] == ""
    assert present["energy_ha"] == -0.02 and present["xyz"].endswith("2.00000000\n")
    assert export_trajectory_xyz(result["frames"]).count("IRC Frame ") == 2


def test_ase_conversion_uses_notebook_geometry_defaults_and_dft_route(monkeypatch, tmp_path):
    fake_ase = types.ModuleType("ase")
    fake_io = types.ModuleType("ase.io")
    fake_ase.io = fake_io
    writes = []

    def read(stream, index, format):
        assert format == "gaussian-out"
        if index == ":":
            assert Path(stream.name) == DA_IRC_OUT
            return ["ts geometry", "forward geometry", "reverse geometry"]
        assert index == -1
        assert "\ufffd" in stream.read()
        return "last geometry"

    def write(filename, atoms, **options):
        writes.append((atoms, options))
        Path(filename).write_text(
            f"#p {options['method']}/{options['basis']}\n\nASE title\n\n"
            f"{options['charge']} {options['mult']}\nH 0 0 0\n",
            encoding="utf-8",
        )

    fake_io.read, fake_io.write = read, write
    monkeypatch.setitem(sys.modules, "ase", fake_ase)
    monkeypatch.setitem(sys.modules, "ase.io", fake_io)

    assert find_ts_output(DA_DIR / "DA_TS.out") == str(DA_DIR / "DA_TS.out")
    assert parse_irc_summary(DA_IRC_OUT) == (25, 24, 21, 46)
    assert extract_ts_energy(DA_IRC_OUT) == "-17.812259"
    ok, message, path = out_to_gjf(DA_DIR / "DA_TS.out", tmp_path, original_gjf=DA_GJF)
    assert ok, message
    assert writes[0][0] == "last geometry"
    header = read_gjf_header(path)
    assert (header["mem"], header["nproc"]) == ("8GB", "1")
    assert header["route"] == "#p IRC(maxpoint=25,lqa,calcall) external='python runxtb.py'"

    ok, message, path = extract_irc_ts_to_gjf(
        DA_IRC_OUT, tmp_path, DA_GJF, method="M062X", basis="6-311G(d,p)", mem="16GB", nproc="8"
    )
    assert ok, message
    assert writes[1][0] == "ts geometry"
    assert writes[1][1]["charge"] == 0 and writes[1][1]["mult"] == 1
    header = read_gjf_header(path)
    assert (header["mem"], header["nproc"]) == ("16GB", "8")
    assert header["route"] == "#p m062x 6-311G(d,p) opt=(ts,calcfc,noeigen) freq em=gd3bj scf=xqc"
