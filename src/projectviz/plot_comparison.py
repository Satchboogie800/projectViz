import math
from pathlib import Path
import numpy as np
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
    ax.legend()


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

def mse_scaled(y1, y2):
    a = np.dot(y1,y2) /np.dot(y2, y2)
    return np.mean((y1-a*y2)**2), a

def find_similarities(df1, df2):
    columns = df1.columns
    x1 = df1[columns[0]]
    x2 = df2[df2.columns[0]]
    dx2 = x2.iloc[1] - x2.iloc[0]
    for col in columns:
        if col in df2.columns:
            #col_norm1 = (df1[col]/df1[col].mean()).to_numpy()
            #col_norm2 = (df2[col]/df2[col].mean()).to_numpy()
            col_norm1 = df1[col].to_numpy()
            col_norm2 = df2[col].to_numpy()
            shifts = range(-3, 4)
            results = [mse_scaled(col_norm1[max(0, k):len(col_norm1) + min(0, k)],
                                  col_norm2[max(0, -k):len(col_norm2) + min(0, -k)])
                       for k in shifts]
            mses, scales = zip(*results)
            i_best = np.argmin(mses)
            best, a_best = shifts[i_best], scales[i_best]
            a0 = scales[shifts.index(0)]            # scale without shift
            print(col, best, a_best)

            fig, axs = plt.subplots(1, 3, figsize=(14, 4))
            axs[0].plot(x1, col_norm1)
            axs[0].plot(x2, col_norm2)
            axs[0].set_title("raw")

            axs[1].plot(x1, col_norm1)
            axs[1].plot(x2, a0*col_norm2)
            axs[1].set_title(f"scaled, a = {a0:.3g}")

            axs[2].plot(x1, col_norm1)
            axs[2].plot(x2 + best*dx2, a_best*col_norm2)
            axs[2].set_title(f"scaled + shifted, a = {a_best:.3g}, shift = {best*dx2:g} mm")
            fig.suptitle(col)
            plt.show()

def find_similar_positions(df1, df2, offset=[0], columns_to_check=None):
    cols = []
    fig, axs = plt.subplots(1,len(offset), squeeze=False, figsize=(4*len(offset), 11), sharey=True, sharex=True)
    if columns_to_check is None:
        cols = [c for c in df1.columns[1:] if c in df2.columns]
        print(cols)
    else:
        cols = [c for c in df1.columns[1:] if c in df2.columns and c in columns_to_check]
        print(cols)
    x1 = df1.iloc[:,0].to_numpy()
    x2 = df2.iloc[:,0].to_numpy()
    for off in range(len(offset)):
        sl1 = slice(max(0, offset[off]), len(x1) + min(0, offset[off])) #Indices such that for an offset, overlapping
        sl2 = slice(max(0, -offset[off]), len(x2) + min(0, -offset[off])) # values are removed
        R = {} # Residuals
        for col in cols:
            y1, y2 = df1[col].to_numpy()[sl1], df2[col].to_numpy()[sl2]
            _, a = mse_scaled(y1, y2)
            R[col] = (y1 - a * y2) / np.abs(y1).mean()
        R_df = pd.DataFrame(R, index=x1[sl1])
        dx = x1[1] - x1[0]
        ax = axs[0,off]
        ax.imshow(R_df.abs().T, aspect="auto", vmin=0, vmax=1,
                  extent=[R_df.index[0] - dx/2, R_df.index[-1] + dx/2, len(cols) - 0.5, -0.5])
        ax.set_yticks(range(len(R_df.columns)), R_df.columns)
    fig.colorbar(ax.images[0])
    plt.show()


if __name__ == "__main__":
    data = {name: pd.read_csv(path) for name, path in STUDY_FILE_PATHS.items()}
    data = {name: add_b1_normalized_sar(b1_to_uT(df)) for name, df in data.items()}
    df = data["x_off_vhp"]
    data["x_off_vhp"] = df[df["cs_xOff"] < 40]
    for key in data.keys():
        print(data[key].columns)
        break


    find_similar_positions(data["z_off_vhp"], data["z_off_sph"], columns_to_check=['avgSAR_GM_norm_b1c',
           'avgSAR_GM_norm_b1wm', 'avgSAR_WM_norm_b1c', 'avgSAR_WM_norm_b1wm',
           'avgSAR_CSF_norm_b1c', 'avgSAR_CSF_norm_b1wm', 'avgSAR_Skin_norm_b1c',
           'avgSAR_Skin_norm_b1wm', 'avgSAR_All_norm_b1c', 'avgSAR_All_norm_b1wm',
           'maxSAR_All_norm_b1c', 'maxSAR_All_norm_b1wm', 'maxSAR_GM_norm_b1c',
           'maxSAR_GM_norm_b1wm', 'maxSAR_WM_norm_b1c', 'maxSAR_WM_norm_b1wm',
           'maxSAR_CSF_norm_b1c', 'maxSAR_CSF_norm_b1wm', 'maxSAR_Skin_norm_b1c',
           'maxSAR_Skin_norm_b1wm'], offset=[-2,-1,0,1,2])
    #find_similarities(data["z_off_vhp"], data["z_off_sph"])



    """
    y_labels = [r"$B_{1p}$", r"$SAR_{avg}/B_{1+}^2$", r"$SAR_{1g}/B_{1+}^2$", r"$SAR_{1g}$", "S"]
    layout = [
        {"b1p_center" : r"center", "b1p_avg_WM" : "WM average"},

        {"avgSAR_CSF_norm_b1wm" : "CSF",
         "avgSAR_Skin_norm_b1wm" : "Skin"
         },

        {"maxSAR_CSF_norm_b1wm": "CSF",
         "maxSAR_Skin_norm_b1wm": "Skin"},

        {"maxSAR_CSF": "CSF",
         "maxSAR_Skin": "Skin"},

        {"dB(S(1,1))" : "S11"}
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
    """
