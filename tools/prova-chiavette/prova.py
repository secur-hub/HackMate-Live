"""Seconda metà di prova.sh: hmlsys sui dispositivi veri. Esce con 1 se un caso non va come deve."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import hmlsys as hs

RUN = Path(os.environ["HML_RUN"])
RUN.mkdir(parents=True, exist_ok=True)
errors = []

if os.environ.get("TRANSPORT") == "loop":
    real_run = hs.run

    def run(cmd, timeout=15, input_text=None):        # lsblk vede i loop senza trasporto: li si fa passare per USB
        rc, out = real_run(cmd, timeout, input_text)
        if cmd[0] == "lsblk" and rc == 0:
            doc = json.loads(out)
            for d in doc.get("blockdevices") or []:
                if d.get("name", "").startswith("loop") and d.get("size"):
                    d["tran"], d["type"] = "usb", "disk"
            out = json.dumps(doc)
        return rc, out
    hs.run = run


def check(what, ok):
    print(("OK      " if ok else "SBAGLIO ") + what)
    if not ok:
        errors.append(what)


disks = hs.usb_disks()
by_label = {}
for d in disks:
    for p in d["parts"]:
        if p["label"]:
            by_label[p["label"]] = (d, p)
    if d.get("label"):
        by_label[d["label"]] = (d, None)
print("\n== usb_disks ==")
for d in disks:
    print(f"{d['dev']:14} {d['kind']:4} usb={d['usb']!s:5} fs={d['fstype'] or '-':6} live={d['live']!s:5} "
          f"{hs.describe_contents(d)}")
check("compaiono tutte e 7 le chiavette", len(disks) >= 7)

# la chiavetta «live» (Rufus): con il sistema in memoria si offre la sua FAT32 per il rapporto
live_disk = by_label.get("HACKMATE_LI", (None, None))[0]
if live_disk:
    (RUN / "bootdisk").write_text(live_disk["name"] + "\n")
    (RUN / "bootdev").write_text(f"/dev/{live_disk['parts'][0]['name']}\n")
    (RUN / "mode").write_text("ram\n")
    seq = hs.read(hs.SYS / "class/block" / live_disk["name"] / "diskseq")
    if seq:
        (RUN / "bootdiskseq").write_text(seq + "\n")

cands = hs.save_candidates()
print("\n== save_candidates ==")
for t in cands:
    where = t["part"] or "/dev/" + t["disk"]
    print(f"{where:14} ok={t['ok']!s:5} fs={t['fstype'] or '-':6} live={t['live']!s:5} {t['why']}")
ok_labels = {t["label"] for t in cands if t["ok"]}
for label in ("TUTTO", "DATI", "WINDOWS", "PICCOLA", "GRANDE", "NTFS3", "HACKMATE_LI"):
    check(f"si può salvare su «{label}»", label in ok_labels)
bad = [t for t in cands if not t["ok"]]
check("la vuota compare, con il motivo", any("vuota" in t["why"] for t in bad))
check("la ext4 compare, con il motivo", any("Linux" in t["why"] for t in bad))

# copia vera su ognuna
src = RUN / "rapporto"
src.mkdir(exist_ok=True)
(src / "rapporto.txt").write_text("prova\n")
print("\n== copie ==")
for t in cands:
    if not t["ok"]:
        continue
    ok, msg = hs.copy_files_to_partition(t["part"], [str(src / "rapporto.txt")], "Prova-Rapporto", t["fstype"])
    check(f"copia su {t['part']} ({t['fstype']}, «{t['label']}»): {msg}", ok)
    mnt = RUN / "rilettura"
    mnt.mkdir(exist_ok=True)
    kind = {"ntfs": "ntfs3"}.get(t["fstype"], t["fstype"])
    subprocess.run(["mount", "-t", kind, "-o", "ro", t["part"], str(mnt)], check=False)
    check(f"il file è su {t['part']}", (mnt / "Prova-Rapporto/rapporto.txt").is_file())
    subprocess.run(["umount", str(mnt)], check=False)

# una chiavetta già aperta in scrittura (montata a mano): si scrive lì, e resta aperta
t = next((t for t in cands if t["ok"] and t["fstype"] == "exfat"), None)
if t:
    mnt = RUN / "aperta"
    mnt.mkdir(exist_ok=True)
    subprocess.run(["mount", "-t", "exfat", t["part"], str(mnt)], check=False)
    ok, msg = hs.copy_files_to_partition(t["part"], [str(src / "rapporto.txt")], "Seconda", "exfat")
    check(f"chiavetta già aperta: {msg}", ok and (mnt / "Seconda/rapporto.txt").is_file())
    check("e resta aperta", os.path.ismount(mnt))
    subprocess.run(["umount", str(mnt)], check=False)

# rapporto hardware completo con copy_report_to_stick su un NTFS e su un FAT32 senza partizioni
for label in ("WINDOWS", "TUTTO"):
    t = next((t for t in cands if t["ok"] and t["label"] == label), None)
    if t:
        ok, msg = hs.copy_report_to_stick(src, t["part"], t["fstype"])
        check(f"rapporto hardware su «{label}»: {msg}", ok)

# la chiavetta tolta e rimessa: un disco nuovo con lo stesso nome non è la chiavetta della live
if live_disk:
    (RUN / "bootdiskseq").write_text("999999\n")
    again = {d["name"]: d for d in hs.usb_disks()}
    check("con un diskseq diverso non è più la chiavetta di avvio", not again[live_disk["name"]]["boot"])

print()
print("RISULTATO:", "tutto come previsto" if not errors else f"{len(errors)} casi sbagliati")
raise SystemExit(1 if errors else 0)
