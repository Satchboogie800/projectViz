"""Plots for the verification study (finished): cut plane, ΔS convergence, solver, mesh.

Which runs belong to which study, and how it is plotted, is defined in data/studies.yaml.
"""
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm, TwoSlopeNorm

from projectviz.config import FIGURE_DIR
from projectviz.plotting import annotate_steps
from projectviz.studies import validation_data as vdata

plt.rcParams["figure.dpi"] = 300

TISSUES = {"gm": "GM", "eye": "Eye", "csf": "CSF"}     # code -> label in plots
TISSUE_COLOR = {"gm": "C0", "eye": "C1", "csf": "C2"}

# run name -> label in plots; STUDY_DISPLAY_NAMES overrides it within one study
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
    "S_convergence": {"Z_off_200": "ΔS = 0.03"},
    "solver": {"S_con_002": "Direct solver"},
    "mesh_operations": {"Iter_test": "None"},
}
QUANTITY_NAMES = {
    "sar_vavg_csf_per_b1c": r"Avg SAR$_{1g}$ / $B_{1+}^2$ (CSF)",
    "b1p_center": r"$|B_{1+}|$",
    "pssar1g_head_per_b1c": r"Max SAR$_{1g}$ / $B_{1+}^2$",
}
SAR_PER_B1_LABEL = r"\left[\frac{W}{kg\cdot\mu T^2} \right]"


def label(name, study=None):
    """Plot label of a run, with the study-specific name if there is one."""
    return STUDY_DISPLAY_NAMES.get(study, {}).get(name, DISPLAY_NAMES.get(name, name))


def get_x(df, cfg):
    """x positions and tick labels for a study."""
    values = df[cfg["x"]]
    if cfg.get("categorical", False):
        x = np.arange(len(df))              # 0, 1, 2, ... evenly spaced
    else:
        x = values.to_numpy(dtype=float)    # real numbers, e.g. 50, 100, ...
    return x, [str(v) for v in values]


def plot_with_steps(ax, x, y, color="C0", label=None):
    """Line with markers + the % change between neighbouring points."""
    ax.plot(x, y, marker="o", color=color, label=label)
    annotate_steps(ax, x, y, color=color)


# ---------------------------------------------------------------- line and bar plots
def plot_overview(df, cfg):
    """2×2 line plots for one study: SAR, B1+, SAR/B1+² per tissue, max SAR/B1+²."""
    x, labels = get_x(df, cfg)
    fig, axs = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.2, h_pad=0.2, wspace=0.08, hspace=0.08)
    (ax_sar, ax_b1), (ax_norm, ax_max) = axs

    for tissue, name in TISSUES.items():
        plot_with_steps(ax_sar, x, df[f"sar_vavg_{tissue}"], TISSUE_COLOR[tissue], name)
        plot_with_steps(ax_norm, x, df[f"sar_vavg_{tissue}_per_b1c"], TISSUE_COLOR[tissue], name)
    plot_with_steps(ax_b1, x, df["b1p_center"] * 1e6)           # plot in µT
    plot_with_steps(ax_max, x, df["pssar1g_head_per_b1c"])

    ax_sar.set_ylabel(r"Avg $SAR_{1g}$  $\left[\frac{W}{kg}\right]$")
    ax_b1.set_ylabel(r"$B_{1p} \quad  [µT]$")
    ax_norm.set_ylabel(r"$\frac{Avg SAR_{1g}}{B_{1+}^2} \quad " + SAR_PER_B1_LABEL + "$", fontsize=14)
    ax_max.set_ylabel(r"$\frac{Max SAR_{1g}}{B_{1+}^2} \quad " + SAR_PER_B1_LABEL + "$", fontsize=14)
    for ax in axs.flat:
        ax.set_xticks(x, labels)
        ax.set_xlabel(cfg["xlabel"])
    ax_sar.legend()
    ax_norm.legend()
    return fig


def plot_bars(df, cfg):
    """Bar chart: deviation of the compared run from the reference, in %."""
    ref = df.loc[cfg["reference"]]
    other = df.drop(index=cfg["reference"]).iloc[0]   # the run that is compared
    quantities = ["sar_vavg_csf_per_b1c", "b1p_center", "pssar1g_head_per_b1c"]
    deviation = [(other[q] / ref[q] - 1) * 100 for q in quantities]

    fig, ax = plt.subplots(figsize=(6, 4))
    bars = ax.bar([QUANTITY_NAMES.get(q, q) for q in quantities], deviation)
    ax.bar_label(bars, fmt="%+.2f %%")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("Deviation from reference (%)")
    fig.suptitle(cfg["title"])
    fig.tight_layout()
    return fig


# which YAML value ("plot:") calls which function
PLOT_TYPES = {"overview": plot_overview, "bars": plot_bars}


# ---------------------------------------------------------------- SAR maps
def load_map(df, run):
    """SAR map of one run, normalized to its B1+² (W/(kg·µT²)). None if there is no field file."""
    path = vdata.field_file(run)
    if not path.exists():
        print(f"No field data for {run}, skipping it")
        return None
    y, z, grid = vdata.load_fld_plane(path)
    return y, z, grid / (df.loc[run, "b1p_center"] * 1e6) ** 2


def plot_difference(ax, run_map, ref_map, title, limit=30):
    """Relative difference of one map to a reference map in %, only where both have tissue."""
    y, z, grid = run_map
    y_ref, z_ref, grid_ref = ref_map
    ax.set_title(title, fontsize=9)
    if grid.shape != grid_ref.shape or not np.allclose(y, y_ref) or not np.allclose(z, z_ref):
        print(f"Warning: {title}: maps on different grids - skipping difference plot")
        ax.text(0.5, 0.5, "grid mismatch", ha="center", va="center", transform=ax.transAxes)
        return None

    valid = (grid > 0) & (grid_ref > 0)       # only pixels with tissue in BOTH maps
    diff = np.full(grid.shape, np.nan)
    diff[valid] = (grid[valid] - grid_ref[valid]) / grid_ref[valid] * 100
    ax.set_aspect("equal")
    return ax.pcolormesh(y * 1000, z * 1000, diff, cmap="RdBu_r",
                         norm=TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit), shading="auto")


def plot_maps(df, cfg, study=None, diff_to_ref=True):
    """One column per run. Rows: SAR/B1+² map, (difference to the first run), difference to the previous run."""
    maps = {run: m for run in cfg["runs"] if (m := load_map(df, run)) is not None}
    if not maps:
        return None
    runs = list(maps)
    ref = runs[0]

    values = np.concatenate([g[np.isfinite(g)] for _, _, g in maps.values()])
    norm = LogNorm(vmin=values[values > 0].min(), vmax=values.max())   # same colour scale for all maps

    y0, z0, _ = maps[ref]
    panel_w = 2.4                                               # width of one map in inches
    panel_h = panel_w * (z0.max() - z0.min()) / (y0.max() - y0.min())
    n_rows = 3 if diff_to_ref else 2
    fig, axs = plt.subplots(n_rows, len(runs), figsize=(panel_w * len(runs) + 2, panel_h * n_rows + 1),
                            squeeze=False, layout="constrained", sharex=True, sharey=True)
    fig.get_layout_engine().set(wspace=0.00, hspace=0.00)

    im_pct = None                           # any difference plot, for the shared % colour bar
    for i, run in enumerate(runs):
        y, z, grid = maps[run]
        col = axs[:, i]
        im_abs = col[0].pcolormesh(y * 1000, z * 1000, grid, norm=norm, shading="auto")
        col[0].set_aspect("equal")
        col[0].set_title(label(run, study))

        if diff_to_ref:                     # row 2: difference to the first run
            if run == ref:
                col[1].axis("off")
            else:
                im = plot_difference(col[1], maps[run], maps[ref],
                                     f"{label(run, study)} vs. {label(ref, study)}")
                im_pct = im if im is not None else im_pct
        if i == 0:                          # last row: difference to the previous run
            col[-1].axis("off")
        else:
            prev = runs[i - 1]
            im = plot_difference(col[-1], maps[run], maps[prev],
                                 f"{label(run, study)} vs. {label(prev, study)}")
            im_pct = im if im is not None else im_pct

    for ax in axs.flat:
        ax.label_outer()
    fig.colorbar(im_abs, ax=axs[0, :], label=r"Avg $SAR_{1g}$ / $B_{1+}^2$ [W/(kg·µT²)]", shrink=0.6)
    if im_pct is not None:
        fig.colorbar(im_pct, ax=axs[1:, :], label="Deviation (%)", shrink=0.6)
    return fig


# ---------------------------------------------------------------- main
def plot_data(save=False, show=False, with_maps=False):
    """All plots of all studies in studies.yaml; save=True writes them to FIGURE_DIR."""
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    tables, studies = vdata.create_plot_data()
    for name, df in tables.items():
        cfg = studies[name]
        fig = PLOT_TYPES[cfg.get("plot", "overview")](df, cfg)
        if save:
            fig.savefig(FIGURE_DIR / f"{name}.png", dpi=500, bbox_inches="tight")
        if with_maps:
            fig_maps = plot_maps(df, cfg, study=name)
            if save and fig_maps is not None:
                fig_maps.savefig(FIGURE_DIR / f"{name}_SAR_Fig.png", dpi=500, bbox_inches="tight")
    if show:
        plt.show()
        plt.close("all")


if __name__ == "__main__":
    plot_data(save=False, show=True, with_maps=True)
