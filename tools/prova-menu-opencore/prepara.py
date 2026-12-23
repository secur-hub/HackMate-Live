#!/usr/bin/env python3
"""Prepara con HackMate la cartella EFI di un portatile Kaby Lake (HD 620) e ne fa le varianti da avviare.

Uso: prepara.py <cartella src di HackMate> <cartella di lavoro> <kernel Linux per la voce HackMate-Live>
Non scarica niente da Apple: nel menu ci sono solo le voci di servizio.
"""
import json, os, plistlib, re, shutil, subprocess, sys
from pathlib import Path

os.environ["HACKMATE_HWDB_RELAY_URL"] = ""     # nessun invio di dati
hack, lavoro, kernel = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, hack)
import build_runner                             # noqa: E402

PROFILO = dict(
    cpu_name="Intel(R) Core(TM) i5-7300U CPU @ 2.60GHz", cpu_vendor="intel", cpu_codename="Kaby Lake", cpu_generation=7,
    cpu_family="laptop", core_count=2, thread_count=4, gpu_name="HD Graphics 620", gpu_vendor="intel", gpu_device_id="5916",
    gpu_pci_device=2, gpu_pci_function=0, wifi_name="Intel Wireless 8265", wifi_chipset="intel", platform="laptop",
    has_touchpad=True, touchpad_type="i2c", smbios_model="MacBookPro14,1", oc_platform="Kaby Lake", board_vendor="Dell Inc.")


def emit(tipo, d):
    m = d.get("message", "")
    if tipo == "log" and m.strip() and not re.search(r"Serial:|MLB:|UUID:", m):
        print(f"[{d.get('level')}] {m}", flush=True)


base = lavoro / "standard"
from recovery import MacOSVersion               # noqa: E402
campi = MacOSVersion.__dataclass_fields__
v = next((x for x in __import__("recovery").MACOS_VERSIONS if x.version == "15"), None)
r = build_runner.run({"profile": PROFILO, "macos_version": {k: getattr(v, k) for k in campi}, "device": "local",
                      "confirm_phrase": "WRITE local", "local_output_path": str(base), "wifi_kext_mode": "itlwm",
                      "dual_boot": "", "hackmate_core": True}, emit)
print("ESITO HACKMATE", r.get("ok"))
if not r.get("ok"):
    sys.exit(1)


def variante(nome, cambia):
    d = lavoro / nome
    shutil.copytree(base, d)
    p = d / "EFI/OC/config.plist"
    c = plistlib.loads(p.read_bytes())
    cambia(c, d)
    p.write_bytes(plistlib.dumps(c))


def come_la_chiavetta(c, d):
    """Le modifiche fatte a mano sulla chiavetta del Latitude 5285 (mappa USB esclusa: serve solo a macOS)."""
    a = c["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]
    if "revpatch=" not in a["boot-args"]:
        a["boot-args"] += " revpatch=sbvmm"
    for x in c["UEFI"]["Drivers"]:
        x.setdefault("HideVerbose", False)
    c["Misc"]["Tools"] = [{
        "Arguments": "initrd=\\boot\\initramfs hml.label=HACKINTOSH hml.kbd=it log_buf_len=4M quiet loglevel=3 nomodeset",
        "Auxiliary": False, "Comment": "HackMate-Live dalla stessa chiavetta", "Enabled": True, "Flavour": "Auto",
        "FullNvramAccess": False, "Name": "HackMate-Live", "Path": "HackMateLive.efi", "RealPath": True, "TextMode": False}]
    (d / "EFI/OC/Tools").mkdir(exist_ok=True)
    shutil.copy(kernel, d / "EFI/OC/Tools/HackMateLive.efi")


def menu_di_testo(c, d):
    come_la_chiavetta(c, d)
    c["Misc"]["Boot"]["PickerMode"] = "Builtin"
    c["UEFI"]["Drivers"] = [x for x in c["UEFI"]["Drivers"] if x["Path"] != "OpenCanopy.efi"]


variante("chiavetta", come_la_chiavetta)
variante("testo", menu_di_testo)
# «sicuro»: la variante della chiavetta corretta da menu-sicuro.ps1, lo stesso programma da usare su Windows
variante("sicuro", come_la_chiavetta)
subprocess.run(["pwsh", "-NoProfile", "-File", str(Path(__file__).with_name("menu-sicuro.ps1")), "-Cartella",
                str(lavoro / "sicuro"), "-Uscita", str(lavoro / "copie")], check=True)
for n in ("standard", "chiavetta", "testo", "sicuro"):
    c = plistlib.loads((lavoro / n / "EFI/OC/config.plist").read_bytes())
    print("VARIANTE", n, json.dumps({"boot": {k: c["Misc"]["Boot"][k] for k in ("PickerMode", "PickerVariant", "PickerAttributes",
          "Timeout", "ShowPicker")}, "debug": c["Misc"]["Debug"], "output": c["UEFI"]["Output"],
          "drivers": [x["Path"] for x in c["UEFI"]["Drivers"]]}))
