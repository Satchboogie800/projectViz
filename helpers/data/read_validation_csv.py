import pandas as pd
from pathlib import Path
import yaml
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DESIGNS_FILE = PROJECT_ROOT / 'data' / 'raw' / "vhp_validation_designs.csv"
VALUES_FILE = PROJECT_ROOT / 'data' / 'raw' / "vhp_validation_values.csv"
FIELD_DIR = PROJECT_ROOT / "data" / "raw" / "SAR_Plot_Values"


def read_validation_csvs():
    """
    Reads the CSF Files containing run descriptions and evaluation values
    """

    runs_df = pd.read_csv(DESIGNS_FILE)
    values_df = pd.read_csv(VALUES_FILE)
    return runs_df, values_df

def get_studies():
    """
    reads the studies.yaml file for different simulation groups
    """
    with open(PROJECT_ROOT / "data" / "studies.yaml", encoding="utf-8") as f:
        studies = yaml.safe_load(f)
    return studies

def create_plot_data():
    runs_df, values_df = read_validation_csvs()
    studies = get_studies()
    table = runs_df.set_index("Run").join(values_df.set_index("Run"))
    table["SAR_avg_CSF"] = table["SAR_CSF"] / table["Volume_CSF"]
    table["SAR_avg_GM"] = table["SAR_GM"] / table["Volume_GM"]
    table["SAR_avg_Eye"] = table["SAR_Eye"] / table["Volume_Eye"]
    table["B1p_over_B1p"] = table["B1p"] / table["B1m"]
    table["SAR_norm_CSF"] = table["SAR_avg_CSF"] / table["B1p"]**2
    table["SAR_norm_GM"] = table["SAR_avg_GM"] / table["B1p"]**2
    table["SAR_norm_Eye"] = table["SAR_avg_Eye"] / table["B1p"]**2
    table["SAR_norm_max"] = table["Max_SAR"] / table["B1p"]**2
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
    return 0,0,0

def field_file(run, quantity="SAR", plane="XPlane"):
    return FIELD_DIR / f"{quantity}_{plane}_{run}"

