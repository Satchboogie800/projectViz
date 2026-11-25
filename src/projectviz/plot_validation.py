import numpy as np
import matplotlib.pyplot as plt
from helpers.data import read_validation_csv as rvc

TISSUES = ["GM", "Eye", "CSF"]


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
    fig, ax = plt.subplots(figsize=(6, 4))

    for tissue in TISSUES:
        ax.plot(x, df[f"SAR_avg_{tissue}"], marker="o", label=tissue)

    ax.set_xticks(x, labels)
    ax.set_xlabel(cfg["xlabel"])
    ax.set_ylabel("Avg SAR (W/kg)")
    ax.legend()
    fig.suptitle(cfg["title"])
    fig.tight_layout()
    return fig


def plot_bars(df, cfg):
    """Bar chart: deviation of every run from the reference, in %."""
    ref = df.loc[cfg["reference"]]
    other = df.drop(index=cfg["reference"]).iloc[0]   # the run that is compared
    quantities = ["SAR_norm_CSF", "B1p", "SAR_norm_max"]

    deviation = [(other[q] / ref[q] - 1) * 100 for q in quantities]

    fig, ax = plt.subplots(figsize=(6, 4))
    bars = ax.bar(quantities, deviation)
    ax.bar_label(bars, fmt="%+.2f %%")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("Deviation from reference (%)")
    fig.suptitle(cfg["title"])
    fig.tight_layout()
    return fig


# which YAML value calls which function
PLOT_TYPES = {"overview": plot_overview, "bars": plot_bars}


def plot_data():
    dfs, studies = rvc.create_plot_data()
    for name, df in dfs.items():
        cfg = studies[name]
        plot_func = PLOT_TYPES[cfg.get("plot", "overview")]
        plot_func(df, cfg)
    plt.show()


if __name__ == "__main__":
    plot_data()
