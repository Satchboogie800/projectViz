"""Tissue masses of the head model, as HFSS sees them: ∫ mass density dV over each tissue region.

    python masses.py   ->   data/tissue_masses.csv   (tissue, region, mass_kg)

Needed once per model. The calculator integrates over the mesh, so overlapping objects
(organs inside the skin / fat / body shells) are counted only where they really are.
(Summing object volumes from the geometry counts the overlaps several times.)

Needs a solved design and the project must not be open elsewhere (e.g. by extract.py).
The mass expressions are only added temporarily: the project is closed without saving.
"""
import pandas as pd

from projectviz.config import ANSYS_DIR, DATA_DIR
from projectviz.datasets.quantities import TISSUES
from projectviz.hfss.results import read_table
from projectviz.hfss.session import open_design

AEDT_PATH = ANSYS_DIR / "vhp_lhs_datacollection.aedt"
DESIGN = "lhs_base"
OUT_CSV = DATA_DIR / "tissue_masses.csv"


def add_mass_expression(fr, region):
    """Named expression mass_<region> = ∫ mass density dV over the region (kg)."""
    name = f"mass_{region}"
    fr.CalcStack("clear")
    fr.ClcMaterialValue("Mass Density")
    fr.EnterVol(region)
    fr.CalcOp("Integrate")
    if fr.DoesNamedExpressionExists(name):
        fr.DeleteNamedExpr(name)
    fr.AddNamedExpression(name, "Fields")
    return name


if __name__ == "__main__":
    with open_design(AEDT_PATH, DESIGN) as hfss:
        fr = hfss.odesign.GetModule("FieldsReporter")
        names = {tissue: add_mass_expression(fr, region) for tissue, region in TISSUES.items()}
        values = read_table(hfss, {}, expressions=list(names.values()), network=[]).iloc[0]  # nominal

    table = pd.DataFrame({"tissue": list(names), "region": list(TISSUES.values()),
                          "mass_kg": [values[n] for n in names.values()]})
    table.to_csv(OUT_CSV, index=False)
    print(table.to_string(index=False))
    tissues = table[~table["tissue"].isin(["head", "trachea"])]
    print(f"sum of tissues: {tissues['mass_kg'].sum():.2f} kg, head region: "
          f"{table.set_index('tissue').loc['head', 'mass_kg']:.2f} kg -> {OUT_CSV}")
