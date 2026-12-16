"""Dielectric sensitivity: which permittivity (ε, $a_*) and conductivity (σ, $b_*) changes
matter for the SAR in which tissue?

Data: one-at-a-time study, every factor ×1.3 once (data/vhp_lhs_datacollection/lhs_base_rows.csv,
works with a partial file too).
- effect_matrix: % change of the SAR per changed factor (rows) and tissue (columns)
    raw  = fixed input power (includes changed coupling / B1)
    b1wm = SAR / B1+²(WM): same B1+ in the brain -> only redistribution
  For σ of a tissue, its own avg SAR is divided by 1.3 first (SAR = σ|E|²/2ρ): only the field effect.
- summary: one row per factor, all in % (whole-head avg SAR and psSAR: see the "head" columns)
    all        how much the tissues change: power-weighted mean |Δ_tissue| over ALL tissues
               (normalized; weights = absorbed power per tissue = avg SAR × mass)
    shift      how UNEVENLY all tissues change: power-weighted mean |Δ_tissue − mean Δ| (0 = all alike)
    others     like all, without the varied tissue itself (only the effect on the other tissues)
    shift_others  like shift, without the varied tissue (redistribution among the other tissues)
    peak/avg   change of psSAR 1g / avg SAR (whole head): is the hotspot more or less pronounced?
    b1wm       change of B1+ in the WM at fixed input power: how much the coil load changes
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap, TwoSlopeNorm

from projectviz.config import DATA_DIR
from projectviz.datasets.load import add_per_b1, load_csv
from projectviz.datasets.quantities import TISSUE_MATERIALS, TISSUES
from projectviz.hfss.extract import label_changed

ROWS_CSV = DATA_DIR / "vhp_lhs_datacollection" / "lhs_base_rows.csv"
MASSES_CSV = DATA_DIR / "tissue_masses.csv"     # from hfss/masses.py
FACTOR = 1.3                                    # every factor was changed from 1 to this value
SKIP_TISSUES = ["trachea"]                      # air (σ = 0): SAR is zero
FACTOR_TISSUE = {name: tissue for tissue, (name, _) in TISSUE_MATERIALS.items()}


def own_tissue(factor):
    """'$b_brainGreyMatter' -> 'gm'; None for factors without a tissue (air)."""
    return FACTOR_TISSUE.get(factor[3:])


def load_study(path=ROWS_CSV):
    """Rows in the common naming, with SAR/B1² columns, indexed by "changed" (baseline first)."""
    df = add_per_b1(load_csv(path, "hfss"))
    factors = [c for c in df.columns if c.startswith(("$a_", "$b_"))]
    return label_changed(df, factors).set_index("changed")


def effect_matrix(df, norm=None, quantity="sar_avg"):
    """% change of <quantity>_<tissue> against the baseline. Rows: changed factor, columns: tissue.
    norm: None (raw) or "b1wm" / "b1c" (normalized to that B1+²).
    quantity: "sar_avg" (tissue average) or "pssar1g" (peak 1 g; its cube also covers neighbouring
    tissue, so the σ correction of the own tissue is only applied to sar_avg)."""
    tissues = [t for t in TISSUES if t not in SKIP_TISSUES]
    suffix = f"_per_{norm}" if norm else ""
    values = df[[f"{quantity}_{t}{suffix}" for t in tissues]].copy()
    values.columns = tissues
    for factor in values.index:                    # σ diagonal: remove the direct factor 1.3
        tissue = own_tissue(factor)
        if quantity == "sar_avg" and factor.startswith("$b_") and tissue in values.columns:
            values.loc[factor, tissue] /= FACTOR
    effect = (values / values.loc["baseline"] - 1) * 100
    return effect.drop(index="baseline")


def power_weights(df, masses_csv=None):
    """Absorbed power per tissue in the baseline (avg SAR × mass). Equal weights without a mass file."""
    masses_csv = masses_csv or MASSES_CSV
    tissues = [t for t in TISSUES if t not in SKIP_TISSUES + ["head"]]
    if not masses_csv.exists():
        print(f"no {masses_csv.name} (run hfss/masses.py once): tissues weighted equally")
        return pd.Series(1.0, index=tissues)
    mass = pd.read_csv(masses_csv).set_index("tissue")["mass_kg"]
    sar = df.loc["baseline", [f"sar_avg_{t}" for t in tissues]].set_axis(tissues)
    return sar * mass[tissues]


def weighted_change(change, power):
    """Power-weighted mean |change| and mean deviation from the (signed) mean change, both in %."""
    w = power / power.sum()
    mean = (w * change).sum()
    return (w * change.abs()).sum(), (w * (change - mean).abs()).sum()


def summary(df, norm="b1wm"):
    """all, shift, others, shift_others, peak/avg and b1wm per factor (in %), sorted by all."""
    normed = effect_matrix(df, norm=norm)
    power = power_weights(df)
    peak_avg = df["pssar1g_head"] / df["sar_avg_head"]       # same raw or normalized (B1² cancels)
    peak_avg = (peak_avg / peak_avg["baseline"] - 1) * 100
    b1wm = (df["b1p_wm"] / df.loc["baseline", "b1p_wm"] - 1) * 100
    rows = {}
    for factor in normed.index:
        tissues = list(power.index)
        others = [t for t in tissues if t != own_tissue(factor)]
        all_tissues, shift = weighted_change(normed.loc[factor, tissues], power[tissues])
        other_tissues, shift_others = weighted_change(normed.loc[factor, others], power[others])
        rows[factor] = {"all": all_tissues, "shift": shift,
                        "others": other_tissues, "shift_others": shift_others,
                        "peak/avg": peak_avg[factor], "b1wm": b1wm[factor]}
    return pd.DataFrame(rows).T.sort_values("all", ascending=False)


def coupling(df):
    """% change of B1+ and |S11| per factor: how much the load / coupling changes."""
    s11 = np.hypot(df["re(S(1,1))"], df["im(S(1,1))"])
    table = pd.DataFrame({"b1p_center": df["b1p_center"], "b1p_wm": df["b1p_wm"], "abs_s11": s11})
    return ((table / table.loc["baseline"] - 1) * 100).drop(index="baseline")


def plot_effects(effect, title, limit=None, hide_own=True, summary_table=None):
    """Heatmap factor × tissue, values in %, red = SAR up, blue = SAR down.
    hide_own: colour the changed factor's own tissue light green (trivial effect), so the colour scale
    shows the effects on the other tissues. Its value is still written in the cell.
    summary_table: output of summary(); its values are written to the right of each row."""
    shown = effect.copy()                               # colours; effect itself keeps all numbers
    if hide_own:
        for factor in shown.index:
            if own_tissue(factor) in shown.columns:
                shown.loc[factor, own_tissue(factor)] = np.nan
    limit = limit or max(np.nanmax(np.abs(shown.values)), 1e-3)
    cmap = ListedColormap(plt.get_cmap("RdBu_r")(np.linspace(0.15, 0.85, 256)))   # lighter ends: black text stays readable
    cmap.set_bad("#b7e4a8")                             # varied tissue: light green (not in RdBu)
    n_rows, n_cols = effect.shape
    if summary_table is None:
        fig, ax = plt.subplots(figsize=(1.5 + 0.6 * n_cols, 2.5 + 0.35 * n_rows), layout="constrained")
    else:                                               # second, narrow panel for the summary
        fig, (ax, ax_sum) = plt.subplots(1, 2, sharey=True, figsize=(4 + 0.6 * n_cols, 2.5 + 0.35 * n_rows),
                                         width_ratios=[n_cols, 6], layout="constrained")
    im = ax.imshow(shown, cmap=cmap, norm=TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit), aspect="auto")
    ax.set_xticks(range(n_cols), effect.columns, rotation=45, ha="right")
    ax.set_yticks(range(n_rows), effect.index)
    for (i, j), v in np.ndenumerate(effect.values):
        if abs(v) >= 0.05:
            ax.text(j, i, f"{v:+.1f}", ha="center", va="center", fontsize=7)
    if summary_table is not None:
        cols = ["all", "shift", "others", "shift_others", "peak/avg", "b1wm"]
        values = summary_table.loc[effect.index, cols]
        ax_sum.imshow(np.zeros(values.shape), cmap="Greys", vmin=0, vmax=1, aspect="auto")   # empty grid
        for (i, j), v in np.ndenumerate(values.values):
            ax_sum.text(j, i, f"{v:+.1f}" if cols[j] in ("peak/avg", "b1wm") else f"{v:.1f}", ha="center",
                        va="center", fontsize=7)
        ax_sum.set_xticks(range(len(cols)), cols, rotation=45, ha="right")
        ax_sum.tick_params(left=False)
    fig.colorbar(im, ax=fig.axes, label="SAR change (%)", fraction=0.02)
    ax.set_title(title)
    return fig


if __name__ == "__main__":
    df = load_study()
    table = summary(df)
    print(f"{len(df) - 1} factors so far\n")
    print("coupling (%):\n", coupling(df).round(2), "\n")
    print("summary (%), sorted by all:\n", table.round(2).to_string(), "\n")

    #plot_effects(effect_matrix(df), "avg SAR change, fixed input power (%)")
    plot_effects(effect_matrix(df, norm="b1wm"), "avg SAR / B1+²(WM) change (%)",
                 summary_table=table)
    #plot_effects(effect_matrix(df, quantity="pssar1g"),
    #             "psSAR 1g fixed input power (%)")
    plot_effects(effect_matrix(df, norm="b1wm", quantity="pssar1g"),
                 "psSAR 1g / B1+²(WM) change (%)", summary_table=table)
    plt.show()
