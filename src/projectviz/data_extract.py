import csv
import traceback
from pathlib import Path

from ansys.aedt.core import Desktop, Hfss  # older PyAEDT: from pyaedt import Desktop, Hfss

# ---------------------------------------------------------------- settings
PROJECTS = {                             # full path to the .aedt file -> {design: swept variable}
    r"C:\Users\teds\Documents\ProjectData\AnsysFiles\AnsysSource\29x29_vhp_dielectricVar.aedt": {
        "vhp_dielectricVar": "$a",
    },
}
EXPRESSIONS = ["b1p_center", "b1m_center", "b1p_avg_WM",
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
DEBUG_CONSOLE = True  # on failure: open a Python console with the loaded data (exit: Ctrl+Z, Enter)
# -------------------------------------------------------------------------


def real_values(data, expr):
    """Real part of an expression over the primary sweep (old and new PyAEDT API)."""
    if hasattr(data, "data_real"):                       # pyaedt / older ansys-aedt-core
        return list(data.data_real(expr))
    _, values = data.get_expression_data(expression=expr, formula="real")  # newer ansys-aedt-core
    if values is None:
        raise RuntimeError(f"no data for expression {expr!r}")
    return list(values)


def variation_key(variation, var):
    """Value of the swept variable in one variation dict ({'$a': 0.1} or {'a': 0.1})."""
    for key in (var, var.lstrip("$")):
        if key in variation:
            return round(float(variation[key]), 9)
    raise RuntimeError(f"sweep variable {var!r} not in variation {variation}")


def extract(data, var, exprs):
    """Return (sweep_values, {expr: [values]}) for any kind of swept variable.

    Design variables (head_x, cs_zOff) become an intrinsic axis -> read the whole axis at once.
    Project variables ($a) only appear as separate variations -> read one value per variation.
    """
    if var in data.intrinsics:
        data.primary_sweep = var
        sweep = [round(float(v), 9) for v in data.primary_sweep_values]
        return sweep, {e: real_values(data, e) for e in exprs}

    data.primary_sweep = "Freq"
    sweep, cols = [], {e: [] for e in exprs}
    for variation in data.variations:
        data.active_variation = variation
        sweep.append(variation_key(variation, var))
        for e in exprs:
            cols[e].append(real_values(data, e)[0])   # one frequency -> one value
    return sweep, cols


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
                print(f"      {project_name} / {design}: setups={hfss.setup_names}, using '{setup}'")

                # field quantities: swept variable over all solved values, everything else nominal
                data = hfss.post.get_solution_data(
                    expressions=EXPRESSIONS,
                    setup_sweep_name=setup,
                    variations={sweep_var: ["All"], "Freq": [FREQ], "Phase": ["0deg"]},
                    primary_sweep_variable=sweep_var,
                    report_category="Fields",
                )
                if not data:
                    raise RuntimeError("get_solution_data returned no data "
                                       "(fields saved per variation? sweep variable name correct?)")
                sweep_values, columns = extract(data, sweep_var, EXPRESSIONS)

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
                    net_sweep, net_cols = extract(net, sweep_var, NETWORK_EXPRESSIONS)
                    for expr in NETWORK_EXPRESSIONS:
                        lookup = dict(zip(net_sweep, net_cols[expr]))
                        columns[expr] = [lookup.get(v, "") for v in sweep_values]  # align by sweep value

                # write, sorted by the swept variable
                order = sorted(range(len(sweep_values)), key=lambda i: sweep_values[i])
                header = list(columns)
                csv_path = out_dir / f"{design}.csv"
                with open(csv_path, "w", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow([sweep_var, *header])
                    for i in order:
                        writer.writerow([sweep_values[i], *(columns[e][i] for e in header)])
                print(f"OK    {project_name} / {design}: {len(sweep_values)} variations -> {csv_path}")

            except Exception as err:  # keep going if one design fails
                traceback.print_exc()
                print(f"FAIL  {project_name} / {design} ({err})")
                if DEBUG_CONSOLE:
                    import code
                    code.interact(local=locals())

        desktop.odesktop.CloseProject(project_name)  # closes without saving
finally:
    desktop.release_desktop(close_projects=True, close_on_exit=True)
