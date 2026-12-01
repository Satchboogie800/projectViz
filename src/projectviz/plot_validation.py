import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.backends.backend_pdf import PdfPages
from helpers.data import read_validation_csv as rvc
from pathlib import Path
plt.rcParams["figure.dpi"] = 300

FIGURE_DIR = rvc.PROJECT_ROOT / "figures"
TISSUES = ["GM", "Eye", "CSF"]
TISSUE_COLOR = {"GM" : "C0", "Eye" : "C1", "CSF" : "C2"}

FIGURE_DIR.mkdir(parents=True, exist_ok=True)

DISPLAY_NAMES = {
    "Z_off_200": "200 mm",
    "S_con_002": "ΔS = 0.02",
    "S_con_001": "ΔS = 0.01",
    "S_con_0005": "ΔS = 0.005",
    "Iter_test": "Iterative solver",
    # cut-off study
    "Z_off_50": "50 mm", "Z_off_100": "100 mm", "Z_off_150": "150 mm",
    "Z_off_250": "250 mm", "Z_off_300": "300 mm",
    # mesh study
    "Mesh_18_12": "18/12 mm", "Mesh_15_9": "15/9mm", "Mesh_12_6": "12/6 mm",
}
STUDY_DISPLAY_NAMES = {
    "S_convergence": {          # <- replace with your actual study key
        "Z_off_200": "ΔS = 0.03",
    },
    "solver": {                 # example, if you want it there too
        "S_con_002": "Direct solver",
    },
    "mesh_operations": {
        "Iter_test": "None",
    },
}

def label(name, study=None):
    override = STUDY_DISPLAY_NAMES.get(study, {})
    return override.get(name, DISPLAY_NAMES.get(name, name))


QUANTITY_NAMES = {
    "SAR_norm_CSF": r"Avg SAR$_{1g}$ / $B_{1+}^2$ (CSF)",
    "B1p": r"$|B_{1+}|$",
    "SAR_norm_max": r"Max SAR$_{1g}$ / $B_{1+}^2$",
}

def annotate_steps(ax, x, y, color="C0", fmt="{:+.2f} %",
                   hlines=False, x_off = 0, y_off=6):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    order = np.argsort(x)
    x, y = x[order], y[order]

    if hlines:
        for yi in y:
            ax.axhline(yi, ls="--", lw=0.8, color=color, alpha=0.4)

    n_seg = len(x) - 1

    for i in range(n_seg):
        pct = (y[i + 1] - y[i]) / y[i] * 100
        xm, ym = (x[i] + x[i + 1]) / 2, (y[i] + y[i + 1]) / 2

        angle = 0

        ax.annotate(fmt.format(pct), (xm, ym),
                    textcoords="offset points", xytext=(x_off, y_off),
                    ha="center", va="center", fontsize=8, color=color,
                    rotation=angle, rotation_mode="anchor")

def get_x(df, cfg):
    """x positions and tick labels for a study."""
    values = df[cfg["x"]]
    if cfg.get("categorical", False):
        x = np.arange(len(df))          # 0, 1, 2, ... evenly spaced
    else:
        x = values.to_numpy(dtype=float)  # real numbers, e.g. 50, 100, ...
    labels = [str(v) for v in values]
    return x, labels


def plot_overview(df, cfg):
    """Line plots for one study. For now: only average SAR."""
    x, labels = get_x(df, cfg)
    fig, axs = plt.subplots(2,2,figsize=(12, 8), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.2, h_pad=0.2, wspace=0.08, hspace=0.08)
    ax = axs[0,0]
    for tissue in TISSUES:
        ax.plot(x, df[f"SAR_avg_{tissue}"], marker="o", label=tissue, color=TISSUE_COLOR[tissue])
        annotate_steps(ax, x, df[f"SAR_avg_{tissue}"], color=TISSUE_COLOR[tissue])
    ax.set_xticks(x, labels)
    ax.set_xlabel(cfg["xlabel"])
    ax.set_ylabel(r"Avg $SAR_{1g}$  $\left[\frac{W}{kg}\right]$")
    ax.legend()

    ax = axs[0,1]
    ax.plot(x, df["B1p"], marker="o")
    annotate_steps(ax, x, df["B1p"], color="C0")
    ax.set_xticks(x, labels)
    ax.set_xlabel(cfg["xlabel"])
    ax.set_ylabel(r"$B_{1p} \quad  [µT]$")


    ax = axs[1,0]
    for tissue in TISSUES:
        ax.plot(x, df[f"SAR_avg_{tissue}"]/df["B1p"]**2,
                marker="o", label=tissue, color=TISSUE_COLOR[tissue])
        annotate_steps(ax, x, df[f"SAR_avg_{tissue}"]/df["B1p"]**2,
                       color=TISSUE_COLOR[tissue])
    ax.set_xticks(x, labels)
    ax.set_xlabel(cfg["xlabel"])
    ax.set_ylabel(r"$\frac{Avg SAR_{1g}}{B_{1+}^2} \quad \left[\frac{W}{kg\cdot\mu T^2} \right]$", fontsize=14)
    ax.legend()

    ax = axs[1,1]
    ax.plot(x, df["Max_SAR"]/df["B1p"]**2, marker="o", color="C0")
    annotate_steps(ax, x, df["Max_SAR"]/df["B1p"]**2, color="C0")
    ax.set_xticks(x, labels)
    ax.set_xlabel(cfg["xlabel"])
    ax.set_ylabel(r"$\frac{Max SAR_{1g}}{B_{1+}^2} \quad \left[\frac{W}{kg\cdot\mu T^2} \right]$", fontsize=14)


    # fig.suptitle(cfg["title"])
    return fig


def plot_bars(df, cfg):
    """Bar chart: deviation of every run from the reference, in %."""
    ref = df.loc[cfg["reference"]]
    other = df.drop(index=cfg["reference"]).iloc[0]   # the run that is compared
    quantities = ["SAR_norm_CSF", "B1p", "SAR_norm_max"]

    deviation = [(other[q] / ref[q] - 1) * 100 for q in quantities]

    fig, ax = plt.subplots(figsize=(6, 4))
    bars = ax.bar([QUANTITY_NAMES.get(q, q) for q in quantities], deviation)
    ax.bar_label(bars, fmt="%+.2f %%")
    ax.bar_label(bars, fmt="%+.2f %%")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("Deviation from reference (%)")
    fig.suptitle(cfg["title"])
    fig.tight_layout()
    return fig


def plot_difference(ax, df, run, ref, limit=30, study=None):
    """Relative difference of `run` to `ref` in %, only where both have tissue."""
    y, z, grid = rvc.load_fld_plane(rvc.field_file(run))
    y_ref, z_ref, grid_ref = rvc.load_fld_plane(rvc.field_file(ref))

    # both maps must use exactly the same grid
    if grid.shape != grid_ref.shape or not np.allclose(y, y_ref) or not np.allclose(z, z_ref):
        print(f"Warning: {run} and {ref} were exported on different grids - skipping difference plot")
        ax.text(0.5, 0.5, "grid mismatch", ha="center", va="center", transform=ax.transAxes)
        ax.set_title(f"{label(run, study)} vs. {label(ref, study)}", fontsize=9)
        return None

    # normalise to B1+² of each run, as in the other plots
    grid = grid / df.loc[run, "B1p"] ** 2
    grid_ref = grid_ref / df.loc[ref, "B1p"] ** 2

    # only pixels with tissue in BOTH maps
    valid = (grid > 0) & (grid_ref > 0)
    diff = np.full(grid.shape, np.nan)
    diff[valid] = (grid[valid] - grid_ref[valid]) / grid_ref[valid] * 100

    im = ax.pcolormesh(y * 1000, z * 1000, diff, cmap="RdBu_r",
                       norm=TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit), shading="auto")
    ax.set_aspect("equal")
    ax.set_title(f"{label(run, study)} vs. {label(ref, study)}", fontsize=9)
    return im

def plot_maps(df, cfg, plotRefDif = True, study=None):
    maps = {}
    ax_iterator = 0
    if plotRefDif: ax_num = 3
    else: ax_num = 2
    for run in cfg["runs"]:
        path = rvc.field_file(run)
        if not path.exists:
            print(f"No field data for {run}, skipping plot!")
            continue
        y, z, grid = rvc.load_fld_plane(path)
        maps[run] = y, z, grid / df.loc[run, "B1p"] **2
    if not maps:
        return None

    ref = list(maps)[0]

    all_values = np.concatenate([g[np.isfinite(g)] for _, _, g in maps.values()])
    vmin, vmax = all_values[all_values > 0].min(), all_values.max()

    n = len(maps)
    y0, z0, _ = next(iter(maps.values()))  # coordinates of the first map
    aspect = (z0.max() - z0.min()) / (y0.max() - y0.min())  # height / width ≈ 1.56

    panel_w = 2.4  # width of one map in inches
    panel_h = panel_w * aspect
    fig, axs = plt.subplots(ax_num, n, figsize=(panel_w * n + 2, panel_h * ax_num + 1),
                            squeeze=False, layout="constrained", sharex=True, sharey=True)
    fig.get_layout_engine().set(wspace=0.00, hspace=0.00)

    im_diff = None
    runs = list(maps)  # run names in plotting order (only runs with a file)
    im_step = None
    for i, (run, (y,z,grid)) in enumerate (maps.items()):
        ax_iterator=0
        ax = axs[ax_iterator,i]
        im_abs = ax.pcolormesh(y*1000, z*1000, grid, norm=LogNorm(vmin=vmin, vmax=vmax),
                           shading="auto")
        ax.set_aspect("equal")
        ax.set_title(label(run, study))
        ax_iterator+=1
        if plotRefDif:
            ax = axs[ax_iterator,i]
            if run==ref: ax.axis("off")
            else:
                im = plot_difference(ax, df, run, ref, study=study)
                if im is not None:
                    im_diff = im
            ax_iterator+=1

        ax = axs[ax_iterator, i]
        if i == 0:
            ax.axis("off")  # the first run has no predecessor
        else:
            prev = runs[i - 1]
            im = plot_difference(ax, df, run, prev, study=study)
            if im is not None:
                im_step = im
    for ax in axs.flat:
        ax.label_outer()

    fig.colorbar(im_abs, ax=axs[0, :], label=r"Avg $SAR_{1g}$ / $B_{1+}^2$ [W/(kg·µT²)]", shrink=0.6)

    im_pct = im_diff if im_diff is not None else im_step
    if im_pct is not None:
        fig.colorbar(im_pct, ax=axs[1:, :], label="Deviation (%)", shrink=0.6)
    return fig



# which YAML value calls which function
PLOT_TYPES = {"overview": plot_overview, "bars": plot_bars}


def plot_data(save=False, show=False, doFigs=False):
    dfs, studies = rvc.create_plot_data()
    for name, df in dfs.items():
        cfg = studies[name]
        plot_func = PLOT_TYPES[cfg.get("plot", "overview")]
        fig = plot_func(df, cfg)
        if doFigs:
            fig_maps = plot_maps(df, cfg, plotRefDif=True, study=name)

            if save and fig_maps is not None:
                fig_maps.savefig(FIGURE_DIR / f"{name}_SAR_Fig.png", dpi=500, bbox_inches="tight")
        if save: fig.savefig(FIGURE_DIR / f"{name}.png", dpi=500, bbox_inches="tight")
    if show:
        plt.show()
        plt.close("all")

from matplotlib.colors import TwoSlopeNorm

if __name__ == "__main__":
    plot_data(save=False, show=True, doFigs=True)