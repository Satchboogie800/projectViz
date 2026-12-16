"""Read solved results (named expressions + S/Z parameters) from an open design as a table.

    read_table(hfss, {"cs_xOff": "-26.9mm", "cs_yOff": "-1.9mm"})   -> one row  (this variation)
    read_table(hfss, {"$a_*": "All", "$b_*": "All"})               -> one row per solved variation

Columns: the variables, then the field expressions, then the network expressions,
all with their AEDT names (rename later with datasets.quantities.standardize).
"""
from fnmatch import fnmatchcase

import pandas as pd

from projectviz.config import FREQ, NETWORK_CATEGORY
from projectviz.datasets.quantities import HFSS_EXPRESSIONS, NETWORK_EXPRESSIONS


def read_table(hfss, variables, expressions=HFSS_EXPRESSIONS, network=NETWORK_EXPRESSIONS, setup=None):
    """variables: {name: value} for one value, {name: "All"} for every solved value.
    Names may be patterns like "$a_*" (all variables starting with "$a_").
    Variables that are not given stay at their nominal value ({} = the nominal variation).
    setup: e.g. "Setup1 : LastAdaptive"; None = first setup of the design."""
    variables = expand_patterns(hfss, variables)
    setup = setup or default_setup(hfss)
    table = read_category(hfss, setup, variables, expressions, "Fields")
    if network:
        net = read_category(hfss, setup, variables, network, NETWORK_CATEGORY)
        shared = [c for c in net.columns if c in table.columns]
        if shared:
            table = table.merge(net, on=shared, how="left")   # same variation -> same row
        else:                                                 # one variation only: side by side
            table = pd.concat([table, net], axis=1)
    return table


def read_category(hfss, setup, variables, expressions, category):
    """One get_solution_data call -> DataFrame with one row per variation."""
    sweep = {name: [value] for name, value in variables.items()}
    sweep["Freq"] = [FREQ]
    if category == "Fields":
        sweep["Phase"] = ["0deg"]          # field quantities need a phase, network data has none
    # first variable as primary sweep: otherwise AEDT may turn some variables into extra sweep axes
    # (they would then be missing from the variation dicts)
    data = hfss.post.get_solution_data(expressions=expressions, setup_sweep_name=setup,
                                       variations=sweep, report_category=category,
                                       primary_sweep_variable=next(iter(variables), "Freq"))
    if not data:
        raise RuntimeError(f"no {category} data (expression names, setup and variables correct? "
                           f"fields saved for every variation?)")

    data.primary_sweep = "Freq"                # one value per variation -> read along Freq
    first = data.variations[0]
    names = [n for n in variables if n in first or n.lstrip("$") in first]
    if len(names) < len(variables):
        print(f"      only one solved value, no column: {[n for n in variables if n not in names]}")
    rows = []
    for variation in data.variations:
        data.active_variation = variation
        row = {name: variation_value(variation, name) for name in names}
        for expr in expressions:
            row[expr] = real_values(data, expr)[0]   # one frequency -> one value
        rows.append(row)
    return pd.DataFrame(rows)


def expand_patterns(hfss, variables):
    """{"$a_*": "All"} -> {"$a_air": "All", "$a_blood": "All", ...}. Names without * ? [ stay as they are."""
    vm = hfss.variable_manager
    known = list(vm.project_variable_names) + list(vm.design_variable_names)
    result = {}
    for pattern, value in variables.items():
        if not any(c in pattern for c in "*?["):
            result[pattern] = value
            continue
        matches = [name for name in known if fnmatchcase(name, pattern)]
        if not matches:
            raise RuntimeError(f"no variable matches {pattern!r} (variables: {known})")
        for name in matches:
            result[name] = value
    return result


def default_setup(hfss):
    """First setup of the design, e.g. "Setup1 : LastAdaptive"."""
    if hfss.nominal_adaptive:
        return hfss.nominal_adaptive
    if hfss.setup_names:
        return f"{hfss.setup_names[0]} : LastAdaptive"
    raise RuntimeError("no setup found in design")


def variation_value(variation, name):
    """Value of a variable in one variation dict; project variables may appear without "$"."""
    for key in (name, name.lstrip("$")):
        if key in variation:
            return round(float(variation[key]), 9)   # rounded so fields and network rows match
    raise RuntimeError(f"variable {name!r} not in variation {variation} "
                       f"(probably a sweep axis of the report instead)")


def real_values(data, expr):
    """Real part of an expression over the primary sweep (old and new PyAEDT API)."""
    if hasattr(data, "data_real"):                       # pyaedt / older ansys-aedt-core
        return list(data.data_real(expr))
    _, values = data.get_expression_data(expression=expr, formula="real")  # newer ansys-aedt-core
    if values is None:
        raise RuntimeError(f"no data for expression {expr!r}")
    return list(values)
