"""Sphere vs. VHP head model: where is the sphere a valid approximation?

Data: the bachelor-thesis sweeps (x/y/z offset, dielectric scaling) for both models.
- plot_residuals: after the best scaling factor, how far do the VHP and sphere curves still differ,
  per quantity and position (heatmap), optionally with the sphere curve shifted by a few steps
- plot_comparison: VHP (solid) and sphere (dashed) curves side by side
"""
import math

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D

from projectviz.config import DATA_DIR
from projectviz.datasets.load import add_per_b1, load_csv

BA_DIR = DATA_DIR / "parametric_csv_ba"
STUDY_FILE_PATHS = {
    "z_off_sph": BA_DIR / "Birdcage_29x29_sph" / "ltm_zoffset.csv",
    "z_off_vhp": BA_DIR / "Birdcage_29x29_vhp_parametric" / "vhp_zOffset.csv",
    "x_off_sph": BA_DIR / "Birdcage_29x29_sph" / "ltm_xoffset.csv",
    "x_off_vhp": BA_DIR / "Birdcage_29x29_vhp_parametric" / "vhp_xOffset.csv",
    "y_off_vhp": BA_DIR / "Birdcage_29x29_vhp_parametric" / "vhp_yOffset.csv",
    "dielectric_sph": BA_DIR / "29x29_sph_dielectricVar" / "ltm_dielectricVar.csv",
    "dielectric_vhp": BA_DIR / "29x29_vhp_dielectricVar" / "vhp_dielectricVar.csv",
}


def load_studies():
    """All sweeps in the common naming, with SAR/B1² columns. First column = swept variable."""
    data = {name: add_per_b1(load_csv(path, "bachelor")) for name, path in STUDY_FILE_PATHS.items()}
    df = data["x_off_vhp"]
    data["x_off_vhp"] = df[df["cs_xOff"] < 40]   # same x range as the sphere sweep
    return data


# ---------------------------------------------------------------- residuals after scaling
def best_scale(y1, y2):
    """Factor a that makes a·y2 closest to y1 (least squares), and the remaining mean squared error."""
    a = np.dot(y1, y2) / np.dot(y2, y2)
    return a, np.mean((y1 - a * y2) ** 2)


def align(x1, y1, x2, y2, shift=0.0):
    """Curve 2, shifted by `shift` (same unit as x), interpolated at the positions of curve 1.
    Only positions inside both curves are kept -> (x, y1, y2) of equal length.
    Where the positions coincide, the interpolation returns exactly the original values."""
    x2 = np.asarray(x2, dtype=float) + shift
    order = np.argsort(x2)
    x2, y2 = x2[order], np.asarray(y2, dtype=float)[order]
    x1, y1 = np.asarray(x1, dtype=float), np.asarray(y1, dtype=float)
    inside = (x1 >= x2[0]) & (x1 <= x2[-1])
    return x1[inside], y1[inside], np.interp(x1[inside], x2, y2)


def residual_table(df_vhp, df_sph, columns, shift=0, scaled=True):
    """|VHP − a·sphere| / mean|VHP| per position (rows) and quantity (columns).
    scaled=True:  a = best scaling factor per quantity over the whole sweep -> measures the SHAPE
    scaled=False: a = 1 -> absolute difference (shape AND level)
    0 = identical, 1 = differences as large as the values themselves.
    Where scaled is small but unscaled is large, the sphere is only off by a constant factor.
    shift: in steps of the VHP grid spacing (e.g. -1 = sphere moved one step down)."""
    columns = [c for c in columns if c in df_vhp.columns and c in df_sph.columns]
    x1, x2 = df_vhp.iloc[:, 0].to_numpy(), df_sph.iloc[:, 0].to_numpy()
    dx = x1[1] - x1[0]
    residuals = {}
    for col in columns:
        x, y1, y2 = align(x1, df_vhp[col], x2, df_sph[col], shift * dx)
        a = best_scale(y1, y2)[0] if scaled else 1.0
        residuals[col] = np.abs(y1 - a * y2) / np.abs(y1).mean()
    return pd.DataFrame(residuals, index=pd.Index(x, name=df_vhp.columns[0]))


def plot_residuals(df_vhp, df_sph, columns, shifts=(0,), scaled=True, title=""):
    """Heatmap of residual_table per shift: quantity (rows) over position (x axis).
    Colour scale: linear 0-1 for scaled, logarithmic 0.03-10 for absolute (the absolute values
    span more than two orders of magnitude; values below 0.03 are shown as 0.03)."""
    dx = df_vhp.iloc[1, 0] - df_vhp.iloc[0, 0]
    fig, axs = plt.subplots(1, len(shifts), squeeze=False, figsize=(4 * len(shifts), 11),
                            sharey=True, sharex=True)
    for ax, shift in zip(axs[0], shifts):
        table = residual_table(df_vhp, df_sph, columns, shift, scaled)
        columns = list(table.columns)
        scale = dict(vmin=0, vmax=1) if scaled else dict(norm=LogNorm(vmin=0.03, vmax=10))
        im = ax.imshow(table.T, aspect="auto", **scale,
                       extent=[table.index[0] - dx / 2, table.index[-1] + dx / 2, len(columns) - 0.5, -0.5])
        ax.set_yticks(range(len(columns)), columns)
        ax.set_title(f"sphere shifted by {shift * dx:g}")
    fig.colorbar(im)
    fig.suptitle(f"{title} - {'scaled (shape only)' if scaled else 'absolute (shape + level)'}")
    return fig


def rank_positions(df_vhp, df_sph, columns):
    """Positions sorted from most similar to least similar (VHP vs. sphere, no shift).

    mean_residual  mean of residual_table over all quantities (shape after scaling) -> sort key
    max_residual   largest single residual, and worst_quantity: where it occurs
    mean_ratio     mean of VHP / sphere over all quantities, without scaling (absolute level)
    """
    res = residual_table(df_vhp, df_sph, columns)
    x1, x2 = df_vhp.iloc[:, 0].to_numpy(), df_sph.iloc[:, 0].to_numpy()
    ratios = {}
    for col in res.columns:
        _, y1, y2 = align(x1, df_vhp[col], x2, df_sph[col])
        ratios[col] = y1 / y2
    ratios = pd.DataFrame(ratios, index=res.index)
    ranking = pd.DataFrame({"mean_residual": res.mean(axis=1), "max_residual": res.max(axis=1),
                            "worst_quantity": res.idxmax(axis=1), "mean_ratio": ratios.mean(axis=1)})
    return ranking.sort_values("mean_residual")


def plot_best_shift(df_vhp, df_sph, column, shifts=range(-3, 4)):
    """One quantity: raw, scaled, and scaled + best shift (VHP vs. sphere)."""
    x1, x2 = df_vhp.iloc[:, 0].to_numpy(), df_sph.iloc[:, 0].to_numpy()
    y1, y2 = df_vhp[column].to_numpy(), df_sph[column].to_numpy()
    dx = x1[1] - x1[0]
    fits = {}                                            # shift -> (a, mse)
    for k in shifts:
        _, y1_k, y2_k = align(x1, y1, x2, y2, k * dx)
        fits[k] = best_scale(y1_k, y2_k)
    best = min(fits, key=lambda k: fits[k][1])
    a0, a_best = fits[0][0], fits[best][0]

    fig, axs = plt.subplots(1, 3, figsize=(14, 4))
    for ax, y2_plot, x2_plot, title in [
            (axs[0], y2, x2, "raw"),
            (axs[1], a0 * y2, x2, f"scaled, a = {a0:.3g}"),
            (axs[2], a_best * y2, x2 + best * dx, f"scaled + shifted, a = {a_best:.3g}, shift = {best * dx:g}")]:
        ax.plot(x1, y1, label="VHP")
        ax.plot(x2_plot, y2_plot, label="Sphere")
        ax.set_title(title)
    axs[0].legend()
    fig.suptitle(column)
    return fig


# ---------------------------------------------------------------- curves side by side
def plot_comparison(layout, df_sph, df_vhp, ylabels, xlabel=None, ncols=2, title=""):
    """One subplot per dict in `layout` ({column: legend label}); VHP solid, sphere dashed."""
    nrows = math.ceil(len(layout) / ncols)
    fig, axs = plt.subplots(nrows, ncols, sharex=True, squeeze=False, figsize=(6 * ncols, 4 * nrows))
    for ax, keys, ylabel in zip(axs.flat, layout, ylabels):
        for i, (col, name) in enumerate(keys.items()):
            ax.plot(df_sph.iloc[:, 0], df_sph[col], linestyle="--", color=f"C{i}")
            ax.plot(df_vhp.iloc[:, 0], df_vhp[col], linestyle="-", color=f"C{i}", label=name)
        ax.legend()
        ax.set_ylabel(ylabel)
    for ax in axs.flat[len(layout):]:
        ax.set_visible(False)
    for ax in axs[-1, :]:
        ax.set_xlabel(xlabel or df_sph.columns[0])
    fig.suptitle(title)
    fig.legend(handles=[Line2D([], [], color="gray", linestyle="-", label="VHP"),
                        Line2D([], [], color="gray", linestyle="--", label="Sphere")], loc="upper right")
    return fig


def plot_all_comparisons(data):
    """The standard comparison figures for z, x, y offset and dielectric scaling."""
    # B1 in µT for these plots only
    data = {n: df.assign(b1p_center_ut=df["b1p_center"] * 1e6, b1p_wm_ut=df["b1p_wm"] * 1e6)
            for n, df in data.items()}
    ylabels = [r"$B_{1p}$ [µT]", r"$SAR_{avg}/B_{1+}^2$", r"$SAR_{1g}/B_{1+}^2$", r"$SAR_{1g}$", "S"]
    layout = [
        {"b1p_center_ut": "center", "b1p_wm_ut": "WM average"},
        {"sar_avg_csf_per_b1wm": "CSF", "sar_avg_skin_per_b1wm": "Skin"},
        {"pssar1g_csf_per_b1wm": "CSF", "pssar1g_skin_per_b1wm": "Skin"},
        {"pssar1g_csf": "CSF", "pssar1g_skin": "Skin"},
        {"dB(S(1,1))": "S11"},
    ]
    plot_comparison(layout, data["z_off_sph"], data["z_off_vhp"], ylabels, "Z-Offset (mm)", title="Z Offset")
    plot_comparison(layout, data["x_off_sph"], data["x_off_vhp"], ylabels, "X-Offset (mm)", title="X Offset")
    plot_comparison(layout, data["x_off_sph"], data["y_off_vhp"], ylabels, "X/Y-Offset (mm)",
                    title="Y Offset (VHP) vs. X Offset (SPH)")
    plot_comparison(layout, data["dielectric_sph"], data["dielectric_vhp"], ylabels, "Scaling a",
                    title="Variation in dielectric properties (from 2x for a=0 to 1x for a=1)")


if __name__ == "__main__":
    data = load_studies()

    norm = "b1wm"   # compare SAR / B1+² with B1+ averaged over WM ("b1c" = B1+ at the centre point)
    columns = [f"{q}_{region}_per_{norm}" for q in ("sar_avg", "pssar1g")
               for region in ("gm", "wm", "csf", "skin", "head")]
    # most / least similar positions (no shift) -> candidates for SAR field plots
    sweeps = {"z offset": ("z_off_vhp", "z_off_sph"), "x offset": ("x_off_vhp", "x_off_sph"),
              "y offset (sphere: x)": ("y_off_vhp", "x_off_sph")}
    for name, (vhp, sph) in sweeps.items():
        ranking = rank_positions(data[vhp], data[sph], columns)
        print(f"\n{name}: best 3 and worst 3 positions\n{pd.concat([ranking.head(3), ranking.tail(3)])}")

    # residual heatmaps, scaled and absolute: scaled small + absolute large = only a constant offset
    for name, (vhp, sph) in {"z offset": ("z_off_vhp", "z_off_sph"), "x offset": ("x_off_vhp", "x_off_sph"),
                             "dielectric": ("dielectric_vhp", "dielectric_sph")}.items():
        for scaled in (True, False):
            plot_residuals(data[vhp], data[sph], columns, shifts=(-2, -1, 0, 1, 2), scaled=scaled, title=name)

    # plot_best_shift(data["z_off_vhp"], data["z_off_sph"], "sar_avg_csf_per_b1wm")
    plot_all_comparisons(data)
    plt.show()
