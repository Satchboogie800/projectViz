import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data" / "raw" / "csv"
FILES = ["max1gSAR_sph_zOFF_WM.csv", "max1gSAR_vhp_zOff_WM.csv"]
PLOT_LEGENDS = {"max1gSAR_sph_zOFF_WM.csv" : "Spherical", "max1gSAR_vhp_zOff_WM.csv": "VHP"}
DATA_DIR.mkdir(parents=True, exist_ok=True)

def read_data(filename):
    df = pd.read_csv(DATA_DIR / filename)
    return df, filename
fig,ax = plt.subplots(1,1)
for f in FILES:
    df, filename = read_data(f)
    x = df.iloc[:, -2]
    y = df.iloc[:, -1]
    ax.plot(x,y, label=PLOT_LEGENDS[filename])

fig.suptitle(r"Max $SAR_{1g}$ in White Matter")
ax.set_xlabel("Z Offset [mm]")
ax.set_ylabel("$SAR_{1g}$[W/kg]")
ax.legend()
plt.show()
