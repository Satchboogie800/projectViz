"""One naming scheme for all quantities:  <quantity>_<region>, lowercase.

quantities
    b1p, b1m     |B1+|, |B1-|                    T   (load.load_csv converts the verification µT)
    sar_avg      mass-averaged SAR in a region   W/kg
    sar_vavg     volume-averaged SAR             W/kg  (verification data only)
    pssar1g      peak spatial-average SAR, 1 g   W/kg
regions
    center       coil centre point
    head         whole head model
    gm, wm, ...  tissue codes from TISSUES below
derived
    <column>_per_b1c    divided by b1p_center²
    <column>_per_b1wm   divided by b1p_wm²

Every CSV is loaded in its own format and then renamed with standardize(df, source).
"""

# tissue code -> object (list) name in the HFSS model
TISSUES = {
    "head": "headList",
    "gm": "Brain_Grey_Matter",
    "wm": "Brain_White_Matter",
    "cerebellum": "Cerebellum",
    "csf": "csfList",
    "eye": "eyeList",
    "skin": "Skin_Shell",
    "fat": "Fat_Shell",
    "bone": "boneCorticalList",
    "cartilage": "cartilageList",
    "blood": "bloodList",
    "tongue": "Tongue",
    "tooth": "toothList",
    "trachea": "Trachea_Sinus",
    "spinal": "Spinal_Cord_Cauda_Equina",
    "lung": "Lungs",
    "body": "Average_Body_Shell_Small",
}

# tissue code -> (name in the dielectric factors $a_<name> / $b_<name>, HFSS material name)
# (air has factors $a_air / $b_air too, but no tissue region; the head is all tissues together)
TISSUE_MATERIALS = {
    "gm": ("brainGreyMatter", "brainGreyMatter"),
    "wm": ("brainWhiteMatter", "brainWhiteMatter"),
    "cerebellum": ("cerebellum", "cerebellum"),
    "csf": ("csf", "cerebrospinalFluid"),
    "eye": ("eye", "eyeVitrousHumor"),
    "skin": ("skin", "skin"),
    "fat": ("fat", "fatAverageInfiltrated"),
    "bone": ("boneCortical", "boneCortical"),
    "cartilage": ("cartilage", "cartilage"),
    "blood": ("blood", "blood"),
    "tongue": ("tongue", "tongue"),
    "tooth": ("tooth", "tooth"),
    "spinal": ("nerve", "nerve"),
    "lung": ("lung", "lungInflated"),
    "body": ("bodyAverage", "bodyAverage"),
}

# ---------------------------------------------------------------- source formats -> new names
# HFSS: named calculator expressions in the AEDT project (run_one.py, extract.py)
RENAME_HFSS = {"b1p_center": "b1p_center", "b1m_center": "b1m_center", "b1p_avg_WM": "b1p_wm"}
for _code, _obj in TISSUES.items():
    RENAME_HFSS[f"psSAR_{_obj}"] = f"pssar1g_{_code}"
    RENAME_HFSS[f"avgSAR_{_obj}"] = f"sar_avg_{_code}"
HFSS_EXPRESSIONS = list(RENAME_HFSS)   # what the HFSS scripts read from AEDT
# S/Z parameters, written exactly as in an HFSS report (keep their names)
NETWORK_EXPRESSIONS = ["re(S(1,1))", "im(S(1,1))", "re(S(2,1))", "im(S(2,1))", "re(S(1,2))",
                       "im(S(1,2))", "re(S(2,2))", "im(S(2,2))", "re(Z(1,1))", "im(Z(1,1))",
                       "re(Z(2,2))", "im(Z(2,2))", "dB(S(1,1))", "dB(S(2,1))"]

# bachelor thesis sweeps (data/parametric_csv_ba)
_BA_REGIONS = {"GM": "gm", "WM": "wm", "Eye": "eye", "CSF": "csf", "Skin": "skin", "All": "head"}
RENAME_BACHELOR = {"b1p_avg_WM": "b1p_wm"}
for _old, _new in _BA_REGIONS.items():
    RENAME_BACHELOR[f"avgSAR_{_old}"] = f"sar_avg_{_new}"
    RENAME_BACHELOR[f"maxSAR_{_old}"] = f"pssar1g_{_new}"

# verification study (data/raw/vhp_validation_values.csv); SAR_x is ∫SAR dV, B1 in µT
RENAME_VALIDATION = {"B1p": "b1p_center", "B1m": "b1m_center", "Max_SAR": "pssar1g_head",
                     "Tetras_GM": "tetras_gm", "Tetras_Total": "tetras_total"}
for _old in ("CSF", "GM", "Eye"):
    RENAME_VALIDATION[f"SAR_{_old}"] = f"sar_vint_{_old.lower()}"
    RENAME_VALIDATION[f"Volume_{_old}"] = f"volume_{_old.lower()}"

RENAME = {"hfss": RENAME_HFSS, "bachelor": RENAME_BACHELOR, "validation": RENAME_VALIDATION}


def standardize(df, source):
    """Rename the columns of a table loaded from `source` ("hfss", "bachelor", "validation")."""
    return df.rename(columns=RENAME[source])
