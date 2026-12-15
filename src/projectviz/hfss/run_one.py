"""Solve ONE setup of the LHS CSV and write its results -> meant to be started once per job.

    python run_one.py setup7          (or just: python run_one.py 7)
    python run_one.py setup7 8        (second argument = number of cores, default CORES)

Per job:  copy the .aedt into its own folder -> set variables -> solve -> extract
          -> write <OUT_DIR>/<setup>.csv (one row) -> delete the copy.
Every job has its own project copy and its own result file, so jobs can run in parallel.
A setup whose result file already says "ok" is skipped (safe to resubmit everything).
Collect all rows afterwards with datasets.load.load_results().
"""
import csv
import shutil
import sys
import time
import traceback

from projectviz.config import ANSYS_DIR, DATA_DIR
from projectviz.datasets.sampling import read_setups
from projectviz.hfss.results import read_table
from projectviz.hfss.session import open_design

# ---------------------------------------------------------------- settings
SETUPS_CSV = DATA_DIR / "lhs_xyz.csv"
AEDT_PATH = ANSYS_DIR / "vhp_lhs_datacollection.aedt"
DESIGN = "lhs_base1"
SETUP_NAME = "Setup1"
OUT_DIR = SETUPS_CSV.with_name(SETUPS_CSV.stem + "_results")   # one CSV per setup in here
WORK_DIR = AEDT_PATH.parent / "jobs"                           # project copies (deleted after the job)
KEEP_PROJECT = False   # True: keep the solved copy (fields for plots later; needs lots of disk)
NON_GRAPHICAL = False   # cluster: no window
CORES = 4
# -------------------------------------------------------------------------


def write_result(path, row):
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)


def already_done(path):
    if not path.exists():
        return False
    with open(path, newline="") as f:
        return any(r.get("status") == "ok" for r in csv.DictReader(f))


def main(setup_id, cores):
    if setup_id.isdigit():
        setup_id = f"setup{setup_id}"
    _, setups = read_setups(SETUPS_CSV)
    s = next((s for s in setups if s["setup"] == setup_id), None)
    if s is None:
        raise SystemExit(f"{setup_id} not in {SETUPS_CSV}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = OUT_DIR / f"{setup_id}.csv"
    if already_done(out_csv):
        print(f"{setup_id}: already done -> {out_csv}")
        return 0

    # own project copy for this job (AEDT locks a project while it is open)
    job_dir = WORK_DIR / setup_id
    shutil.rmtree(job_dir, ignore_errors=True)        # leftovers from a crashed job
    job_dir.mkdir(parents=True)
    project = job_dir / AEDT_PATH.name
    shutil.copy2(AEDT_PATH, project)                  # only the .aedt, no old results

    row = {"setup": setup_id, "status": "failed", **s["raw"]}
    t0 = time.perf_counter()
    try:
        with open_design(project, DESIGN, NON_GRAPHICAL) as hfss:
            for name, val in s["values"].items():
                hfss[name] = val
            print(f"{setup_id}: {s['values']}, {cores} cores")

            if not hfss.validate_simple():
                row["status"] = "invalid"
                row["error"] = "design validation failed (overlapping objects?)"
            else:
                if not hfss.analyze_setup(SETUP_NAME, cores=cores):
                    raise RuntimeError("analyze_setup returned False")
                # all expressions (AEDT names, see datasets/quantities.py) for this one variation
                results = read_table(hfss, s["values"], setup=f"{SETUP_NAME} : LastAdaptive")
                row.update(results.iloc[0].drop(s["values"], errors="ignore").to_dict())   # inputs stay in mm
                row["status"] = "ok"
                if KEEP_PROJECT:
                    hfss.save_project()
    except Exception as err:
        traceback.print_exc()
        row["error"] = str(err).replace("\n", " ")
    finally:
        row["runtime_s"] = round(time.perf_counter() - t0, 1)
        write_result(out_csv, row)
        if not KEEP_PROJECT:
            shutil.rmtree(job_dir, ignore_errors=True)

    print(f"{setup_id}: {row['status']} in {row['runtime_s']:.0f} s -> {out_csv}")
    return 0 if row["status"] in ("ok", "invalid") else 1   # exit code 1 = failed


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python run_one.py <setup id or number> [cores]")
    sys.exit(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else CORES))
