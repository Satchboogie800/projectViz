"""Solve ONE setup of the LHS CSV and keep the solved project -> one job per setup, many cores.

    python solve_one.py 7                 (default cores, folders from lhs_job.py)
    python solve_one.py 7 16 --work /scratch/me/lhs --archive /fileserver/lhs

Per job: copy the base .aedt to <work>/setup7/setup7.aedt -> set variables -> solve -> save
         -> write <work>/setup7/solve.json -> with --archive: copy the folder to <archive>/setup7/.
The results are read afterwards by extract_one.py (separate job, 1 core).
A setup whose solve.json already says "ok" is skipped (safe to resubmit everything).
Exit code 1 = failed (Slurm: the extract task with aftercorr then does not start).
"""
import shutil
import sys
import time
import traceback

from projectviz.hfss.lhs_job import (DESIGN, NON_GRAPHICAL, SETUP_NAME, find_setup, parse_args,
                                     read_status, write_status)
from projectviz.hfss.session import open_design


def solve(project, values, cores):
    """Set the variables, solve and save. Returns the status dict for solve.json."""
    status = {"status": "failed", "cores": cores}
    try:
        with open_design(project, DESIGN, NON_GRAPHICAL) as hfss:
            vm = hfss.variable_manager
            missing = [n for n in values if n not in [*vm.project_variable_names, *vm.design_variable_names]]
            if missing:   # setting them would silently create new variables without any effect
                raise RuntimeError(f"variables from the setups CSV not in the project: {missing}")
            for name, val in values.items():
                hfss[name] = val
            print(f"{project.stem}: {values}, {cores} cores")
            if not hfss.validate_simple():
                status.update(status="invalid", error="design validation failed (overlapping objects?)")
            else:
                if not hfss.analyze_setup(SETUP_NAME, cores=cores):
                    raise RuntimeError("analyze_setup returned False")
                hfss.save_project()               # fields are kept in <setup>.aedtresults
                status["status"] = "ok"
    except Exception as err:
        traceback.print_exc()
        status["error"] = str(err).replace("\n", " ")
    return status


def archive(job_dir, dest):
    """Copy the solved setup folder to dest (replaces an old copy). Returns True if it worked."""
    try:
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(job_dir, dest, ignore=shutil.ignore_patterns("*.lock"))
        return True
    except Exception as err:
        print(f"copy to {dest} failed: {err}")
        return False


def main():
    args = parse_args("Solve one LHS setup", solve=True)
    s = find_setup(args.setups, args.setup)
    job_dir = args.work / args.setup
    project = job_dir / f"{args.setup}.aedt"

    old = read_status(job_dir) if job_dir.exists() else None
    if old and old["status"] == "ok" and project.exists():
        print(f"{args.setup}: already solved -> {job_dir}")
        return 0

    shutil.rmtree(job_dir, ignore_errors=True)    # leftovers of a crashed job
    job_dir.mkdir(parents=True)
    shutil.copy2(args.aedt, project)              # only the .aedt, no old results

    t0 = time.perf_counter()
    status = solve(project, s["values"], args.cores)
    status["solve_s"] = round(time.perf_counter() - t0, 1)
    status["archived"] = ""
    write_status(job_dir, status)
    print(f"{args.setup}: {status['status']} in {status['solve_s']:.0f} s -> {job_dir}")

    if status["status"] == "ok" and args.archive:
        dest = args.archive / args.setup
        if archive(job_dir, dest):
            status["archived"] = str(dest)        # extract_one.py --cleanup only deletes if this is set
            write_status(job_dir, status)
            write_status(dest, status)
            print(f"{args.setup}: copied -> {dest}")

    return 0 if status["status"] in ("ok", "invalid") else 1


if __name__ == "__main__":
    sys.exit(main())
