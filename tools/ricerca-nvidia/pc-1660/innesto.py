#!/usr/bin/env python3
"""Infila e toglie una chiavetta finta mentre QEMU gira (QMP), come fa la persona al PC: macOS 27 rifiuta quelle già inserite quando
lo schermo è bloccato, quindi anche all'accensione (docs/limitazioni.md).

  innesto.py prova      controlla i due comandi con un QEMU fermo, senza sistema (prova-gtx1660-linux.yml)
"""
import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def fai(qmp, *comandi):
    """Manda i comandi a QEMU. Torna le risposte; RuntimeError se QEMU dice di no."""
    fuori = []
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(30)
        s.connect(str(qmp))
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
                raise RuntimeError(f"{nome}: {r['error'].get('desc', '')[:200]}")
            fuori.append(r["return"])
    return fuori[1:]


def metti(qmp, img, n):
    """n: 1 o 2; la presa 3 o la 4 (disco e tastiera hanno le prime due), come dice il foglio: la seconda volta un'altra."""
    fai(qmp, ("blockdev-add", {"node-name": f"n{n}", "driver": "raw", "file": {"driver": "file", "filename": str(img)}}),
        ("device_add", {"driver": "usb-storage", "id": f"c{n}", "bus": "x.0", "port": str(2 + n), "drive": f"n{n}", "removable": True}))


def togli(qmp, n):
    fai(qmp, ("device_del", {"id": f"c{n}"}))
    for _ in range(10):
        time.sleep(1)
        try:
            return fai(qmp, ("blockdev-del", {"node-name": f"n{n}"}))
        except RuntimeError:
            continue
    raise RuntimeError("la chiavetta tolta è ancora in uso")


def prova():
    with tempfile.TemporaryDirectory() as d:
        img, qmp = Path(d) / "c.img", Path(d) / "qmp"
        img.write_bytes(bytes(1 << 20))
        p = subprocess.Popen(["qemu-system-x86_64", "-machine", "q35", "-display", "none", "-nic", "none", "-device", "qemu-xhci,id=x",
                              "-device", "usb-kbd,bus=x.0", "-qmp", f"unix:{qmp},server,nowait"])
        try:
            for _ in range(50):
                time.sleep(0.2)
                if qmp.exists():
                    break
            dentro = lambda: [b["qdev"] for b in fai(qmp, ("query-block", {}))[0] if "qdev" in b and "c" in b["qdev"] and b.get("inserted", {}).get("file") == str(img)]      # noqa: E731
            for n in (1, 2):
                metti(qmp, img, n)
                assert len(dentro()) == 1, dentro()
                togli(qmp, n)
                assert not dentro(), dentro()
            try:
                metti(qmp, Path(d) / "non-c-e", 1)
            except RuntimeError:
                pass
            else:
                sys.exit("un file che non c'è non dà errore")
        finally:
            p.kill()
            p.wait()
    print("chiavetta infilata e tolta due volte, in due prese")


if __name__ == "__main__":
    prova()
