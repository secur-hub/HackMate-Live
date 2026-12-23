#!/usr/bin/env python3
"""Prepara con HackMate la cartella EFI di un Latitude 5285 per Sequoia, per provare hmlcorrezioni.py.

Uso: prepara.py <cartella src di HackMate> <cartella di uscita>
In modo «local» HackMate non scarica niente da Apple; numeri di serie generati mai stampati.
"""
import os
import re
import sys

os.environ["HACKMATE_HWDB_RELAY_URL"] = ""     # nessun invio di dati
sys.path.insert(0, sys.argv[1])
import build_runner                             # noqa: E402
import recovery                                 # noqa: E402

PROFILO = dict(
    cpu_name="Intel(R) Core(TM) i5-7300U CPU @ 2.60GHz", cpu_vendor="intel", cpu_codename="Kaby Lake", cpu_generation=7,
    cpu_family="laptop", core_count=2, thread_count=4, gpu_name="HD Graphics 620", gpu_vendor="intel", gpu_device_id="5916",
    gpu_pci_device=2, gpu_pci_function=0, wifi_name="Intel Wireless 8265", wifi_chipset="intel", platform="laptop",
    has_touchpad=True, touchpad_type="i2c", smbios_model="MacBookPro14,1", oc_platform="Kaby Lake", board_vendor="Dell Inc.")


def emit(tipo, d):
    m = d.get("message", "")
    if tipo == "log" and m.strip() and not re.search(r"Serial|MLB|UUID|ROM", m):
        print(f"[{d.get('level')}] {m}", flush=True)


v = next(x for x in recovery.MACOS_VERSIONS if x.version == "15")
r = build_runner.run({"profile": PROFILO, "macos_version": {k: getattr(v, k) for k in type(v).__dataclass_fields__},
                      "device": "local", "confirm_phrase": "WRITE local", "local_output_path": sys.argv[2],
                      "wifi_kext_mode": "itlwm", "dual_boot": "", "hackmate_core": True}, emit)
print("ESITO HACKMATE", r.get("ok"))
sys.exit(0 if r.get("ok") else 1)
