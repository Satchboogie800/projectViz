import math
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.lines import Line2D

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "parametric_csv_ba"
STUDY_FILE_PATHS = {
    "z_off_sph": DATA_DIR / "Birdcage_29x29_sph" / "ltm_zoffset.csv",
    "z_off_vhp": DATA_DIR / "Birdcage_29x29_vhp_parametric" / "vhp_zOffset.csv",
    "x_off_sph": DATA_DIR / "Birdcage_29x29_sph" / "ltm_xoffset.csv",
    "x_off_vhp": DATA_DIR / "Birdcage_29x29_vhp_parametric" / "vhp_xOffset.csv",
    "y_off_vhp": DATA_DIR / "Birdcage_29x29_vhp_parametric" / "vhp_yOffset.csv",
    "dielectric_sph": DATA_DIR / "29x29_sph_dielectricVar" / "ltm_dielectricVar.csv",
    "dielectric_vhp": DATA_DIR / "29x29_vhp_dielectricVar" / "vhp_dielectricVar.csv",
}

SAR_PREFIXES = ("avgSAR", "maxSAR")
B1_REFS = {
    "b1c": "b1p_center",
    "b1wm": "b1p_avg_WM",
}

def b1_to_uT(df):
    """Convert all B1 columns (b1p_*, b1m_*) from T to µT."""
    b1_cols = [c for c in df.columns if c.startswith(("b1p", "b1m"))]
    return df.assign(**{c: df[c] * 1e6 for c in b1_cols})

def add_b1_normalized_sar(df):
    """Add SAR / B1^2 columns for every avgSAR* and maxSAR* column."""
    sar_cols = [c for c in df.columns
                if c.startswith(SAR_PREFIXES) and "_norm_" not in c]
    new_cols = {}
    for col in sar_cols:
        for suffix, b1_col in B1_REFS.items():
            if b1_col not in df.columns:
                continue
            new_cols[f"{col}_norm_{suffix}"] = df[col] / df[b1_col] ** 2
    return df.assign(**new_cols)


def plot_keys(ax, keys, df1, df2):
    x1 = df1.iloc[:, 0]
    x2 = df2.iloc[:, 0]
    for i, (study, lab) in enumerate(keys.items()):
        color = f"C{i}"
        ax.plot(x1, df1[study], linestyle="--", color=color)
        ax.plot(x2, df2[study], linestyle="-", label=lab, color=color)
    ax.legend(loc="upper left")


def plot_fig(layout, df1, df2,
             ylabels, xlabel=None, ncols=2, title=""):
    nrows = math.ceil(len(layout) / ncols)
    fig, axs = plt.subplots(nrows, ncols, sharex=True, squeeze=False,
                            figsize=(6 * ncols, 4 * nrows))
    for ax, keys, ylabel in zip(axs.flat, layout, ylabels):
        plot_keys(ax, keys, df1, df2)
        ax.set_ylabel(ylabel)
    for ax in axs.flat[len(layout):]:
        ax.set_visible(False)
    for ax in axs[-1, :]:
        ax.set_xlabel(xlabel or df1.columns[0])
    fig.suptitle(title)
    fig.legend(handles=[Line2D([], [], color="gray", linestyle="-",  label="VHP"),
                        Line2D([], [], color="gray", linestyle="--", label="Sphere")],
               loc="upper right")
    #fig.tight_layout()
    return fig, axs




if __name__ == "__main__":
    data = {name: pd.read_csv(path) for name, path in STUDY_FILE_PATHS.items()}
    data = {name: add_b1_normalized_sar(b1_to_uT(df)) for name, df in data.items()}
    df = data["x_off_vhp"]
    data["x_off_vhp"] = df[df["cs_xOff"] < 40]
    for key in data.keys():
        print(data[key].columns)
        break

    y_labels = [r"$B_{1p}$", r"$SAR_{avg}/B_{1+}^2$", r"$SAR_{1g}/B_{1+}^2$", r"$SAR_{1g}$", "S"]
    layout = [
        {"b1p_center" : r"center", "b1p_avg_WM" : "WM average"},

        {"avgSAR_CSF_norm_b1wm" : "CSF",
         #"avgSAR_Skin_norm_b1wm" : "Skin"
         },

        {"maxSAR_CSF_norm_b1wm": "CSF",
         "maxSAR_Skin_norm_b1wm": "Skin"},

        {"maxSAR_CSF": "CSF",
         "maxSAR_Skin": "Skin"},

        {"dB(S(1,1))": "S11",
         "dB(S(2,1))": "S21"},


        # adjust to your real column names
    ]
    plot_fig(layout, data["z_off_sph"], data["z_off_vhp"], ylabels=y_labels, xlabel="Z-Offset (mm)",
             title="Z Offset")
    plot_fig(layout, data["x_off_sph"], data["x_off_vhp"], ylabels=y_labels, xlabel="X-Offset (mm)",
             title="X Offset")
    plot_fig(layout, data["x_off_sph"], data["y_off_vhp"], ylabels=y_labels, xlabel="X/Y-Offset (mm)",
             title="Y Offset (VHP) vs. X Offset (SPH)")
    plot_fig(layout, data["dielectric_sph"], data["dielectric_vhp"], ylabels=y_labels, xlabel="Scaling a",
             title="Variation in dielectric properties (from 2x for a=0 to 1x for a=1")


    plt.show()