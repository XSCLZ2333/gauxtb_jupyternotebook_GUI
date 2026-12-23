"""
Comprehensive unit tests covering all notebook functional modules (Cells 0/2/4/6/8/10/12)
and standalone scripts (tools/, convert_out_to_gjf_ASE_step2.py, batch_modify_gjf_header.py).
"""
import importlib.util
import json
import stat
import sys
import tempfile
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NB_PATH = ROOT / "gauxtb_gui.ipynb"
DA_OUT_DIR = ROOT / "test" / "DA" / "outputs"
DA_IRC_OUT = DA_OUT_DIR / "DA_TS_IRC.out"
DA_IRC_CSV = DA_OUT_DIR / "irc_path_energy.csv"
DA_GJF = DA_OUT_DIR / "DA.gjf"


def _load_nb():
    return json.loads(NB_PATH.read_text(encoding="utf-8"))


def _exec_cell(cell_idx: int, extra_ns=None, stop_marker=None):
    nb = _load_nb()
    src = "".join(nb["cells"][cell_idx]["source"])
    if stop_marker:
        pos = src.find(stop_marker)
        assert pos >= 0, f"Cell {cell_idx} missing marker: {stop_marker}"
        src = src[:pos]
    ns = {"__name__": f"__test_cell_{cell_idx}__"}
    if extra_ns:
        ns.update(extra_ns)
    exec(compile(src, f"<cell{cell_idx}>", "exec"), ns)
    return ns


def _import_script(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ==================== Cell 0 ====================

def test_cell0_rejects_directory_as_gaussian_path():
    ns0 = _exec_cell(
        0,
        stop_marker="# Run environment check and export global path variables for subsequent cells",
    )
    with tempfile.TemporaryDirectory() as d:
        assert ns0["resolve_gaussian_path"](d) is None


def test_cell0_checks_include_matplotlib_and_numpy():
    ns0 = _exec_cell(
        0,
        stop_marker="# Run environment check and export global path variables for subsequent cells",
    )
    info = ns0["collect_environment_info"]()
    assert "matplotlib" in info["checks"]
    assert "numpy" in info["checks"]


# ==================== Cell 2: GJF Header Editor ====================

def test_cell2_find_title_line_handles_multiline_route_and_numeric_title():
    ns2 = _exec_cell(2)
    lines = [
        "%mem=8GB",
        "%nproc=4",
        "#p b3lyp/def2svp opt=(ts,calcfc)",
        "   freq em=gd3bj",
        "",
        "100 200",
        "Second title line",
        "",
        "-1 2",
        "H 0.0 0.0 0.0",
    ]
    assert ns2["find_title_line"](lines) == 5


def test_cell2_find_title_line_rejects_floats_and_zero_mult():
    ns2 = _exec_cell(2)
    assert ns2["_is_charge_mult_line"]("1.5 2.0") is False
    assert ns2["_is_charge_mult_line"]("0 0") is False
    assert ns2["_is_charge_mult_line"]("-1 2") is True


def test_cell2_modify_single_gjf_preserves_oldchk_title_and_creates_backup():
    ns2 = _exec_cell(2)
    sample = (
        "%mem=4GB\r\n"
        "%oldchk=prev.chk\r\n"
        "%chk=old.chk\r\n"
        "#p hf/3-21g\r\n"
        "   opt\r\n"
        "\r\n"
        "100 200\r\n"
        "Line 2 of title\r\n"
        "\r\n"
        "-1 2\r\n"
        "C 0.0 0.0 0.0\r\n"
    )
    with tempfile.TemporaryDirectory() as d:
        gjf = Path(d) / "mol.gjf"
        gjf.write_bytes(sample.encode("utf-8"))
        ok, msg, orig = ns2["modify_single_gjf"](
            str(gjf), mem="16GB", nproc="8", route_line="#p b3lyp/def2svp freq", backup=True
        )
        assert ok, msg
        assert "#p hf/3-21g" in orig and "opt" in orig
        assert (Path(d) / "mol.gjf.bak").is_file()
        updated = gjf.read_text(encoding="utf-8")
        assert "\r" not in updated
        assert (
            "%mem=16GB\n%nproc=8\n%oldchk=prev.chk\n%chk=mol.chk\n"
            "#p b3lyp/def2svp freq\n\n100 200\nLine 2 of title\n\n-1 2\nC 0.0 0.0 0.0"
        ) in updated


# ==================== Cell 4: Gaussian Submission ====================

def test_cell4_find_g16_rejects_directory():
    ns4 = _exec_cell(4)
    with tempfile.TemporaryDirectory() as d:
        ns4["G16_PATH"] = d
        ns4["GAUSSIAN_PATH"] = d
        assert ns4["find_g16"]() is None


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell wrapper script test")
def test_cell4_submit_gaussian_enforces_timeout_and_termination_check():
    ns4 = _exec_cell(4)
    with tempfile.TemporaryDirectory() as d:
        gjf = Path(d) / "job.gjf"
        gjf.write_text("#p hf/3-21g\n\ntitle\n\n0 1\nH 0 0 0\n", encoding="utf-8")

        # 1. Timeout must interrupt a hanging process
        sleeper = Path(d) / "fake_g16_sleep.sh"
        sleeper.write_text("#!/bin/sh\nsleep 10\n", encoding="utf-8")
        sleeper.chmod(sleeper.stat().st_mode | stat.S_IEXEC)
        ok, msg, _ = ns4["submit_gaussian"](str(gjf), g16_path=str(sleeper), timeout=1)
        assert ok is False
        assert "timed out" in msg.lower()

        # 2. Exit code 0 with Error termination in .out must fail
        err_g16 = Path(d) / "fake_g16_err.sh"
        err_g16.write_text(
            "#!/bin/sh\nprintf 'Entering Gaussian System\\nError termination via Lnk1e\\n' > \"$2\"\nexit 0\n",
            encoding="utf-8",
        )
        err_g16.chmod(err_g16.stat().st_mode | stat.S_IEXEC)
        ok, msg, _ = ns4["submit_gaussian"](str(gjf), g16_path=str(err_g16), timeout=5)
        assert ok is False
        assert "Error termination" in msg

        # 3. Exit code 0 with Normal termination succeeds
        ok_g16 = Path(d) / "fake_g16_ok.sh"
        ok_g16.write_text(
            "#!/bin/sh\nprintf 'Entering Gaussian System\\nNormal termination of Gaussian 16\\n' > \"$2\"\nexit 0\n",
            encoding="utf-8",
        )
        ok_g16.chmod(ok_g16.stat().st_mode | stat.S_IEXEC)
        ok, msg, out_p = ns4["submit_gaussian"](str(gjf), g16_path=str(ok_g16), timeout=5)
        assert ok is True
        assert Path(out_p).is_file()


# ==================== Cell 6: Whitelist-Safe Cleanup ====================

def test_cell6_cleanup_whitelist_preserves_unrelated_user_files():
    ns6 = _exec_cell(6)
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        keep_files = [
            wd / "DA.gjf",
            wd / "DA.gjf.bak",
            wd / "other_molecule.gjf",
            wd / "other_molecule.out",
            wd / "runxtb.py",
            wd / "README.md",
            wd / "notes.txt",
        ]
        scratch_files = [
            wd / "xtb_std.out",
            wd / "xtbrestart",
            wd / "xtbhess.xyz",
            wd / "gau_xtb.xyz",
            wd / "energy",
            wd / "gradient",
            wd / "hessian",
            wd / "Gau-12345.EIn",
            wd / "Gau-12345.EOu",
            wd / "DA.rwf",
        ]
        for p in keep_files + scratch_files:
            p.write_text("dummy", encoding="utf-8")

        removed = ns6["cleanup_intermediate_files"](str(wd), "DA")
        assert removed == len(scratch_files)
        for p in keep_files:
            assert p.exists(), f"User file was wrongly deleted: {p.name}"
        for p in scratch_files:
            assert not p.exists(), f"Scratch file was not cleaned: {p.name}"


# ==================== Cell 8: ASE & IRC TS Extraction ====================

def test_cell8_extract_charge_mult_ignores_numeric_title():
    ns8 = _exec_cell(8)
    with tempfile.TemporaryDirectory() as d:
        gjf = Path(d) / "test.gjf"
        gjf.write_text(
            "%mem=4GB\n#p b3lyp/def2svp\n\n2026 08\n\n-1 2\nH 0 0 0\n",
            encoding="utf-8",
        )
        assert ns8["extract_charge_mult_from_gjf"](str(gjf)) == (-1, 2)


def test_cell8_parse_irc_summary_prefers_rxcoord_zero_over_energy_crossing():
    ns8 = _exec_cell(8)
    fake_out = (
        "Summary of reaction path following\n"
        "     Energy    RxCoord\n"
        "--------------------------\n"
        "   1   0.00000  -2.00000\n"
        "   2  -0.00500  -1.00000\n"
        "   3   0.00000   0.00000\n"
        "   4  -0.01000   1.00000\n"
        "--------------------------\n"
    )
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "irc.out"
        p.write_text(fake_out, encoding="utf-8")
        ts_row, n_rev, n_fwd, total = ns8["parse_irc_summary"](str(p))
        assert (ts_row, n_rev, n_fwd, total) == (3, 2, 1, 4)


def test_cell8_extract_irc_ts_to_gjf_uses_ts_route_and_custom_method(monkeypatch):
    """Verify extract_irc_ts_to_gjf picks frame 0 TS, writes opt=(ts,calcfc,noeigen), and honors method/basis"""
    ns2 = _exec_cell(2)
    ns8 = _exec_cell(8, extra_ns={"modify_single_gjf": ns2["modify_single_gjf"]})

    captured = {}
    fake_ase = types.ModuleType("ase")
    fake_ase_io = types.ModuleType("ase.io")

    def fake_read(path, index=":"):
        assert index == ":"
        return ["FRAME_0_TS", "FRAME_1_FWD", "FRAME_2_REV"]

    def fake_write(filename, atoms, format=None, method="", basis="", charge=0, mult=1):
        captured["atoms"] = atoms
        captured["charge"] = charge
        captured["mult"] = mult
        Path(filename).write_text(
            f"#p {method}/{basis}\n\nGaussian input prepared by ASE\n\n{charge} {mult}\nC 0.0 0.0 0.0\n",
            encoding="utf-8",
        )

    fake_ase_io.read = fake_read
    fake_ase_io.write = fake_write
    fake_ase.io = fake_ase_io
    monkeypatch.setitem(sys.modules, "ase", fake_ase)
    monkeypatch.setitem(sys.modules, "ase.io", fake_ase_io)

    with tempfile.TemporaryDirectory() as d:
        ok, msg, gjf_path = ns8["extract_irc_ts_to_gjf"](
            str(DA_IRC_OUT),
            output_dir=d,
            original_gjf=str(DA_GJF),
            method="M062X",
            basis="6-311G(d,p)",
            mem="16GB",
            nproc="8",
        )
        assert ok, msg
        assert captured["atoms"] == "FRAME_0_TS"
        assert (captured["charge"], captured["mult"]) == (0, 1)
        text = Path(gjf_path).read_text(encoding="utf-8")
        assert "%mem=16GB" in text
        assert "%nproc=8" in text
        assert "#p m062x 6-311G(d,p) opt=(ts,calcfc,noeigen) freq em=gd3bj scf=xqc" in text
        assert "\n0 1\n" in text


# ==================== Cell 10: IRC Plotting ====================

def test_cell10_parse_and_plot_real_da_irc():
    pytest.importorskip("matplotlib")
    ns10 = _exec_cell(10)
    energies, rxcoords = ns10["parse_irc_table"](str(DA_IRC_OUT))
    assert len(energies) == 46
    assert len(rxcoords) == 46
    png_bytes, info = ns10["plot_irc_curve"](str(DA_IRC_OUT), title="DA Test")
    assert png_bytes is not None and png_bytes.startswith(b"\x89PNG")
    assert "46" in info


# ==================== Cell 12: GUI Regression Contracts ====================

def test_cell12_review_regression_contracts():
    nb = _load_nb()
    src12 = "".join(nb["cells"][12]["source"])
    assert "[modify_btn, preview3d_btn, submit_btn, organize_btn, convert_btn, status_label]" in src12
    assert "_HAS_TK" in src12
    assert "def _finish_task():" in src12
    assert "chained_irc = True" in src12
    assert "frame_index=0" in src12
    assert "resolve_formchk_path(effective_g16_snapshot)" in src12
    assert "_html.escape(" in src12
    assert "timeout=10" in src12
    assert "urlretrieve" not in src12
    assert src12.count("def _tlog(") == 1
    for c in nb["cells"]:
        if c["cell_type"] == "code":
            assert c["outputs"] == []


# ==================== Standalone Scripts ====================

def test_plot_irc_from_csv_handles_gui_bom_capitalized_csv_and_direction():
    pytest.importorskip("matplotlib")
    mod = _import_script("plot_irc_from_csv", "tools/plot_irc_from_csv.py")
    energies, rxcoords = mod.read_irc_csv(str(DA_IRC_CSV))
    assert len(energies) == 46
    assert rxcoords[0] < 0 < rxcoords[-1]
    with tempfile.TemporaryDirectory() as d:
        out_png = Path(d) / "out.png"
        rc = mod.plot_from_csv(str(DA_IRC_CSV), str(out_png), "DA IRC")
        assert rc == 0
        assert out_png.is_file() and out_png.read_bytes().startswith(b"\x89PNG")


def test_plot_irc_debug_handles_capitalized_bom_csv():
    pytest.importorskip("matplotlib")
    mod = _import_script("plot_irc_debug", "tools/plot_irc_debug.py")
    with tempfile.TemporaryDirectory() as d:
        out_png = Path(d) / "debug.png"
        rc = mod.plot_from_csv(str(DA_IRC_CSV), str(out_png), "Debug IRC")
        assert rc == 0
        assert out_png.is_file()


def test_convert_step2_parses_charge_mult_and_summary():
    mod = _import_script("convert_step2", "convert_out_to_gjf_ASE_step2.py")
    assert mod.parse_charge_mult_from_out(str(DA_IRC_OUT)) == (0, 1)
    ts_row, n_rev, n_fwd, total = mod.parse_irc_summary(str(DA_IRC_OUT))
    assert (ts_row, n_rev, n_fwd, total) == (25, 24, 21, 46)


def test_batch_gjf_header_script_preserves_link1_and_creates_backup():
    mod = _import_script("batch_gjf", "batch_modify_gjf_header.py")
    sample = (
        "%mem=4GB\n"
        "%nproc=2\n"
        "#p hf/3-21g\n"
        "   opt\n"
        "\n"
        "2026 01\n"
        "\n"
        "0 1\n"
        "H 0.0 0.0 0.0\n"
        "\n"
        "--Link1--\n"
        "%chk=mol.chk\n"
        "#p b3lyp/def2svp freq geom=allcheck\n"
    )
    with tempfile.TemporaryDirectory() as d:
        gjf = Path(d) / "mol.gjf"
        gjf.write_text(sample, encoding="utf-8")
        cnt, errs = mod.modify_gjf_files(d)
        assert cnt == 1 and errs == []
        assert (Path(d) / "mol.gjf.bak").is_file()
        result = gjf.read_text(encoding="utf-8")
        assert "--Link1--\n%chk=mol.chk\n#p b3lyp/def2svp freq geom=allcheck" in result
        assert "2026 01\n\n0 1\nH 0.0 0.0 0.0" in result
        assert "%chk=mol.chk\n#p b3lyp def2svp opt=gdiis freq em=gd3bj scf=xqc\n\n2026 01" in result
