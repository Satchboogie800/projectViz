

from ansys.aedt.core import Hfss

PROJECT = r"C:\Users\teds\Documents\ProjectData\AnsysFiles\AnsysSource\vhp_lhs_datacollection.aedt"
DESIGN = "lhs_base"
VERSION = "2023.2"
TISSUES = ["headList", "Trachea_Sinus", "bloodList", "Average_Body_Shell_Small", "boneCorticalList",
           "Brain_Grey_Matter", "Brain_White_Matter", "cartilageList", "Cerebellum", "csfList", "eyeList",
           "Fat_Shell", "Lungs", "Spinal_Cord_Cauda_Equina", "Skin_Shell", "Tongue", "toothList"]


# one function per expression: put the calculator stack for one tissue on fr
# (exact commands: Tools > Record Script, build it once by hand, copy the lines)
def psSAR(fr, tissue):
    fr.EnterQty("AverageSAR")
    fr.EnterVol(tissue)
    fr.CalcOp("Maximum")

def avgSAR(fr, tissue):
    fr.EnterQty("VolumeLossDensity")
    fr.EnterVol(tissue)
    fr.CalcOp("Integrate")
    fr.ClcMaterialValue("Mass Density")
    fr.EnterVol(tissue)
    fr.CalcOp("Integrate")
    fr.CalcOp("/")
EXPRESSIONS = {
    "psSAR": psSAR,
    "avgSAR": avgSAR,
}


def save_expression(fr, name):
    if fr.DoesNamedExpressionExists(name):   # re-running replaces it
        fr.DeleteNamedExpr(name)
    fr.AddNamedExpression(name, "Fields")


hfss = Hfss(project=PROJECT, design=DESIGN, version=VERSION, new_desktop=True)
try:
    fr = hfss.odesign.GetModule("FieldsReporter")
    created = []
    for tissue in TISSUES:
        for prefix, build in EXPRESSIONS.items():
            fr.CalcStack("clear")
            build(fr, tissue)
            save_expression(fr, f"{prefix}_{tissue}")
            created.append(f"{prefix}_{tissue}")
    hfss.save_project()
    print(created)
finally:
    hfss.release_desktop(close_projects=False, close_desktop=False)