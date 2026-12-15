"""Run an LHS setup list (CSV) in HFSS: one setup after the other in ONE design.

For every row: set the variables -> (validate) -> solve -> extract field + network
expressions for exactly this variation -> append one CSV row -> optionally delete the solution.

Input CSV (from make_lhs_setups):     setup,cs_zOff [mm],head_x [mm],$a
                                       setup1,-28.3,-22.5,0.4
Output CSV (one row per setup):       setup,status,<inputs>,<expressions>,<network>,runtime_s,variation,error

Output file:
  overwrite=False -> resume: rows with status "ok"/"invalid" are skipped, "failed" rows are retried.
                     If you changed EXPRESSIONS since the last run, the CSV header is updated:
                     old columns stay, new ones are added (empty for setups solved earlier).
  overwrite=True  -> start from scratch: old results CSV and the old working copy are deleted,
                     every setup is solved again and the CSV contains only the current columns.
"""
import csv
import re
import shutil
import time
import traceback
from pathlib import Path
import datetime

from ansys.aedt.core import Desktop, Hfss  # older PyAEDT: from pyaedt import Desktop, Hfss

# ---------------------------------------------------------------- default settings
"""
EXPRESSIONS = ["b1p_center", "b1m_center", "b1p_avg_WM",
               "avgSAR_GM", "avgSAR_WM", "avgSAR_Eye", "avgSAR_CSF", "avgSAR_Skin", "avgSAR_All",
               "maxSAR_All", "maxSAR_GM", "maxSAR_WM", "maxSAR_Eye", "maxSAR_CSF", "maxSAR_Skin"]
NETWORK_EXPRESSIONS = ["re(S(1,1))", "im(S(1,1))", "re(S(2,1))", "im(S(2,1))", "re(S(1,2))",
                       "im(S(1,2))", "re(S(2,2))", "im(S(2,2))", "re(Z(1,1))", "im(Z(1,1))",
                       "re(Z(2,2))", "im(Z(2,2))", "dB(S(1,1))", "dB(S(2,1))"]
                       
"""

NETWORK_CATEGORY = "Modal Solution Data"   # "Terminal Solution Data" for terminal designs
FREQ = "64MHz"
VERSION = "2023.2"
NON_GRAPHICAL = False
CORES = 4
# ----------------------------------------------------------------------------------
# Test Case
EXPRESSIONS = []
NETWORK_EXPRESSIONS = []
FREQ = "64MHz"   # = solution frequency of your setup

# ---------------------------------------------------------------- helpers: input / output
def read_setups(csv_path):
    """Read the LHS CSV. Returns (variables, setups).

    variables: [(name, unit), ...] from headers like "cs_zOff [mm]" -> ("cs_zOff", "mm")
    setups:    [{"setup": "setup1", "values": {"cs_zOff": "-28.3mm", "$a": "0.4"}, "raw": {...}}, ...]
    """
    with open(csv_path, newline="") as f:
        rows = list(csv.reader(f))
    header, body = rows[0], [r for r in rows[1:] if r]
    if header[0].strip().lower() != "setup":
        raise ValueError("first column of the setup CSV must be 'setup'")

    variables = []
    for col in header[1:]:
        m = re.fullmatch(r"\s*(.+?)\s*(?:\[(.*)\])?\s*", col)
        variables.append((m.group(1), (m.group(2) or "").strip()))

    setups = []
    for row in body:
        raw = {name: float(v) for (name, _), v in zip(variables, row[1:])}
        values = {name: f"{raw[name]:.10g}{unit}" for name, unit in variables}
        setups.append({"setup": row[0].strip(), "values": values, "raw": raw})
    return variables, setups


def done_setups(out_csv):
    """Setups already finished in an earlier run (status ok / invalid) -> skipped on resume."""
    if not out_csv.exists():
        return set()
    with open(out_csv, newline="") as f:
        return {r["setup"] for r in csv.DictReader(f) if r.get("status") in ("ok", "invalid")}


def prepare_output(out_csv, header):
    """Make sure the results CSV has (at least) the current columns. Returns the header to write with.

    New file -> current header. Existing file with other columns -> union of both
    (existing order first, new columns appended); existing rows are kept, new cells stay empty.
    """
    if not out_csv.exists():
        with open(out_csv, "w", newline="") as f:
            csv.writer(f).writerow(header)
        return header
    with open(out_csv, newline="") as f:
        reader = csv.DictReader(f)
        old_header = reader.fieldnames or []
        old_rows = list(reader)
    merged = old_header + [h for h in header if h not in old_header]
    if merged != old_header:
        print(f"      results CSV gets new columns: {[h for h in merged if h not in old_header]}")
        with open(out_csv, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=merged)
            writer.writeheader()
            writer.writerows(old_rows)
    return merged


def append_row(out_csv, header, row):
    """Append one row and flush immediately, so nothing is lost if AEDT crashes."""
    with open(out_csv, "a", newline="") as f:
        csv.writer(f).writerow([row.get(h, "") for h in header])
        f.flush()


# ---------------------------------------------------------------- helpers: AEDT
def real_values(data, expr):
    """Real part of an expression over the primary sweep (old and new PyAEDT API)."""
    if hasattr(data, "data_real"):
        return list(data.data_real(expr))
    _, values = data.get_expression_data(expression=expr, formula="real")
    if values is None:
        raise RuntimeError(f"no data for expression {expr!r}")
    return list(values)


def read_current_variation(hfss, setup_solution, values, expressions, category, with_phase):
    """Read scalar expressions for exactly the current variation (one value each)."""
    variations = {name: [val] for name, val in values.items()}
    variations["Freq"] = [FREQ]
    if with_phase:
        variations["Phase"] = ["0deg"]
    data = hfss.post.get_solution_data(
        expressions=expressions,
        setup_sweep_name=setup_solution,
        variations=variations,
        report_category=category,
    )
    if not data:
        raise RuntimeError(f"no {category} data returned")
    data.primary_sweep = "Freq"
    return {e: real_values(data, e)[0] for e in expressions}


def current_variation_string(hfss):
    """AEDT's own variation string, e.g. "cs_zOff='-28.3mm' head_x='-22.5mm' ..." (for cleanup/log)."""
    try:
        return hfss.odesign.GetNominalVariation()
    except Exception:
        return ""


def delete_solution(hfss, variation, mode):
    """mode "none": keep everything. "fields": delete only field data (S-parameters + mesh stay).
    "all": delete the whole variation."""
    if mode == "none":
        return
    if not variation:
        print("      WARN could not determine variation string -> nothing deleted")
        return
    if mode == "all":
        hfss.cleanup_solution(variations=[variation], entire_solution=True)
    else:
        hfss.cleanup_solution(variations=[variation], entire_solution=False,
                              field=True, mesh=False, linked_data=False)


# ---------------------------------------------------------------- main function
def run_lhs(setups_csv, aedt_path, design, out_dir=None,
            setup_name="Setup1",
            delete_mode="none",
            validate=True,
            expressions=EXPRESSIONS, network_expressions=NETWORK_EXPRESSIONS,
            work_copy=True, work_dir=None,
            overwrite=False):
    """Solve every setup of an LHS CSV one after the other and export the results.

    setups_csv      : CSV from make_lhs_setups (first column "setup", then one column per variable)
    aedt_path       : .aedt project containing `design` with ALL variables of the CSV
                      (design variables like cs_zOff, project variables like $a)
    design          : design name inside the project
    out_dir         : output folder for the results CSV (default: <setups_csv folder>/<csv name>_results)
    setup_name      : HFSS analysis setup to solve ("Setup1")
    delete_mode     : what to delete after each setup has been extracted
                      "none"   -> keep everything (fields can be plotted later in AEDT)
                      "fields" -> delete only the field data (S-params + mesh stay, saves most space)
                      "all"    -> delete the whole solved variation
    validate        : run AEDT's design validation before each solve; failing setups -> "invalid"
    work_copy       : True -> work on a copy of the .aedt, the original stays untouched
    work_dir        : where the working copy (+ its .aedtresults) is stored
                      default: <folder of the .aedt>/lhs_work, i.e. next to your AEDT projects
    overwrite       : False -> resume / add columns to the existing results CSV
                      True  -> delete the old results CSV and working copy, solve everything again
    """
    setups_csv, aedt_path = Path(setups_csv), Path(aedt_path)
    out_dir = Path(out_dir) if out_dir else setups_csv.with_name(setups_csv.stem + "_results")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_csv = out_dir / f"{design}_results.csv"

    if delete_mode not in ("none", "fields", "all"):
        raise ValueError('delete_mode must be "none", "fields" or "all"')
    work_dir = Path(work_dir) if work_dir else aedt_path.parent / "lhs_work"
    copy_path = work_dir / f"{aedt_path.stem}_{design}_lhs.aedt"
    if overwrite:   # only files this script created itself
        out_csv.unlink(missing_ok=True)
        if work_copy:
            copy_path.unlink(missing_ok=True)
            shutil.rmtree(copy_path.with_suffix(".aedtresults"), ignore_errors=True)
    variables, setups = read_setups(setups_csv)
    var_names = [n for n, _ in variables]
    skip = done_setups(out_csv)
    todo = [s for s in setups if s["setup"] not in skip]
    print(f"{len(setups)} setups in CSV, {len(skip)} already done, {len(todo)} to run")
    if not todo:
        return out_csv

    # project: work on a copy so the source project stays clean
    project_path = aedt_path
    if work_copy:
        project_path = copy_path
        work_dir.mkdir(parents=True, exist_ok=True)
        if not project_path.exists():          # on resume: keep using the existing copy
            shutil.copy2(aedt_path, project_path)
    if project_path.with_name(project_path.name + ".lock").exists():
        raise RuntimeError(f"{project_path} is locked: close AEDT, or delete the stale .lock file")

    header = (["setup", "status"] + var_names + list(expressions) + list(network_expressions)
              + ["runtime_s", "variation", "error"])
    header = prepare_output(out_csv, header)
    setup_solution = f"{setup_name} : LastAdaptive"

    desktop = Desktop(version=VERSION, non_graphical=NON_GRAPHICAL, new_desktop=True)
    try:
        desktop.odesktop.OpenProject(str(project_path.resolve()))
        hfss = Hfss(project=project_path.stem, design=design, version=VERSION, new_desktop=False)

        # all CSV variables must exist (design or project variables); remember originals
        original = {}
        for name in var_names:
            try:
                original[name] = hfss[name]
            except Exception:
                original[name] = None
            if original[name] is None:
                raise RuntimeError(f"variable {name!r} not found in design {design!r} / project")

        try:
            for i, s in enumerate(todo, 1):
                row = {"setup": s["setup"], **s["raw"]}
                print(f"[{i}/{len(todo)}] {s['setup']}: {s['values']} : {datetime.datetime.now().strftime("%H:%M:%S")}")
                t0 = time.perf_counter()
                try:
                    for name, val in s["values"].items():
                        hfss[name] = val
                    row["variation"] = current_variation_string(hfss)

                    if validate and not hfss.validate_simple():
                        row["status"] = "invalid"
                        row["error"] = "design validation failed (overlapping objects?)"
                        print("      INVALID, skipped")
                        continue

                    if not hfss.analyze_setup(setup_name, cores=CORES):
                        raise RuntimeError("analyze_setup returned False")
                    if expressions:
                        row.update(read_current_variation(hfss, setup_solution, s["values"],
                                                          expressions, "Fields", with_phase=True))
                    if network_expressions:
                        row.update(read_current_variation(hfss, setup_solution, s["values"],
                                                          network_expressions, NETWORK_CATEGORY,
                                                          with_phase=False))
                    row["status"] = "ok"

                    delete_solution(hfss, row["variation"], delete_mode)
                    hfss.save_project()
                    print(f"      OK in {time.perf_counter() - t0:.0f} s")

                except Exception as err:
                    traceback.print_exc()
                    row["status"] = "failed"
                    row["error"] = str(err).replace("\n", " ")
                    print(f"      FAILED: {err}")
                finally:
                    row["runtime_s"] = round(time.perf_counter() - t0, 1)
                    append_row(out_csv, header, row)
        finally:
            for name, val in original.items():  # restore the nominal values
                hfss[name] = val
            hfss.save_project()
    finally:
        desktop.release_desktop(close_projects=True, close_on_exit=True)

    print(f"done -> {out_csv}")
    return out_csv


if __name__ == "__main__":
    run_lhs(
        setups_csv=r"C:\Users\teds\Documents\ProjectData\LocalGit\projectViz\data\lhs_xyz.csv",
        aedt_path=r"C:\Users\teds\Documents\ProjectData\AnsysFiles\AnsysSource\vhp_lhs_datacollection.aedt",
        design="lhs_base1",
        delete_mode="none",   # "none" | "fields" | "all"
        overwrite=True,       # True: fresh results CSV with only the current columns
        work_copy=False
    )