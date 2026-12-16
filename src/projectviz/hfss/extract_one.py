"""Read the results of ONE solved setup and write its result row -> one job per setup, 1 core.

    python extract_one.py 7
    python extract_one.py 7 --work /scratch/me/lhs --results /fileserver/lhs/results --cleanup

Opens <work>/setup7/setup7.aedt (solved by solve_one.py) and writes <results>/setup7.csv.
--cleanup: delete <work>/setup7/ afterwards, but only if the extraction worked and solve_one.py
           copied the project to the archive. Without an archive nothing is deleted.
A setup whose result file already says "ok" is skipped.
"""
import shutil
import sys
import time
import traceback
from pathlib import Path

from projectviz.hfss.lhs_job import (DESIGN, NON_GRAPHICAL, SETUP_NAME, already_done, find_setup,
                                     parse_args, read_status, write_row)
from projectviz.hfss.results import read_table
from projectviz.hfss.session import open_design


def extract(project, values):
    """All expressions (AEDT names, see datasets/quantities.py) of the solved variation."""
    with open_design(project, DESIGN, NON_GRAPHICAL) as hfss:
        results = read_table(hfss, values, setup=f"{SETUP_NAME} : LastAdaptive")
    return results.iloc[0].drop(values, errors="ignore").to_dict()   # inputs stay in mm


def cleanup(job_dir, solve):
    archived = solve.get("archived", "")
    if archived and (Path(archived) / f"{job_dir.name}.aedt").exists():
        shutil.rmtree(job_dir, ignore_errors=True)
        print(f"{job_dir.name}: deleted {job_dir} (copy in {archived})")
    else:
        print(f"{job_dir.name}: kept {job_dir} (no archived copy)")


def main():
    args = parse_args("Extract the results of one solved LHS setup")
    s = find_setup(args.setups, args.setup)
    job_dir = args.work / args.setup
    args.results.mkdir(parents=True, exist_ok=True)
    out_csv = args.results / f"{args.setup}.csv"

    solve = read_status(job_dir) if job_dir.exists() else None
    if already_done(out_csv):
        print(f"{args.setup}: already extracted -> {out_csv}")
        status = "ok"
    else:
        row = {"setup": args.setup, "status": "failed", **s["raw"]}
        if solve is None:
            row["error"] = f"not solved (no solve.json in {job_dir})"
        elif solve["status"] != "ok":
            row.update(status=solve["status"], error=solve.get("error", ""))
        else:
            t0 = time.perf_counter()
            try:
                row.update(extract(job_dir / f"{args.setup}.aedt", s["values"]))
                row["status"] = "ok"
            except Exception as err:
                traceback.print_exc()
                row["error"] = str(err).replace("\n", " ")
            row["extract_s"] = round(time.perf_counter() - t0, 1)
        if solve:
            row["solve_s"] = solve.get("solve_s")
            row["cores"] = solve.get("cores")
        write_row(out_csv, row)
        status = row["status"]
        print(f"{args.setup}: {status} -> {out_csv}")

    if args.cleanup and status == "ok" and solve:
        cleanup(job_dir, solve)
    return 0 if status in ("ok", "invalid") else 1


if __name__ == "__main__":
    sys.exit(main())
