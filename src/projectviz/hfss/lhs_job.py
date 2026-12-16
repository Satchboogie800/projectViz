"""Shared settings and helpers for solve_one.py and extract_one.py (one LHS setup per job).

Folders (defaults below, every one can be changed per call, e.g. --work /scratch/me/lhs):
    --work     <work>/setup7/setup7.aedt (+ .aedtresults) + solve.json   solved project
    --archive  <archive>/setup7/   copy of the solved project (file server); not set = no copy
    --results  <results>/setup7.csv   one result row per setup (collect with load_results)
"""
import argparse
import csv
import json
from pathlib import Path

from projectviz.config import ANSYS_DIR, DATA_DIR
from projectviz.datasets.sampling import read_setups

# ---------------------------------------------------------------- defaults
SETUPS_CSV = DATA_DIR / "lhs_xyz.csv"
AEDT_PATH = ANSYS_DIR / "vhp_lhs_datacollection.aedt"   # base project, only the .aedt is copied
DESIGN = "lhs_base1"
SETUP_NAME = "Setup1"
WORK_DIR = ANSYS_DIR / "jobs"
ARCHIVE_DIR = None                                       # None = no copy, nothing gets deleted
NON_GRAPHICAL = True
CORES = 4
# -------------------------------------------------------------------------


def parse_args(description, solve=False):
    """Command line: setup id (7 or setup7), for solve also cores, and the folder options."""
    p = argparse.ArgumentParser(description=description)
    p.add_argument("setup", help="setup id or number, e.g. setup7 or 7")
    if solve:
        p.add_argument("cores", nargs="?", type=int, default=CORES)
        p.add_argument("--aedt", type=Path, default=AEDT_PATH, help="base project")
    else:
        p.add_argument("--cleanup", action="store_true",
                       help="delete <work>/setupN afterwards (only if ok and archived)")
    p.add_argument("--setups", type=Path, default=SETUPS_CSV, help="LHS setups CSV")
    p.add_argument("--work", type=Path, default=WORK_DIR)
    p.add_argument("--archive", type=Path, default=ARCHIVE_DIR)
    p.add_argument("--results", type=Path, default=None,
                   help="default: <setups>_results next to the setups CSV")
    args = p.parse_args()
    if args.setup.isdigit():
        args.setup = f"setup{args.setup}"
    if args.results is None:
        args.results = args.setups.with_name(args.setups.stem + "_results")
    return args


def find_setup(setups_csv, setup_id):
    _, setups = read_setups(setups_csv)
    s = next((s for s in setups if s["setup"] == setup_id), None)
    if s is None:
        raise SystemExit(f"{setup_id} not in {setups_csv}")
    return s


def read_status(job_dir):
    """Content of <job_dir>/solve.json, None if the setup was never solved."""
    path = Path(job_dir) / "solve.json"
    return json.loads(path.read_text()) if path.exists() else None


def write_status(job_dir, status):
    (Path(job_dir) / "solve.json").write_text(json.dumps(status, indent=2))


def write_row(path, row):
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)


def already_done(path):
    if not path.exists():
        return False
    with open(path, newline="") as f:
        return any(r.get("status") == "ok" for r in csv.DictReader(f))
