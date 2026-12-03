"""Export named Fields Calculator expressions for all Optimetrics variations to CSV.

For several projects and designs: one CSV per (project, design) with one column
per expression, rows = variations of the swept variable. Output: OUT/<project>/<design>.csv
Connects to an already running AEDT session; projects are opened if needed.
"""
from pathlib import Path

from ansys.aedt.core import Hfss  # older PyAEDT: from pyaedt import Hfss

# ---------------------------------------------------------------- settings
PROJECTS = {                             # project (name if open, else full .aedt path)
    "Birdcage_29x29_sph": {                    #   -> {design name: swept variable}
        "ltm_zoffset": "cs_zOff",
    },
}
EXPRESSIONS = ["b1p_center", "com_e_center"]  # named expressions in the calculator library
FREQ = "64MHz"
OUT = Path(__file__).resolve().parents[2] / "data" / "parametric_csv_ba"   # <repo>/src/<pkg>/script.py -> <repo>/data
# -------------------------------------------------------------------------

hfss = None
for project, designs in PROJECTS.items():
    out_dir = OUT / Path(project).stem
    out_dir.mkdir(parents=True, exist_ok=True)

    for design, sweep_var in designs.items():
        try:
            hfss = Hfss(project=project, design=design, new_desktop=False)
            setup = hfss.nominal_adaptive  # e.g. "Setup1 : LastAdaptive"

            # all variables (design + project) at "All" -> every solved variation is included
            variations = {v: ["All"] for v in hfss.variable_manager.variable_names}
            variations.update({"Freq": [FREQ], "Phase": ["0deg"]})

            hfss.post.create_report(
                expressions=EXPRESSIONS,      # all expressions in one report -> one CSV
                setup_sweep_name=setup,
                variations=variations,
                primary_sweep_variable=sweep_var,
                report_category="Fields",
                plot_name=design,
            )
            csv = hfss.post.export_report_to_csv(str(out_dir), design)
            hfss.post.delete_report(design)
            print(f"OK    {project} / {design} -> {csv}")
        except Exception as err:  # keep going if one design fails
            print(f"FAIL  {project} / {design} ({err})")

if hfss:
    hfss.release_desktop(close_projects=False, close_desktop=False)