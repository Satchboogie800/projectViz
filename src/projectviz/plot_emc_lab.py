import re
from pathlib import Path
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FOLDER = PROJECT_ROOT / "data" / "raw" / "csv_emc_lab"

GROUP_SIZES = [6, 3, 2,10,7]
GROUP_TITLES = ["Crosstalk Layout Issues",
                "Crosstalk Layout Issues",
                "Crosstalk Layout Issues",
                "Inductance of Capacitors - Via’s and Value",
                "Discontinuities - Stubs"]
PLOT_LABELS = [["A-B Floating","A-B SW1/SW2 Closed","A-B SW1 Closed","B-C Floating","A-C Floating","A-C No Resistance"],
               ["D-E","D-F","D-F No Resistance"],["H-G","H-G No Resistance"],
               ["1-4","2-5","3-6","15-16","19-20","7-11","8-12","9-13","10-14"],
               ["I1-O1","I2-O2","I3-O3","I4-O4","I4-O5","I4-O6","I4-O6 with Res in O5"]]
SEP = ","

# natural sort so "file10.csv" comes after "file9.csv"
natkey = lambda p: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]
files = sorted(FOLDER.glob("*.csv"), key=natkey)

def read(f):
    raw = pd.read_csv(f, sep=SEP, header=None, dtype=str)
    hdr = raw.index[raw[0].str.strip() == "Freq"][0]          # row containing "Freq ... Amp"
    amp_col = raw.columns[raw.loc[hdr].str.strip() == "Amp"][0]
    data = raw.loc[hdr + 1:, [0, amp_col]].apply(pd.to_numeric, errors="coerce").dropna()
    data.columns = ["Freq", f.stem]
    return data.reset_index(drop=True)

groups, i = {}, 0
for g, n in enumerate(GROUP_SIZES, 1):
    dfs = [read(f) for f in files[i:i + n]]
    groups[f"group{g}"] = pd.concat([dfs[0][["Freq"]]] + [d.iloc[:, [1]] for d in dfs], axis=1)
    i += n

import matplotlib.pyplot as plt

for n, (name, df) in enumerate(groups.items()):
    ax = df.plot(x="Freq", title=GROUP_TITLES[n], figsize=(8, 4.5))
    ax.set(xlabel="Frequency / Hz", ylabel="Amplitude / dBm", xscale="log")
    ax.legend(PLOT_LABELS[n])
    ax.grid(True, which="both", alpha=0.3)
    plt.tight_layout()
    # plt.savefig(FOLDER / f"{name}.png", dpi=200)
plt.show()