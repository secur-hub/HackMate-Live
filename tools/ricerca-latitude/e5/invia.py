"""E5: manda a macOS, attraverso QMP di QEMU, eventi di input da tre dispositivi diversi, uno alla volta.
  invia.py QMP.SOCK SERIAL.LOG FASI.TXT SECONDI_MASSIMI
Aspetta che il servizio di prova scriva «HMLINPUT pronto» sulla seriale, poi, con 40 secondi di pausa tra una fase e
l'altra:
  tastiera   tasti (qcode «shift», niente testo) -> in QEMU li prende solo usb-kbd (la macchina è senza i8042)
  touchpad   movimenti relativi e un clic          -> solo i2c-hid-touchpad (l'unico che accetta eventi relativi)
  tavoletta  posizioni assolute                     -> solo usb-tablet (l'unico che accetta eventi assoluti)
Scrive in FASI.TXT una riga per fase: nome, inizio e fine (secondi dal 1970, ora del computer di GitHub).
"""
import json
import socket
import sys
import time


def qmp(path):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(path)
    f = s.makefile("rw")
    f.readline()                                    # saluto
    comando(f, {"execute": "qmp_capabilities"})
    return s, f


def comando(f, c):
    f.write(json.dumps(c) + "\n")
    f.flush()
    while True:
        r = json.loads(f.readline())
        if "return" in r or "error" in r:
            if "error" in r:
                print("QMP errore:", r["error"])
            return r


def eventi(f, ev):
    return comando(f, {"execute": "input-send-event", "arguments": {"events": ev}})


def tasto(f, nome, giu):
    return eventi(f, [{"type": "key", "data": {"down": giu, "key": {"type": "qcode", "data": nome}}}])


def main():
    sock, serial, fasi, massimo = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
    t0 = time.time()
    while time.time() - t0 < massimo:
        try:
            if "HMLINPUT pronto" in open(serial, errors="replace").read():
                break
        except OSError:
            pass
        time.sleep(5)
    else:
        open(fasi, "w").write("il servizio di prova non è mai stato pronto\n")
        print("il servizio di prova non è mai stato pronto")
        return 0
    print("servizio pronto dopo %d s" % (time.time() - t0))
    s, f = qmp(sock)
    righe = []
    time.sleep(30)

    a = int(time.time())
    for _ in range(12):
        tasto(f, "shift", True); time.sleep(0.1); tasto(f, "shift", False); time.sleep(0.9)
    righe.append("tastiera %d %d" % (a, int(time.time())))
    time.sleep(40)

    a = int(time.time())
    for i in range(24):
        eventi(f, [{"type": "rel", "data": {"axis": "x", "value": 8 if i % 2 else -8}},
                   {"type": "rel", "data": {"axis": "y", "value": 5}}])
        time.sleep(0.5)
    eventi(f, [{"type": "btn", "data": {"down": True, "button": "left"}}]); time.sleep(0.1)
    eventi(f, [{"type": "btn", "data": {"down": False, "button": "left"}}])
    righe.append("touchpad %d %d" % (a, int(time.time())))
    time.sleep(40)

    a = int(time.time())
    for i in range(24):
        eventi(f, [{"type": "abs", "data": {"axis": "x", "value": 6000 + 800 * i}},
                   {"type": "abs", "data": {"axis": "y", "value": 9000 + 300 * i}}])
        time.sleep(0.5)
    righe.append("tavoletta %d %d" % (a, int(time.time())))
    time.sleep(40)

    # di nuovo il touchpad: se la prima volta non era ancora attivo
    a = int(time.time())
    for i in range(24):
        eventi(f, [{"type": "rel", "data": {"axis": "y", "value": 6 if i % 2 else -6}}])
        time.sleep(0.5)
    righe.append("touchpad-2 %d %d" % (a, int(time.time())))
    open(fasi, "w").write("\n".join(righe) + "\n")
    print("\n".join(righe))
    s.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
