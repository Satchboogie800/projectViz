import csv
import fnmatch
import traceback
from collections import Counter
from pathlib import Path

from ansys.aedt.core import Desktop, Hfss  # older PyAEDT: from pyaedt import Desktop, Hfss

# ---------------------------------------------------------------- settings
# full path to the .aedt file -> {design: swept variable(s)}
#   "$a"                  one swept variable (as before; CSV layout unchanged)
#   ["$a_*", "$b_*"]      several variables swept together, e.g. a table sweep;
#                         glob patterns (* ? [..]) are expanded from the project/design variables
PROJECTS = {
    #r"C:\Users\teds\Documents\ProjectData\AnsysFiles\AnsysSource\29x29_vhp_dielectricVar.aedt": {
    #    "vhp_dielectricVar": "$a",
    #},
    r"C:\Users\teds\Documents\ProjectData\AnsysFiles\AnsysSource\vhp_lhs_datacollection.aedt": {
        "lhs_base": ["$a_*", "$b_*"],
    },
}
EXPRESSIONS = ["b1p_center", "b1m_center", "b1p_avg_WM",
               'psSAR_headList', 'avgSAR_headList', 'psSAR_Trachea_Sinus', 'avgSAR_Trachea_Sinus', 'psSAR_bloodList',
               'avgSAR_bloodList', 'psSAR_Average_Body_Shell_Small', 'avgSAR_Average_Body_Shell_Small',
               'psSAR_boneCorticalList', 'avgSAR_boneCorticalList', 'psSAR_Brain_Grey_Matter',
               'avgSAR_Brain_Grey_Matter', 'psSAR_Brain_White_Matter', 'avgSAR_Brain_White_Matter',
               'psSAR_cartilageList', 'avgSAR_cartilageList', 'psSAR_Cerebellum', 'avgSAR_Cerebellum',
               'psSAR_csfList', 'avgSAR_csfList', 'psSAR_eyeList', 'avgSAR_eyeList', 'psSAR_Fat_Shell',
               'avgSAR_Fat_Shell', 'psSAR_Lungs', 'avgSAR_Lungs', 'psSAR_Spinal_Cord_Cauda_Equina',
               'avgSAR_Spinal_Cord_Cauda_Equina', 'psSAR_Skin_Shell', 'avgSAR_Skin_Shell', 'psSAR_Tongue',
               'avgSAR_Tongue', 'psSAR_toothList', 'avgSAR_toothList']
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


def resolve_vars(hfss, spec):
    """'$a' -> ['$a'];  ['$a_*', '$b_*'] -> every matching variable, in definition order."""
    patterns = [spec] if isinstance(spec, str) else list(spec)
    vm = hfss.variable_manager
    known = list(vm.project_variable_names) + list(vm.design_variable_names)
    names = []
    for pattern in patterns:
        if any(c in pattern for c in "*?["):
            matches = [n for n in known if fnmatch.fnmatchcase(n, pattern)]
            if not matches:
                raise RuntimeError(f"no variable matches {pattern!r} (variables: {known})")
        else:
            matches = [pattern]
        names += [m for m in matches if m not in names]
    return names


def variation_key(variation, var):
    """Value of the swept variable in one variation dict ({'$a': 0.1} or {'a': 0.1})."""
    for key in (var, var.lstrip("$")):
        if key in variation:
            return round(float(variation[key]), 9)
    raise RuntimeError(f"sweep variable {var!r} not in variation {variation}")


def extract(data, sweep_vars, exprs):
    """Return (keys, {expr: [values]}); keys[i] = tuple with the value of each sweep variable.

    A single design variable (head_x, cs_zOff) is an intrinsic axis -> read the whole axis at once.
    Project variables ($a) and multi-variable sweeps appear as separate variations
    -> read one value per variation.
    """
    if len(sweep_vars) == 1 and sweep_vars[0] in data.intrinsics:
        data.primary_sweep = sweep_vars[0]
        keys = [(round(float(v), 9),) for v in data.primary_sweep_values]
        return keys, {e: real_values(data, e) for e in exprs}

    data.primary_sweep = "Freq"
    keys, cols = [], {e: [] for e in exprs}
    for variation in data.variations:
        data.active_variation = variation
        keys.append(tuple(variation_key(variation, v) for v in sweep_vars))
        for e in exprs:
            cols[e].append(real_values(data, e)[0])   # one frequency -> one value
    return keys, cols


def changed_vars(keys, sweep_vars):
    """Per row: indices of the variables that differ from their most common value.

    For a one-at-a-time table (all 1, one at 1.3) this is the variable that was changed;
    an empty list is the baseline row.
    """
    reference = [Counter(k[j] for k in keys).most_common(1)[0][0] for j in range(len(sweep_vars))]
    return [[j for j in range(len(sweep_vars)) if k[j] != reference[j]] for k in keys]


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

        for design, sweep_spec in designs.items():
            if design not in existing_designs:
                print(f"SKIP  {project_name} / {design}: design not found (designs: {existing_designs})")
                continue
            try:
                hfss = Hfss(project=project_name, design=design, version=VERSION, new_desktop=False)
                sweep_vars = resolve_vars(hfss, sweep_spec)
                multi = len(sweep_vars) > 1

                # setup + solution, e.g. "Setup1 : LastAdaptive"
                if SETUP:
                    setup = SETUP
                elif hfss.nominal_adaptive:
                    setup = hfss.nominal_adaptive
                elif hfss.setup_names:
                    setup = f"{hfss.setup_names[0]} : LastAdaptive"
                else:
                    raise RuntimeError("no setup found in design")
                print(f"      {project_name} / {design}: setups={hfss.setup_names}, using '{setup}', "
                      f"sweep variables={sweep_vars}")

                # every sweep variable over all solved values, everything else nominal
                sweep_variations = {v: ["All"] for v in sweep_vars}

                # field quantities
                data = hfss.post.get_solution_data(
                    expressions=EXPRESSIONS,
                    setup_sweep_name=setup,
                    variations={**sweep_variations, "Freq": [FREQ], "Phase": ["0deg"]},
                    primary_sweep_variable=sweep_vars[0],
                    report_category="Fields",
                )
                if not data:
                    raise RuntimeError("get_solution_data returned no data "
                                       "(fields saved per variation? sweep variable name correct?)")
                keys, columns = extract(data, sweep_vars, EXPRESSIONS)

                # network data (S/Z/Y parameters): fast, no field loading, no "Phase"
                if NETWORK_EXPRESSIONS:
                    net = hfss.post.get_solution_data(
                        expressions=NETWORK_EXPRESSIONS,
                        setup_sweep_name=NETWORK_SETUP or setup,
                        variations={**sweep_variations, "Freq": [FREQ]},
                        primary_sweep_variable=sweep_vars[0],
                        report_category=NETWORK_CATEGORY,
                    )
                    if not net:
                        raise RuntimeError("no network data (expression names / category / setup correct?)")
                    net_keys, net_cols = extract(net, sweep_vars, NETWORK_EXPRESSIONS)
                    for expr in NETWORK_EXPRESSIONS:
                        lookup = dict(zip(net_keys, net_cols[expr]))
                        columns[expr] = [lookup.get(k, "") for k in keys]  # align by variation

                # write
                header = list(columns)
                csv_path = out_dir / f"{design}.csv"
                with open(csv_path, "w", newline="") as f:
                    writer = csv.writer(f)
                    if multi:
                        # baseline first, then in the order the variables are defined
                        changed = changed_vars(keys, sweep_vars)
                        order = sorted(range(len(keys)), key=lambda i: (len(changed[i]), changed[i]))
                        writer.writerow(["changed", *sweep_vars, *header])
                        for i in order:
                            label = "+".join(sweep_vars[j] for j in changed[i]) or "baseline"
                            writer.writerow([label, *keys[i], *(columns[e][i] for e in header)])
                    else:
                        order = sorted(range(len(keys)), key=lambda i: keys[i])
                        writer.writerow([sweep_vars[0], *header])
                        for i in order:
                            writer.writerow([keys[i][0], *(columns[e][i] for e in header)])
                print(f"OK    {project_name} / {design}: {len(keys)} variations -> {csv_path}")

            except Exception as err:  # keep going if one design fails
                traceback.print_exc()
                print(f"FAIL  {project_name} / {design} ({err})")
                if DEBUG_CONSOLE:
                    import code
                    code.interact(local=locals())

        desktop.odesktop.CloseProject(project_name)  # closes without saving
finally:
    desktop.release_desktop(close_projects=True, close_on_exit=True)