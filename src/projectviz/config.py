"""Paths and settings shared by all scripts.

Repo paths work on every machine. AEDT paths are those of the institute PC,
because all HFSS scripts run there.
"""
import os
from pathlib import Path

# ---------------------------------------------------------------- repo
PROJECT_ROOT = Path(__file__).resolve().parents[2]   # src/projectviz/config.py -> repo
DATA_DIR = PROJECT_ROOT / "data"
FIGURE_DIR = PROJECT_ROOT / "figures"

# ---------------------------------------------------------------- AEDT (institute PC)
ANSYS_DIR = Path(r"C:\Users\teds\Documents\ProjectData\AnsysFiles\AnsysSource")
AEDT_VERSION = os.environ.get("AEDT_VERSION", "2023.2")   # cluster: set by submit_lhs.sh
FREQ = "64MHz"
NETWORK_CATEGORY = "Modal Solution Data"   # "Terminal Solution Data" for terminal designs
