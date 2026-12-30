"""Fuori dal macOS simulato, per durata.sh: inserisce e toglie le chiavette finte quando la macchina lo chiede sulla seriale, e
la risveglia dallo stop.   chiavette.py SERIALE QMP CARTELLA"""
import json
import re
import socket
import sys
import time
from pathlib import Path

seriale, qmp, cartella = sys.argv[1:]


def d(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def fai(*comandi):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(30)
        s.connect(qmp)
        f = s.makefile("rw")
        f.readline()
        for nome, dati in (("qmp_capabilities", {}), *comandi):
            f.write(json.dumps({"execute": nome, "arguments": dati}) + "\n")
            f.flush()
            while True:                                     # in mezzo possono arrivare eventi
                r = json.loads(f.readline())
                if "return" in r or "error" in r:
                    break
            if "error" in r:
                d("QEMU", nome, r["error"].get("desc", "")[:200])


fatti = set()
while "HMLASSIST CHIUSO" not in (testo := Path(seriale).read_text(encoding="utf-8", errors="replace")):
    for m in re.finditer(r"HMLASSIST (?:(INSERISCI) (\d+) ([a-z]+\.raw)|(TOGLI) (\d+)|(DORMI))", testo):
        chiave = (m[1] or m[4] or m[6], m[2] or m[5])
        if chiave in fatti:
            continue
        fatti.add(chiave)
        try:
            if m[1]:
                fai(("blockdev-add", {"node-name": f"n{m[2]}", "driver": "raw", "file": {"driver": "file", "filename": f"{cartella}/{m[3]}"}}),
                    ("device_add", {"driver": "usb-storage", "id": f"c{m[2]}", "bus": "xhci.0", "port": "5", "drive": f"n{m[2]}", "removable": True}))
            elif m[4]:
                fai(("device_del", {"id": f"c{m[5]}"}))
                time.sleep(2)
                fai(("blockdev-del", {"node-name": f"n{m[5]}"}))
            else:
                time.sleep(100)
                fai(("query-status", {}), ("system_wakeup", {}))
            d(*[x for x in m.groups() if x])
        except (OSError, ValueError) as errore:
            d("non riuscito", chiave, errore)
    time.sleep(1)
d("fine")
