"""Export named Fields Calculator expressions for all Optimetrics variations to CSV.

For several projects and designs: one CSV per (project, design) with one column
per expression, rows = variations of the swept variable. Output: OUT/<project>/<design>.csv

Starts its own AEDT instance, opens the given .aedt files, reads the values via
get_solution_data, writes the CSV itself, and closes everything WITHOUT saving.
Projects/designs that don't exist are skipped, nothing new is created.
Close the projects in your AEDT GUI first (otherwise they are locked).
"""
import csv
from pathlib import Path

from ansys.aedt.core import Desktop, Hfss  # older PyAEDT: from pyaedt import Desktop, Hfss

# ---------------------------------------------------------------- settings
PROJECTS = {                             # full path to the .aedt file -> {design: swept variable}
    r"C:\Users\teds\Documents\ProjectData\AnsysFiles\AnsysSource\Birdcage_29x29_vhp_parametric.aedt": {
        "vhp_zOffset": "cs_zOff",
        "vhp_yOffset": "cs_yOff",
        "vhp_xOffset": "cs_xOff"
    },
}
EXPRESSIONS = ["b1p_center", "b1m_center",
               "avgSAR_GM", "avgSAR_WM", "avgSAR_Eye", "avgSAR_CSF", "avgSAR_Skin", "avgSAR_All",
               "maxSAR_All", "maxSAR_GM", "maxSAR_WM", "maxSAR_Eye", "maxSAR_CSF", "maxSAR_Skin"]  # named (scalar) expressions in the calculator library
# network quantities (written exactly as in an HFSS report); empty list = skip
NETWORK_EXPRESSIONS = ["re(S(1,1))", "im(S(1,1))", "re(S(2,1))", "im(S(2,1))", "re(S(1,2))",
                       "im(S(1,2))", "re(S(2,2))", "im(S(2,2))", "re(Z(1,1))", "im(Z(1,1))",
                       "re(Z(2,2))", "im(Z(2,2))", "dB(S(1,1))", "dB(S(2,1))"]
NETWORK_CATEGORY = "Modal Solution Data"   # "Terminal Solution Data" for terminal designs
NETWORK_SETUP = ""   # e.g. "Setup1 : Sweep1" to use the frequency sweep; empty = same as fields
FREQ = "64MHz"
SETUP = ""            # e.g. "Setup1 : LastAdaptive"; empty = detect automatically
OUT = Path(__file__).resolve().parents[2] / "data"   # <repo>/src/<pkg>/script.py -> <repo>/data
VERSION = "2023.2"    # e.g. "2025.2" if several AEDT versions are installed
NON_GRAPHICAL = False # False = watch it work in a visible AEDT window
# -------------------------------------------------------------------------

def real_values(data, expr):
    """Real part of an expression over the primary sweep (old and new PyAEDT API)."""
    if hasattr(data, "data_real"):                       # pyaedt / older ansys-aedt-core
        return list(data.data_real(expr))
    _, values = data.get_expression_data(expression=expr, formula="real")  # newer ansys-aedt-core
    return list(values)


desktop = Desktop(version=VERSION, non_graphical=NON_GRAPHICAL, new_desktop=True)

try:
    for project_path, designs in PROJECTS.items():
        path = Path(project_path)
        if not path.is_file():
            print(f"SKIP  {path}: file not found")
            continue
        if path.with_name(path.name + ".lock").exists():
            print(f"SKIP  {path}: project is locked (still open in another AEDT window?)")
            continue

        desktop.odesktop.OpenProject(str(path.resolve()))
        project_name = path.stem
        out_dir = OUT / project_name
        out_dir.mkdir(parents=True, exist_ok=True)
        existing_designs = desktop.design_list(project_name)

        for design, sweep_var in designs.items():
            if design not in existing_designs:
                print(f"SKIP  {project_name} / {design}: design not found (designs: {existing_designs})")
                continue
            try:
                hfss = Hfss(project=project_name, design=design, version=VERSION, new_desktop=False)

                # setup + solution, e.g. "Setup1 : LastAdaptive"
                if SETUP:
                    setup = SETUP
                elif hfss.nominal_adaptive:
                    setup = hfss.nominal_adaptive
                elif hfss.setup_names:
                    setup = f"{hfss.setup_names[0]} : LastAdaptive"
                else:
                    raise RuntimeError("no setup found in design")
                print(f"      {project_name} / {design}: setups={hfss.setup_names}, "
                      f"sweeps={hfss.existing_analysis_sweeps}, using '{setup}'")

                # swept variable over all solved values, everything else nominal
                variations = {sweep_var: ["All"], "Freq": [FREQ], "Phase": ["0deg"]}

                data = hfss.post.get_solution_data(
                    expressions=EXPRESSIONS,
                    setup_sweep_name=setup,
                    variations=variations,
                    primary_sweep_variable=sweep_var,
                    report_category="Fields",
                )
                if not data:
                    raise RuntimeError("get_solution_data returned no data "
                                       "(fields saved per variation? sweep variable name correct?)")

                sweep_values = list(data.primary_sweep_values)
                columns = {expr: real_values(data, expr) for expr in EXPRESSIONS}

                # network data (S/Z/Y parameters): fast, no field loading, no "Phase"
                if NETWORK_EXPRESSIONS:
                    net = hfss.post.get_solution_data(
                        expressions=NETWORK_EXPRESSIONS,
                        setup_sweep_name=NETWORK_SETUP or setup,
                        variations={sweep_var: ["All"], "Freq": [FREQ]},
                        primary_sweep_variable=sweep_var,
                        report_category=NETWORK_CATEGORY,
                    )
                    if not net:
                        raise RuntimeError("no network data (expression names / category / setup correct?)")
                    net_sweep = list(net.primary_sweep_values)
                    for expr in NETWORK_EXPRESSIONS:
                        lookup = dict(zip(net_sweep, real_values(net, expr)))
                        columns[expr] = [lookup.get(v, "") for v in sweep_values]  # align by sweep value

                header = list(columns)
                csv_path = out_dir / f"{design}.csv"
                with open(csv_path, "w", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow([sweep_var, *header])
                    for i, value in enumerate(sweep_values):
                        writer.writerow([value, *(columns[e][i] for e in header)])
                print(f"OK    {project_name} / {design}: {len(sweep_values)} variations -> {csv_path}")
            except Exception as err:  # keep going if one design fails
                print(f"FAIL  {project_name} / {design} ({err})")

        desktop.odesktop.CloseProject(project_name)  # closes without saving
finally:
    desktop.release_desktop(close_projects=False, close_on_exit=False)