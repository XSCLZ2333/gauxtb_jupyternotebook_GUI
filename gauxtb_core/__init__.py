"""Shared backend for Gaussian and GauXTB workflows."""

from .ase_tools import (
    extract_charge_mult_from_gjf,
    extract_irc_ts_to_gjf,
    extract_ts_energy,
    find_ts_output,
    out_to_gjf,
    parse_irc_summary,
)
from .chemistry import ATOMIC_SYMBOLS, atoms_to_xyz, parse_orientation_block
from .env import (
    check_python,
    check_python_package,
    collect_environment_info,
    resolve_formchk_path,
    resolve_gaussian_path,
)
from .files import (
    auto_organize_outputs,
    cleanup_intermediate_files,
    cleanup_scratch_dir,
    collect_output_files,
    ensure_runxtb,
    list_output_folder,
    move_output_files,
)
from .gjf import find_title_line, modify_gjf_batch, modify_single_gjf, read_gjf_header
from .irc import (
    HARTREE_TO_KCAL,
    export_irc_csv,
    export_trajectory_xyz,
    extract_irc_trajectory,
    parse_irc_table,
    parse_molecule_xyz,
    plot_irc_curve,
)
from .prefs import clear_g16_pref, get_prefs_path, load_prefs, save_prefs
from .runner import OutProgressParser, OutTailWatcher, find_g16, submit_gaussian

__all__ = [
    "ATOMIC_SYMBOLS",
    "HARTREE_TO_KCAL",
    "OutProgressParser",
    "OutTailWatcher",
    "atoms_to_xyz",
    "auto_organize_outputs",
    "check_python",
    "check_python_package",
    "cleanup_intermediate_files",
    "cleanup_scratch_dir",
    "clear_g16_pref",
    "collect_environment_info",
    "collect_output_files",
    "ensure_runxtb",
    "export_irc_csv",
    "export_trajectory_xyz",
    "extract_charge_mult_from_gjf",
    "extract_irc_trajectory",
    "extract_irc_ts_to_gjf",
    "extract_ts_energy",
    "find_g16",
    "find_title_line",
    "find_ts_output",
    "get_prefs_path",
    "list_output_folder",
    "load_prefs",
    "modify_gjf_batch",
    "modify_single_gjf",
    "move_output_files",
    "out_to_gjf",
    "parse_irc_summary",
    "parse_irc_table",
    "parse_molecule_xyz",
    "parse_orientation_block",
    "plot_irc_curve",
    "read_gjf_header",
    "resolve_formchk_path",
    "resolve_gaussian_path",
    "save_prefs",
    "submit_gaussian",
]
