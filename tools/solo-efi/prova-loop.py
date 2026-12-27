"""Prova pratica del modo «solo EFI» con HackMate vero e una partizione FAT32 vera (loop device).

La lancia prova-loop.sh, che prepara l'immagine e le variabili d'ambiente. Fa quello che fa la guida
dopo le domande: profilo hardware finto (un portatile Kaby Lake R con Wi-Fi Intel, come uno con Tahoe),
HackMate attraverso il suo src/bridge.py in modalità "local", correzioni automatiche, scrittura sulla
partizione con la copia di sicurezza della EFI che c'era, poi il controllo in sola lettura.

Uso: python3 prova-loop.py <dispositivo> <cartella-risultati>
"""

import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "rootfs-overlay/usr/local/lib/hackmate-live"))

import hmlcorrezioni  # noqa: E402
import hmlsoloefi as hse  # noqa: E402
import hmlsys as hs  # noqa: E402
from hwprobe.kexts import expected  # noqa: E402

DEV, OUT = sys.argv[1], Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

# Un portatile come quello di chi ha già Tahoe: i5-8250U (Kaby Lake R), UHD 620, Wi-Fi Intel 8265,
# ALC256, NVMe, touchpad I2C. È il profilo che la sonda della guida passerebbe a HackMate (spec.json).
PROFILE = {
    "cpu_name": "Intel(R) Core(TM) i5-8250U CPU @ 1.60GHz", "cpu_vendor": "intel", "cpu_codename": "Kaby Lake-R",
    "cpu_generation": 8, "core_count": 4, "thread_count": 8, "cpu_brand": "Core",
    "gpu_name": "Intel UHD Graphics 620", "gpu_vendor": "intel", "gpu_device_id": "5917",
    "gpu_pci_device": 2, "gpu_pci_function": 0,
    "audio_name": "Intel Sunrise Point-LP HD Audio", "audio_codec": "ALC256", "audio_pci_device": 31,
    "audio_pci_function": 3,
    "wifi_name": "Intel Wireless 8265 / 8275", "wifi_chipset": "intel", "wifi_pci_device": 0, "wifi_pci_function": 0,
    "platform": "laptop", "has_touchpad": True, "touchpad_type": "i2c-hid", "nvme_present": True,
    "nvme_pci_device": 0, "nvme_pci_function": 0, "smbios_model": "MacBookPro15,2", "oc_platform": "Laptop",
    "chipset": "Sunrise Point-LP",
}
hs.write(hs.SPEC, json.dumps({"hackmate_spec": 1, "profile": PROFILE}))
facts = {"gpus": [{"role": "igpu", "vendor": "intel", "name": PROFILE["gpu_name"]}],
         "network": {"wifi": [{"chipset": "intel"}]}}
hs.write(hs.HW_CACHE, json.dumps({"lang": "it", "summary": [], "checks": [], "error": "",
                                  "kexts": expected(facts, PROFILE)}, ensure_ascii=False))


def sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


report: dict = {"device": DEV}
target = {"part": DEV, "fstype": "vfat", "usb": True}

bridge = hse.Bridge()
try:
    info = hse.gather(bridge)
    names = [v["name"] for v in info["versions"]]
    print("versioni proposte da HackMate:", names, flush=True)
    idx = next((i for i, v in enumerate(info["versions"]) if v.get("version") == "26"), 0)
    answers = {"version": idx, "wifi": "itlwm", "dgpu": False, "dual": ""}
    log = []

    def event(method, data):
        if method == "log" and str(data.get("message") or "").strip():
            log.append(str(data["message"]))
            print("   ", data["message"], flush=True)

    built = hse.build(bridge, info, answers, event)
finally:
    bridge.close()
(OUT / "registro-hackmate.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
report["build"] = {"ok": built["ok"], "error": built["error"],
                   "manual_ssdts": (built.get("result") or {}).get("needs_manual_ssdts")}
print("costruzione:", report["build"], flush=True)
if not built["ok"]:
    (OUT / "esito.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    sys.exit(1)
report["staging"] = sorted(hse.manifest(built["efi"]))

pc, rete = hmlcorrezioni.computer(), hmlcorrezioni.rete_aperta()
macos = info["versions"][idx]["name"]
res = hse.write_to(target, "efi", built["efi"], macos, "itlwm",
                   fix=lambda oc: hmlcorrezioni.correggi_cartella(oc, pc, hs._version_key(macos), rete))
report["write"] = {k: res[k] for k in ("ok", "error", "dest", "backup", "identity", "fixes", "kexts", "acpi",
                                       "need", "free")}
report["write"]["kext_check"] = res["kext_check"]
report["write"]["doctor"] = {"counts": res["doctor"].get("counts"), "items": res["doctor"].get("items")}
(OUT / "doctor-dopo-la-scrittura.txt").write_text(res["doctor"].get("text", "") + "\n", encoding="utf-8")
print("scrittura:", json.dumps(report["write"], ensure_ascii=False, default=str)[:3000], flush=True)

# Il controllo in sola lettura non deve cambiare neanche un byte del dispositivo.
before = sha(DEV)
chk = hse.check_existing(DEV)
after = sha(DEV)
report["check"] = {"ok": chk["ok"], "error": chk["error"], "efi": chk["efi"], "kexts": chk["kexts"],
                   "model": chk["model"], "doctor": chk["doctor"].get("counts"),
                   "kext_check_level": chk["kext_check"].get("level"),
                   "sha256_before": before, "sha256_after": after, "unchanged": before == after}
print("controllo:", json.dumps(report["check"], ensure_ascii=False), flush=True)
(OUT / "esito.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str))
sys.exit(0 if res["ok"] and chk["ok"] and before == after else 1)
