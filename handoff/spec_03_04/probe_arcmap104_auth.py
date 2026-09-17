# -*- coding: utf-8 -*-
# ArcMap 10.4 authorization health check - pinpoint hang location.
# Proof file: C:/Users/Tong/AppData/Local/Temp/arcmap104_auth_probe.txt
from __future__ import print_function

import os
import subprocess
import sys

PY27 = r"C:\Python27\ArcGIS10.4\python.exe"
PROOF = os.path.join(os.environ["LOCALAPPDATA"], "Temp", "arcmap104_auth_probe.txt")
TIMEOUT = 20


def build_worker(proof_path):
    esc = proof_path.replace("\\", "\\\\")
    lines = [
        "# -*- coding: utf-8 -*-",
        "import os, sys",
        "p = '" + esc + "'",
        "def w(line):",
        "    with open(p, 'a') as f:",
        "        f.write(str(line) + '\\n')",
        "        f.flush()",
        "w('start')",
        "w('phase1: import arcpy')",
        "import arcpy",
        "w('phase2: import done')",
        "w('phase3: calling ProductInfo')",
        "pi = arcpy.ProductInfo()",
        "w('phase4: ProductInfo=' + str(pi))",
        "w('phase5: calling CheckProduct')",
        "cp = arcpy.CheckProduct('ArcInfo')",
        "w('phase6: CheckProduct=' + str(cp))",
        "w('phase7: calling CreateFeatureclass')",
        "wk = 'C:/Users/Tong/AppData/Local/Temp/arcmap104_probe_gdb'",
        "if not os.path.exists(wk):",
        "    os.makedirs(wk)",
        "arcpy.CreateFeatureclass_management(wk, 'probe.shp', 'POINT')",
        "w('phase8: CreateFeatureclass OK')",
        "w('DONE_ALL')",
    ]
    return "\n".join(lines) + "\n"


def run_phase(worker_code, timeout_s=20):
    tmp_dir = os.environ.get("TEMP", "/tmp")
    worker_path = os.path.join(tmp_dir, "arcmap104_phase_tmp.py")
    proof_tmp = os.path.join(tmp_dir, "arcmap104_phase_proof.txt")
    if os.path.exists(proof_tmp):
        os.remove(proof_tmp)
    with open(worker_path, "w", encoding="utf-8") as f:
        f.write(worker_code)
    try:
        result = subprocess.run(
            [PY27, worker_path],
            timeout=timeout_s,
            capture_output=True,
        )
        content = ""
        if os.path.exists(proof_tmp):
            with open(proof_tmp, encoding="utf-8") as f:
                content = f.read()
        return True, content.strip(), result.returncode
    except subprocess.TimeoutExpired:
        content = ""
        if os.path.exists(proof_tmp):
            with open(proof_tmp, encoding="utf-8") as f:
                content = f.read()
        return False, content.strip(), -1


def main():
    if not os.path.exists(PY27):
        print("[FATAL] Not found: {}".format(PY27))
        return 2

    if os.path.exists(PROOF):
        os.remove(PROOF)

    worker_code = build_worker(PROOF)

    print("=" * 60)
    print("ArcMap 10.4 Authorization Health Check (detailed)")
    print("Python:  {}".format(PY27))
    print("Proof:   {}".format(PROOF))
    print("Timeout: {}s".format(TIMEOUT))
    print("=" * 60)

    print("")
    print("[Running full flow...]")
    ok, content, code = run_phase(worker_code, timeout_s=TIMEOUT)

    print("")
    print("--- proof output ---")
    print(content if content else "(empty)")
    print("---")

    lines = content.split("\n") if content else []
    last_line = lines[-1] if lines else "none"

    if "DONE_ALL" in content:
        print("[PASS] All phases passed - ArcGIS 10.4 GP engine is healthy!")
        return 0

    phase_map = [
        ("phase8", "after CreateFeatureclass"),
        ("phase7", "CreateFeatureclass call"),
        ("phase6", "after CheckProduct returned"),
        ("phase5", "CheckProduct call"),
        ("phase4", "after ProductInfo returned"),
        ("phase3", "calling ProductInfo"),
        ("phase2", "after import arcpy"),
        ("phase1", "during import arcpy"),
    ]
    hung_at = "unknown"
    for ph, desc in phase_map:
        if ph in last_line:
            hung_at = "{} ({})".format(ph, desc)
            break

    print("[HUNG] Last proof line: {}".format(hung_at))
    if not ok:
        print("[TIMEOUT] Full flow timed out -- license subsystem likely broken on this machine.")
    else:
        print("[STOPPED] No timeout but stopped early -- check proof above.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
