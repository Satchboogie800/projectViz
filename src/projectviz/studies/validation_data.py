import pandas as pd
import yaml
import numpy as np

from projectviz.config import DATA_DIR
from projectviz.datasets.load import load_csv, add_per_b1

DESIGNS_FILE = DATA_DIR / "raw" / "vhp_validation_designs.csv"
VALUES_FILE = DATA_DIR / "raw" / "vhp_validation_values.csv"
FIELD_DIR = DATA_DIR / "raw" / "SAR_Plot_Values"


def get_studies():
    """
    reads the studies.yaml file for different simulation groups
    """
    with open(DATA_DIR / "studies.yaml", encoding="utf-8") as f:
        studies = yaml.safe_load(f)
    return studies

def create_plot_data():
    """Verification runs (descriptions + values) as one table per study from studies.yaml."""
    studies = get_studies()
    runs = pd.read_csv(DESIGNS_FILE).set_index("Run")
    table = runs.join(load_csv(VALUES_FILE, "validation").set_index("Run"))
    for t in ("csf", "gm", "eye"):
        table[f"sar_vavg_{t}"] = table[f"sar_vint_{t}"] / table[f"volume_{t}"]
    table = add_per_b1(table)
    study_tables = {}
    for name, cfg in studies.items():
        study_tables[name] = table.loc[cfg["runs"]].copy()
    return study_tables, studies

def load_fld_plane(path, axes=("y", "z")):
    """Reads an HFSS .fld export of one plane -> (coord_a, coord_b, 2D grid). NaN = no tissue."""
    data = np.loadtxt(path, skiprows=2)
    col = {"x": 0, "y": 1, "z": 2}
    a, b, v = data[:, col[axes[0]]], data[:, col[axes[1]]], data[:, 3]
    a_u, b_u = np.unique(a), np.unique(b)               # the grid coordinates
    grid = np.full((len(b_u), len(a_u)), np.nan)
    grid[np.searchsorted(b_u, b), np.searchsorted(a_u, a)] = v
    return a_u, b_u, grid

def field_file(run, quantity="SAR", plane="XPlane"):
    return FIELD_DIR / f"{quantity}_{plane}_{run}"

