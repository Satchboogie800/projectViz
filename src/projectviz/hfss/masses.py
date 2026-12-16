"""Tissue masses of the head model: volume × mass density, summed per material. Needed once per model.

    python masses.py   ->   data/tissue_masses.csv   (tissue, material, mass_kg)

Works on a temporary copy of the project, so it also runs while another script has the project open.
Only the geometry is read, no field solution.
"""
import shutil
import tempfile
from pathlib import Path

import pandas as pd

from projectviz.config import ANSYS_DIR, DATA_DIR
from projectviz.datasets.quantities import TISSUE_MATERIALS
from projectviz.hfss.session import open_design

AEDT_PATH = ANSYS_DIR / "vhp_lhs_datacollection.aedt"
DESIGN = "lhs_base"
OUT_CSV = DATA_DIR / "tissue_masses.csv"
LENGTH_TO_M = {"mm": 1e-3, "cm": 1e-2, "meter": 1.0, "m": 1.0}


def material_masses(hfss):
    """{material (lower case): mass in kg} over all solid objects; objects without a density are skipped."""
    volume_to_m3 = LENGTH_TO_M[hfss.modeler.model_units] ** 3
    masses = {}
    for obj in hfss.modeler.solid_objects:
        try:
            density = float(hfss.materials[obj.material_name].mass_density.value)   # kg/m³
        except (AttributeError, KeyError, TypeError, ValueError):
            continue                                                             # e.g. PEC
        key = obj.material_name.lower()
        masses[key] = masses.get(key, 0.0) + obj.volume * volume_to_m3 * density
    return masses


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / AEDT_PATH.name
        shutil.copy2(AEDT_PATH, copy)                  # only the .aedt: geometry, no results
        with open_design(copy, DESIGN) as hfss:
            masses = material_masses(hfss)

    rows = [{"tissue": t, "material": mat, "mass_kg": masses.get(mat.lower())}
            for t, (_, mat) in TISSUE_MATERIALS.items()]
    table = pd.DataFrame(rows)
    table.to_csv(OUT_CSV, index=False)
    print(table.to_string(index=False))
    print(f"total tissue mass: {table['mass_kg'].sum():.2f} kg -> {OUT_CSV}")
    missing = table.loc[table["mass_kg"].isna(), "material"].tolist()
    if missing:
        print(f"no objects found for: {missing} (material names: {sorted(masses)})")
