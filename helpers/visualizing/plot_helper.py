
import numpy as np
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
