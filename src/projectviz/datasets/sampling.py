import csv
import re
from pathlib import Path

import numpy as np
from scipy.stats import qmc
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse

from projectviz.config import DATA_DIR
from projectviz.datasets.quantities import TISSUE_MATERIALS


def _square_to_disk(u, v):
    """Shirley-Chiu concentric map: unit square -> unit disk, area-preserving.

    Uniform (and LHS-stratified) points in the square stay evenly spread in the disk,
    with less distortion than the simple polar map r = sqrt(u), phi = 2*pi*v.
    """
    a, b = 2 * u - 1, 2 * v - 1
    r = np.where(np.abs(a) > np.abs(b), a, b)
    safe_a = np.where(a == 0, 1, a)
    safe_b = np.where(b == 0, 1, b)
    phi = np.where(np.abs(a) > np.abs(b),
                   np.pi / 4 * (b / safe_a),
                   np.pi / 2 - np.pi / 4 * (a / safe_b))
    phi = np.where((a == 0) & (b == 0), 0, phi)
    return r * np.cos(phi), r * np.sin(phi)


def dielectric_ranges(lhs_eps, lhs_sigma, spread=0.2):
    """Factor ranges for the dielectric variables, split into LHS and random ("noise") ones.

    lhs_eps, lhs_sigma : tissue codes (keys of TISSUE_MATERIALS, e.g. ["body", "bone", "gm"])
                         whose permittivity ($a_) / conductivity ($b_) factor goes into the LHS
    spread             : 0.2 -> every factor in [0.8, 1.2]
    Returns (lhs, noise), both {"$a_bodyAverage": [0.8, 1.2], ...}.
    All other tissues go into noise; air is left out (stays at 1).
    """
    for code in [*lhs_eps, *lhs_sigma]:
        if code not in TISSUE_MATERIALS:
            raise ValueError(f"unknown tissue {code!r}, use one of {list(TISSUE_MATERIALS)}")
    rng = [1 - spread, 1 + spread]
    lhs, noise = {}, {}
    for code, (factor, _) in TISSUE_MATERIALS.items():
        (lhs if code in lhs_eps else noise)[f"$a_{factor}"] = rng
        (lhs if code in lhs_sigma else noise)[f"$b_{factor}"] = rng
    return lhs, noise


def make_lhs_setups(ranges, n_samples, csv_path, seed=42, decimals=None, units=None,
                    ellipse=None, centered=False, noise=None):
    """Create simulation setups by Latin Hypercube Sampling and save them as CSV.

    ranges    : {"cs_zOff": [-165, -15], "head_x": [-40, 30], ...}  -> variable: [min, max]
    n_samples : number of setups (rows)
    csv_path  : output file
    seed      : fixed seed -> the same call always gives the same setups (reproducible)
    decimals  : round values, e.g. 0 -> whole mm; {"cs_zOff": 0, "$a": 2} per variable
    units     : optional units for the CSV header, e.g. {"cs_zOff": "mm"} -> column "cs_zOff [mm]"
    ellipse   : pair of variable names, e.g. ("head_x", "head_y"): these two are sampled evenly
                inside the ellipse inscribed in their [min, max] box instead of the full rectangle
    centered  : True -> every point in the middle of its LHS bin (no points on edges)
    noise     : {"$a_blood": [0.8, 1.2], ...} -> extra variables drawn uniformly at random per setup,
                independent of the LHS (they are stored in the CSV and the results like all others)

    Returns the setups as a list of dicts: [{"setup": "setup1", "cs_zOff": -132.0, ...}, ...]
    """
    names = list(ranges)
    lo = np.array([ranges[k][0] for k in names], dtype=float)
    hi = np.array([ranges[k][1] for k in names], dtype=float)
    if np.any(hi <= lo):
        raise ValueError("every range needs min < max")

    # "random-cd" optimises the LHS for good coverage (avoids e.g. all points on the diagonal)
    sampler = qmc.LatinHypercube(d=len(names), optimization="random-cd", seed=seed,
                                 scramble=not centered)
    unit = sampler.random(n_samples)
    values = qmc.scale(unit, lo, hi)

    if ellipse is not None:
        i, j = names.index(ellipse[0]), names.index(ellipse[1])
        dx, dy = _square_to_disk(unit[:, i], unit[:, j])
        values[:, i] = (lo[i] + hi[i]) / 2 + (hi[i] - lo[i]) / 2 * dx
        values[:, j] = (lo[j] + hi[j]) / 2 + (hi[j] - lo[j]) / 2 * dy

    if noise:
        overlap = set(noise) & set(names)
        if overlap:
            raise ValueError(f"variables both in ranges and noise: {sorted(overlap)}")
        rng = np.random.default_rng(seed)
        random_values = np.column_stack([rng.uniform(lo_, hi_, n_samples) for lo_, hi_ in noise.values()])
        names += list(noise)
        values = np.column_stack([values, random_values])

    if decimals is not None:
        for j, name in enumerate(names):
            d = decimals.get(name) if isinstance(decimals, dict) else decimals
            if d is not None:
                values[:, j] = np.round(values[:, j], d)

    setups = [{"setup": f"setup{i + 1}", **{n: float(v) for n, v in zip(names, row)}}
              for i, row in enumerate(values)]

    units = units or {}
    header = ["setup"] + [f"{n} [{units[n]}]" if n in units else n for n in names]
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        for s in setups:
            writer.writerow([s["setup"], *(s[n] for n in names)])
    return setups

def read_setups(csv_path):
    """Read a setup CSV from make_lhs_setups. Returns (variables, setups).

    variables: [(name, unit), ...] from headers like "cs_zOff [mm]" -> ("cs_zOff", "mm")
    setups:    [{"setup": "setup1", "values": {"cs_zOff": "-28.3mm", ...}, "raw": {"cs_zOff": -28.3, ...}}, ...]
               values = with unit, for AEDT; raw = plain numbers, for the results table
    """
    with open(csv_path, newline="") as f:
        rows = list(csv.reader(f))
    header, body = rows[0], [r for r in rows[1:] if r]
    if header[0].strip().lower() != "setup":
        raise ValueError("first column of the setup CSV must be 'setup'")

    variables = []
    for col in header[1:]:
        m = re.fullmatch(r"\s*(.+?)\s*(?:\[(.*)\])?\s*", col)
        variables.append((m.group(1), (m.group(2) or "").strip()))

    setups = []
    for row in body:
        raw = {name: float(v) for (name, _), v in zip(variables, row[1:])}
        values = {name: f"{raw[name]:.10g}{unit}" for name, unit in variables}
        setups.append({"setup": row[0].strip(), "values": values, "raw": raw})
    return variables, setups


def plot_xy(setups, xr, yr, ellipse=True):
    """Scatter plot of the x/y offsets, optionally with the ellipse they were sampled in."""
    fig, ax = plt.subplots()
    ax.scatter([s["cs_xOff"] for s in setups], [s["cs_yOff"] for s in setups])
    if ellipse:
        ax.add_patch(Ellipse(xy=(sum(xr) / 2, sum(yr) / 2), width=xr[1] - xr[0], height=yr[1] - yr[0],
                             fill=False, edgecolor="gray"))
    ax.set_aspect("equal")
    ax.set_xlabel("X Off (mm)")
    ax.set_ylabel("Y Off (mm)")
    ax.grid()
    return fig


if __name__ == "__main__":
    XR, YR, ZR = [-40, 30], [-30, 40], [-165, -15]
    ELLIPSE = ("cs_xOff", "cs_yOff")             # None = sample x/y in the full rectangle
    LHS_EPS = ["body", "bone", "gm"]             # permittivity factors in the LHS
    LHS_SIGMA = ["body", "bone", "gm", "csf"]    # conductivity factors in the LHS
    SPREAD = 0.2                                 # all factors in [1 - SPREAD, 1 + SPREAD]

    lhs_factors, noise_factors = dielectric_ranges(LHS_EPS, LHS_SIGMA, SPREAD)
    setups = make_lhs_setups(
        {"cs_xOff": XR, "cs_yOff": YR, "cs_zOff": ZR, **lhs_factors},
        n_samples=1000,
        csv_path=DATA_DIR / "lhs_full.csv",
        units={"cs_xOff": "mm", "cs_yOff": "mm", "cs_zOff": "mm"},
        decimals={"cs_xOff": 2, "cs_yOff": 2, "cs_zOff": 2,
                  **{name: 4 for name in [*lhs_factors, *noise_factors]}},
        ellipse=ELLIPSE,
        noise=noise_factors,
        seed=2026,
    )
    print(f"{len(setups)} setups, LHS: {['cs_xOff', 'cs_yOff', 'cs_zOff', *lhs_factors]}")
    print(f"random: {list(noise_factors)}")
    plot_xy(setups, XR, YR, ellipse=ELLIPSE is not None)
    plt.show()
