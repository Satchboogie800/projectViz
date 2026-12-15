"""Open an AEDT project + design, and close AEDT again afterwards."""
from contextlib import contextmanager
from pathlib import Path

from ansys.aedt.core import Desktop, Hfss  # older PyAEDT: from pyaedt import Desktop, Hfss

from projectviz.config import AEDT_VERSIONfrom projectviz.hfss.session import open_design
from projectviz.hfss.results import read_table




@contextmanager
def open_design(aedt_path, design, non_graphical=True):
    """Start AEDT, open `design` in the project `aedt_path` and hand it over as `hfss`.

        with open_design(ANSYS_DIR / "my_project.aedt", "lhs_base1") as hfss:
            hfss["cs_xOff"] = "10mm"
            ...

    At the end of the with block AEDT is closed, also after an error.
    Unsaved changes are lost: call hfss.save_project() inside the block if needed.
    """
    aedt_path = Path(aedt_path)
    if not aedt_path.is_file():
        raise FileNotFoundError(aedt_path)
    if aedt_path.with_name(aedt_path.name + ".lock").exists():
        raise RuntimeError(f"{aedt_path.name} is locked (still open in another AEDT window?)")

    desktop = Desktop(version=AEDT_VERSION, non_graphical=non_graphical, new_desktop=True)
    try:
        desktop.odesktop.OpenProject(str(aedt_path.resolve()))
        designs = desktop.design_list(aedt_path.stem)
        if design not in designs:   # otherwise Hfss() would silently create a new, empty design
            raise RuntimeError(f"design {design!r} not in {aedt_path.name} (designs: {designs})")
        yield Hfss(project=aedt_path.stem, design=design, version=AEDT_VERSION, new_desktop=False)
    finally:
        desktop.release_desktop(close_projects=True, close_on_exit=True)
