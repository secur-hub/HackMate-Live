#!/usr/bin/env python3
"""Cosa propongono la live e HackMate per il PC fisso i7-6700K + HD 530 + RX 580/570 (A30).

Uso:  HACKMATE_SRC=/percorso/hackmate/src python3 prova_pc.py [scheda] [--senza-igpu] [--plist CARTELLA]

Passi: finto PC (pc_6700k.py) → hwprobe.collect → reconcile con il profilo di HackMate →
controlli → versione di macOS consigliata → kext attesi; poi, se i sorgenti di HackMate ci sono,
``config_gen.generate`` per ogni versione che HackMate offre (e, per confronto, per 15 e 26 come
se le offrisse) e un riassunto del config.plist (SMBIOS, DeviceProperties, boot-args, kext).
Non scarica niente e non scrive file di Apple: il config.plist è solo testo generato da HackMate.
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pc_6700k  # noqa: E402  (aggiunge tests/ e la live al percorso)

import hwprobe  # noqa: E402
from hwprobe import upstream  # noqa: E402


def hexbytes(v):
    return v.hex() if isinstance(v, (bytes, bytearray)) else v


def riassunto_config(cfg: dict) -> dict:
    dp = {path: {k: hexbytes(v) for k, v in props.items()} for path, props in cfg["DeviceProperties"]["Add"].items()}
    nv = cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]
    return {
        "SMBIOS": cfg["PlatformInfo"]["Generic"]["SystemProductName"],
        "DeviceProperties": dp,
        "boot-args": nv["boot-args"],
        "kext": [k["BundlePath"] for k in cfg["Kernel"]["Add"] if k.get("Enabled", True)],
        "quirk kernel attivi": sorted(k for k, v in cfg["Kernel"]["Quirks"].items() if v is True),
        "SecureBootModel": cfg["Misc"]["Security"]["SecureBootModel"],
        "ACPI": [a["Path"] for a in cfg["ACPI"]["Add"]],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scheda", nargs="?", default="rx580-8gb", choices=sorted(pc_6700k.CARDS))
    ap.add_argument("--senza-igpu", action="store_true", help="HD 530 spenta nel BIOS")
    ap.add_argument("--plist", help="cartella dove salvare i config.plist generati")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    src = os.environ.get("HACKMATE_SRC", "")
    if src:
        upstream.set_src(src)
    out: dict = {"scheda": a.scheda, "igpu": not a.senza_igpu, "hackmate": upstream.available()}
    with tempfile.TemporaryDirectory(prefix="a30-") as root:
        pc_6700k.build_desktop_z170(root, card=a.scheda, igpu=not a.senza_igpu)
        facts = hwprobe.collect(root)
    full = hwprobe.reconcile_full(pc_6700k.hackmate_profile_z170(a.scheda, igpu=not a.senza_igpu), facts)
    profile = full["profile"]
    out["correzioni"] = [(c["field"], c["old"], c["new"]) for c in full["corrections"]]
    out["note"] = [(n["field"], n["suggested"], n["reason"]) for n in full["notes"]]
    checks = hwprobe.run_checks(facts, profile)
    out["controlli"] = [(c["level"], c["id"], c["title"]) for c in checks]
    adv = hwprobe.advise_macos(facts, profile, checks)
    out["macos"] = {"stato": adv["status"], "consigliata": (adv["recommended"] or {}).get("name"),
                    "offerte": [v["version"] for v in adv["available"]], "fonte": adv["source"],
                    "perché": [(r["id"], r["max"], r["title"]) for r in adv["reasons"]]}
    kx = hwprobe.expected_kexts(facts, profile)
    out["kext attesi"] = [(i["id"], i["level"], i["any_of"]) for i in kx.get("items", [])]

    if upstream.available():
        hw = upstream._module("hardware")
        cg = upstream._module("config_gen")
        sm = upstream._module("smbios")
        prof = hw.profile_from_dict(profile)
        out["config"] = {}
        versioni = [int(float(v)) for v in out["macos"]["offerte"][:1]] + [15, 26]
        for major in dict.fromkeys(versioni):
            s = sm.generate(prof)
            cfg = cg.generate(prof, s, major)
            out["config"][f"macOS {major}" + ("" if str(major) in out["macos"]["offerte"] else
                                               " (non offerta da HackMate: solo confronto)")] = riassunto_config(cfg)
            if a.plist:
                os.makedirs(a.plist, exist_ok=True)
                name = f"config-{a.scheda}{'-senza-igpu' if a.senza_igpu else ''}-{major}.plist"
                with open(os.path.join(a.plist, name), "wb") as fh:
                    plistlib.dump(cfg, fh, sort_keys=False)
    if a.json:
        print(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    else:
        for k, v in out.items():
            print(f"== {k}")
            if isinstance(v, list):
                for row in v:
                    print("  ", row)
            elif isinstance(v, dict):
                print(json.dumps(v, indent=1, ensure_ascii=False, default=str))
            else:
                print("  ", v)
    return 0


if __name__ == "__main__":
    sys.exit(main())
