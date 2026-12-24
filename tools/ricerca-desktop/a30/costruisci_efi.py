#!/usr/bin/env python3
"""Costruisce in locale (senza chiavetta e senza Recovery) la EFI che HackMate farebbe per il finto
PC 6700K, con il profilo corretto dalla live, usando ``build_runner.run(device="local")`` di HackMate.

Uso:  HACKMATE_SRC=.../hackmate/src python3 costruisci_efi.py CARTELLA [scheda] [--senza-igpu] [--macos 13]

Scarica OpenCore e i kext da GitHub come fa HackMate. La EFI contiene file di terzi (HfsPlus.efi):
resta nella cartella indicata, va usata solo in locale (QEMU) e **non va pubblicata**.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pc_6700k  # noqa: E402

import hwprobe  # noqa: E402
from hwprobe import upstream  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("uscita")
    ap.add_argument("scheda", nargs="?", default="rx580-8gb", choices=sorted(pc_6700k.CARDS))
    ap.add_argument("--senza-igpu", action="store_true")
    ap.add_argument("--macos", default="13")
    a = ap.parse_args()
    src = os.environ["HACKMATE_SRC"]
    upstream.set_src(src)
    with tempfile.TemporaryDirectory(prefix="a30-") as root:
        pc_6700k.build_desktop_z170(root, card=a.scheda, igpu=not a.senza_igpu)
        facts = hwprobe.collect(root)
    profile, _ = hwprobe.reconcile(pc_6700k.hackmate_profile_z170(a.scheda, igpu=not a.senza_igpu), facts)
    recovery = upstream._module("recovery")
    version = next(v for v in recovery.MACOS_VERSIONS if v.version == a.macos)
    br = upstream._module("build_runner")
    events = []

    def emit(kind, data):
        events.append((kind, data))
        if kind == "log":
            print(f"[{data.get('level')}] {data.get('message')}", flush=True)

    params = {"profile": profile, "macos_version": version.__dict__, "device": "local",
              "local_output_path": os.path.abspath(a.uscita), "confirm_phrase": "WRITE local",
              "wifi_kext_mode": "itlwm", "hackmate_core": False}
    result = br.run(params, emit)
    print(json.dumps(result, indent=1, default=str)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
