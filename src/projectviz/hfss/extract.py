"""Read the results of already solved designs and save them as CSV (one file per design).

Output: <DATA_DIR>/<project name>/<design>.csv with one row per solved variation.
Several swept variables (e.g. the dielectric one-at-a-time study) get an extra column
"changed": which variable differs from the baseline ("baseline" = none).
"""
import traceback

from projectviz.config import ANSYS_DIR, DATA_DIR
from projectviz.datasets.quantities import HFSS_EXPRESSIONS, NETWORK_EXPRESSIONS
from projectviz.hfss.results import read_table
from projectviz.hfss.session import open_design

#  settings
# .aedt file -> {design: swept variable(s)}
#   "$a"                  one swept variable
#   ["$a_*", "$b_*"]      several variables; patterns (* ? [..]) match all variables of that name
PROJECTS = {
    #ANSYS_DIR / "29x29_vhp_dielectricVar.aedt": {
    #    "vhp_dielectricVar": "$a",
    #},
    ANSYS_DIR / "vhp_lhs_datacollection.aedt": {
        "lhs_base": ["$a_*", "$b_*"],
    },
}
SETUP = None          # e.g. "Setup1 : LastAdaptive"; None = first setup of the design
NON_GRAPHICAL = False # False = watch it work in a visible AEDT window
DEBUG_CONSOLE = True  # on failure: open a Python console with the loaded data (exit: Ctrl+Z, Enter)
# -------------------------------------------------------------------------


def label_changed(table, variables):
    """Add column "changed" (which variable differs from its most common value) and sort:
    baseline first, then one row per variable in definition order."""
    reference = table[variables].mode().iloc[0]          # most common value of each variable
    differs = table[variables] != reference
    table.insert(0, "changed", ["+".join(v for v in variables if row[v]) or "baseline"
                                for _, row in differs.iterrows()])
    # sort key: number of changed variables first, then the position of the changed variable
    sort_key = differs.sum(axis=1) * len(variables) + differs.values.argmax(axis=1)
    return table.iloc[sort_key.argsort(kind="stable")]


def extract_design(aedt_path, design, spec):
    patterns = [spec] if isinstance(spec, str) else spec
    with open_design(aedt_path, design, NON_GRAPHICAL) as hfss:
        table = read_table(hfss, {p: "All" for p in patterns}, setup=SETUP)

    variables = [c for c in table.columns if c not in HFSS_EXPRESSIONS + NETWORK_EXPRESSIONS]
    if len(variables) > 1:
        table = label_changed(table, variables)
    else:
        table = table.sort_values(variables[0])

    out_csv = DATA_DIR / aedt_path.stem / f"{design}.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_csv, index=False)
    print(f"OK    {aedt_path.stem} / {design}: {len(table)} variations -> {out_csv}")


if __name__ == "__main__":
    for aedt_path, designs in PROJECTS.items():
        for design, spec in designs.items():
            try:
                extract_design(aedt_path, design, spec)
            except Exception as err:  # keep going if one design fails
                traceback.print_exc()
                print(f"FAIL  {aedt_path.stem} / {design} ({err})")
                if DEBUG_CONSOLE:
                    import code
                    code.interact(local=locals())
