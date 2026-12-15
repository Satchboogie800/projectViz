"""Solve ONE setup of the LHS CSV and write its results -> meant to be started once per job.

    python run_one.py setup7          (or just: python run_one.py 7)
    python run_one.py setup7 8        (second argument = number of cores, default CORES)

Per job:  copy the .aedt into its own folder -> set variables -> solve -> extract
          -> write <OUT_DIR>/<setup>.csv (one row) -> delete the copy.
Every job has its own project copy and its own result file, so jobs can run in parallel.
A setup whose result file already says "ok" is skipped (safe to resubmit everything).
Collect all rows afterwards with merge_results.py.
"""
import csv
import shutil
import sys
import time
import traceback
from pathlib import Path

from ansys.aedt.core import Desktop, Hfss  # older PyAEDT: from pyaedt import Desktop, Hfss

from lhc_parametric_simulations import read_setups, read_current_variation

# ---------------------------------------------------------------- settings
SETUPS_CSV = Path(r"C:\Users\teds\Documents\ProjectData\LocalGit\projectViz\data\lhs_xyz.csv")
AEDT_PATH = Path(r"C:\Users\teds\Documents\ProjectData\AnsysFiles\AnsysSource\vhp_lhs_datacollection.aedt")
DESIGN = "lhs_base1"
SETUP_NAME = "Setup1"
OUT_DIR = SETUPS_CSV.with_name(SETUPS_CSV.stem + "_results")   # one CSV per setup in here
WORK_DIR = AEDT_PATH.parent / "jobs"                           # project copies (deleted after the job)
KEEP_PROJECT = False   # True: keep the solved copy (fields for plots later; needs lots of disk)
VERSION = "2023.2"
NON_GRAPHICAL = True   # cluster: no window
CORES = 4
NETWORK_CATEGORY = "Modal Solution Data"

TISSUES = ["headList", "Trachea_Sinus", "bloodList", "Average_Body_Shell_Small", "boneCorticalList",
           "Brain_Grey_Matter", "Brain_White_Matter", "cartilageList", "Cerebellum", "csfList", "eyeList",
           "Fat_Shell", "Lungs", "Spinal_Cord_Cauda_Equina", "Skin_Shell", "Tongue", "toothList"]
EXPRESSIONS = (["b1p_center", "b1m_center", "b1p_avg_WM"]
               + [f"{p}_{t}" for t in TISSUES for p in ("psSAR", "avgSAR")])
NETWORK_EXPRESSIONS = ["re(S(1,1))", "im(S(1,1))", "re(S(2,1))", "im(S(2,1))", "re(S(1,2))",
                       "im(S(1,2))", "re(S(2,2))", "im(S(2,2))", "re(Z(1,1))", "im(Z(1,1))",
                       "re(Z(2,2))", "im(Z(2,2))"]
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
    desktop = Desktop(version=VERSION, non_graphical=NON_GRAPHICAL, new_desktop=True)
    try:
        desktop.odesktop.OpenProject(str(project.resolve()))
        hfss = Hfss(project=project.stem, design=DESIGN, version=VERSION, new_desktop=False)
        for name, val in s["values"].items():
            hfss[name] = val
        print(f"{setup_id}: {s['values']}, {cores} cores")

        if not hfss.validate_simple():
            row["status"] = "invalid"
            row["error"] = "design validation failed (overlapping objects?)"
        else:
            if not hfss.analyze_setup(SETUP_NAME, cores=cores):
                raise RuntimeError("analyze_setup returned False")
            solution = f"{SETUP_NAME} : LastAdaptive"
            row.update(read_current_variation(hfss, solution, s["values"], EXPRESSIONS,
                                              "Fields", with_phase=True))
            row.update(read_current_variation(hfss, solution, s["values"], NETWORK_EXPRESSIONS,
                                              NETWORK_CATEGORY, with_phase=False))
            row["status"] = "ok"
            if KEEP_PROJECT:
                hfss.save_project()
    except Exception as err:
        traceback.print_exc()
        row["error"] = str(err).replace("\n", " ")
    finally:
        row["runtime_s"] = round(time.perf_counter() - t0, 1)
        write_result(out_csv, row)
        desktop.release_desktop(close_projects=True, close_on_exit=True)
        if not KEEP_PROJECT:
            shutil.rmtree(job_dir, ignore_errors=True)

    print(f"{setup_id}: {row['status']} in {row['runtime_s']:.0f} s -> {out_csv}")
    return 0 if row["status"] in ("ok", "invalid") else 1   # exit code 1 = failed


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python run_one.py <setup id or number> [cores]")
    sys.exit(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else CORES))
