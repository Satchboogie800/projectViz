"""Load result tables in the common naming scheme (see quantities.py) and add normalized columns.

    df = add_per_b1(load_csv(path, "bachelor"))

After loading, B1 is always in T. Normalized SAR (add_per_b1) is always in W/(kg·µT²).
"""
import pandas as pd

from projectviz.config import DATA_DIR
from projectviz.datasets.quantities import standardize

B1_REFERENCES = {"b1c": "b1p_center", "b1wm": "b1p_wm"}   # suffix -> B1 column to divide by
SAR_PREFIXES = ("sar_avg_", "sar_vavg_", "pssar1g_")       # columns that get normalized


def load_csv(path, source):
    """Read a CSV and rename its columns (source: "hfss", "bachelor", "validation")."""
    df = standardize(pd.read_csv(path), source)
    if source == "validation":                 # the verification CSV stores B1 in µT
        for col in ("b1p_center", "b1m_center"):
            df[col] = df[col] * 1e-6
    return df


def add_per_b1(df):
    """Add <col>_per_b1c and <col>_per_b1wm (SAR / B1², in W/(kg·µT²)) for every SAR column.
    A reference that is missing in df (e.g. b1p_wm in the verification data) is skipped."""
    sar_cols = [c for c in df.columns if c.startswith(SAR_PREFIXES) and "_per_" not in c]
    new = {}
    for suffix, b1_col in B1_REFERENCES.items():
        if b1_col not in df.columns:
            continue
        b1_ut_squared = (df[b1_col] * 1e6) ** 2
        for col in sar_cols:
            new[f"{col}_per_{suffix}"] = df[col] / b1_ut_squared
    return pd.concat([df, pd.DataFrame(new, index=df.index)], axis=1)   # all new columns at once


def load_results(folder=DATA_DIR / "lhs_xyz_results", setups_csv=DATA_DIR / "lhs_xyz.csv"):
    """Combine the one-row CSVs from extract_one.py (setup*.csv) into one table (common names).
    Prints which setups of the setup CSV are missing or failed."""
    files = sorted(folder.glob("setup*.csv"), key=lambda p: int(p.stem.removeprefix("setup")))
    if not files:
        raise FileNotFoundError(f"no setup*.csv in {folder}")
    df = standardize(pd.concat([pd.read_csv(f) for f in files], ignore_index=True), "hfss")

    expected = pd.read_csv(setups_csv)["setup"]
    missing = [s for s in expected if s not in set(df["setup"])]
    failed = df.loc[df["status"] == "failed", "setup"].tolist()
    print(f"{len(df)} of {len(expected)} setups loaded, status: {df['status'].value_counts().to_dict()}")
    if missing:
        print(f"missing ({len(missing)}): {' '.join(missing)}")
    if failed:
        print(f"failed  ({len(failed)}): {' '.join(failed)}")
    return df
