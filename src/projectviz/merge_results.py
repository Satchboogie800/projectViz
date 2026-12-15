"""Collect the one-row CSVs from run_one.py into one table and list what is missing or failed."""
from pathlib import Path

import pandas as pd

RESULTS_DIR = Path(__file__).resolve().parents[2] / "data" / "lhs_xyz_results"
SETUPS_CSV = RESULTS_DIR.parent / "lhs_xyz.csv"
OUT = RESULTS_DIR.parent / "lhs_xyz_merged.csv"

files = sorted(RESULTS_DIR.glob("setup*.csv"), key=lambda p: int(p.stem.removeprefix("setup")))
df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
df.to_csv(OUT, index=False)

all_setups = pd.read_csv(SETUPS_CSV)["setup"]
missing = sorted(set(all_setups) - set(df["setup"]), key=lambda s: int(s.removeprefix("setup")))
failed = df.loc[df["status"] == "failed", "setup"].tolist()
print(f"{len(df)} rows -> {OUT}")
print(f"status: {df['status'].value_counts().to_dict()}")
print(f"missing ({len(missing)}): {' '.join(missing)}")
print(f"failed  ({len(failed)}): {' '.join(failed)}")
