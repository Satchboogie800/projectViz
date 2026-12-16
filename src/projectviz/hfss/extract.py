"""Read the results of already solved designs and save them as CSV (one file per design).

Works variation by variation and saves every row right away, so a crash only loses the
variation in progress. Run it again and it continues where it stopped.

Output per design, in <DATA_DIR>/<project name>/:
    <design>_rows.csv   one row per variation, appended while running (the safe copy)
    <design>.csv        the finished table, sorted; written when all variations are done.
                        Several swept variables (e.g. the dielectric one-at-a-time study) get a
                        column "changed": which variable differs from the baseline.
"""
import csv
import time
from datetime import datetime, timedelta
import traceback

import pandas as pd

from projectviz.config import ANSYS_DIR, DATA_DIR, NETWORK_CATEGORY
from projectviz.datasets.quantities import HFSS_EXPRESSIONS, NETWORK_EXPRESSIONS
from projectviz.hfss.results import default_setup, expand_patterns, read_category, read_table
from projectviz.hfss.session import open_design

#  settings
# .aedt file -> {design: swept variable(s)}
#   "$a"                  one swept variable
#   ["$a_*", "$b_*"]      several variables; patterns (* ? [..]) match all variables of that name
# Swept variables must be unitless (like the dielectric factors); positions with units -> run_one.py
PROJECTS = {
    ANSYS_DIR / "vhp_lhs_datacollection.aedt": {
        "lhs_base": ["$a_*", "$b_*"],
    },
}
EXPRESSIONS = HFSS_EXPRESSIONS   # field expressions to read (a shorter list = faster)
SETUP = None                     # e.g. "Setup1 : LastAdaptive"; None = first setup of the design
VARIATIONS_PER_SESSION = 5       # restart AEDT after this many variations (keeps its memory low)
NON_GRAPHICAL = True             # False = watch it work in a visible AEDT window
# -------------------------------------------------------------------------


def list_variations(aedt_path, design, patterns):
    """All solved variations with their network data. Fast: no field quantities are computed."""
    with open_design(aedt_path, design, NON_GRAPHICAL) as hfss:
        variables = expand_patterns(hfss, {p: "All" for p in patterns})
        setup = SETUP or default_setup(hfss)
        return read_category(hfss, setup, variables, NETWORK_EXPRESSIONS, NETWORK_CATEGORY)


def append_row(path, row):
    """Add one row to a CSV, with header if the file is new."""
    new = not path.exists()
    with open(path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row))
        if new:
            writer.writeheader()
        writer.writerow(row)


def label_changed(table, variables):
    """Add column "changed" (which variable differs from its most common value) and sort:
    baseline first, then one row per variable in definition order."""
    reference = table[variables].mode().iloc[0]          # most common value of each variable
    differs = table[variables] != reference
    table.insert(0, "changed", ["+".join(v for v in variables if row[v]) or "baseline"
                                for _, row in differs.iterrows()])
    # sort key: number of changed variables first, then the position of the changed variable
    sort_key = differs.sum(axis=1) * len(variables) + differs.values.argmax(axis=1)
    return table.iloc[sort_key.argsort(kind="stable")]


def extract_design(aedt_path, design, spec):
    patterns = [spec] if isinstance(spec, str) else spec
    out_dir = DATA_DIR / aedt_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_csv, out_csv = out_dir / f"{design}_rows.csv", out_dir / f"{design}.csv"

    # 1. which variations exist, and which are already saved
    variations = list_variations(aedt_path, design, patterns)
    variables = [c for c in variations.columns if c not in NETWORK_EXPRESSIONS]
    key = lambda values: tuple(round(float(v), 9) for v in values)
    done = set()
    if rows_csv.exists():
        done = {key(r) for r in pd.read_csv(rows_csv)[variables].itertuples(index=False)}
    todo = [v for _, v in variations.iterrows() if key(v[variables]) not in done]
    print(f"{design}: {len(variations)} variations, {len(done)} already saved, {len(todo)} to do")

    # 2. field quantities, one variation at a time, AEDT restarted every few variations
    durations = []                                       # seconds per variation, for the estimate
    for start in range(0, len(todo), VARIATIONS_PER_SESSION):
        with open_design(aedt_path, design, NON_GRAPHICAL) as hfss:
            for i, variation in enumerate(todo[start:start + VARIATIONS_PER_SESSION], start=start + 1):
                changed = [n for n in variables if variation[n] != 1] or ["baseline"]
                print(f"[{datetime.now():%H:%M}] {i}/{len(todo)} started: {changed}")
                t0 = time.perf_counter()
                values = {name: f"{variation[name]:g}" for name in variables}   # e.g. "1.3"
                fields = read_table(hfss, values, expressions=EXPRESSIONS, network=[], setup=SETUP)
                row = {**variation.to_dict(), **fields.iloc[0].drop(variables, errors="ignore").to_dict()}
                append_row(rows_csv, row)
                durations.append(time.perf_counter() - t0)
                left = sum(durations) / len(durations) * (len(todo) - i)
                print(f"[{datetime.now():%H:%M}] {i}/{len(todo)} saved after {durations[-1] / 60:.0f} min"
                      f" - about {left / 3600:.1f} h left, done ~{datetime.now() + timedelta(seconds=left):%a %H:%M}")

    # 3. finished table
    table = pd.read_csv(rows_csv)
    table = label_changed(table, variables) if len(variables) > 1 else table.sort_values(variables[0])
    table.to_csv(out_csv, index=False)
    print(f"OK    {aedt_path.stem} / {design}: {len(table)} variations -> {out_csv}")


if __name__ == "__main__":
    for aedt_path, designs in PROJECTS.items():
        for design, spec in designs.items():
            try:
                extract_design(aedt_path, design, spec)
            except Exception as err:  # keep going if one design fails
                traceback.print_exc()
                print(f"FAIL  {aedt_path.stem} / {design} ({err}) - run again to continue")
