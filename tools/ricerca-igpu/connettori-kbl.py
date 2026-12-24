#!/usr/bin/env python3
"""Le uscite (connettori) della piattaforma 0x59160000 nel driver dello schermo KBL di Tahoe, e il loro tipo.

    connettori-kbl.py DRIVER [--dp B|C|BC] [--guarda]

DRIVER è l'eseguibile di AppleIntelKBLGraphicsFramebuffer (x86_64). La voce della piattaforma si trova come fa
memoria-kbl.py (la tabella la riempie il codice al caricamento: si segue senza eseguirlo). Ogni voce ha 4 uscite da 12
byte a +0x30 (indice, busId, pipe, tipo, flags; come FramebufferSKL di WhateverGreen) e i flag a +0x60.

Senza opzioni scrive solo la tabella. --dp B|C (o BC) dichiara DisplayPort (tipo 0x400) l'uscita con quell'indice
(1 = DDI B, 2 = DDI C), come framebuffer-conN-type 00040000 con WhateverGreen: serve se una USB-C del portatile è
collegata a un'uscita che la tabella dice HDMI. Si cambia solo se ogni byte da cambiare viene da un'istruzione del
file usata solo per la tabella delle piattaforme; alla fine si rifà il conto. --guarda: non scrive il file.
Scrive solo nomi e numeri.
"""
import argparse
import importlib.util
import os
import sys

_spec = importlib.util.spec_from_file_location("memoria_kbl", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                            "memoria-kbl.py"))
mk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mk)

CONNETTORI = 0x30
FLAG = 0x60
TIPI = {0x1: "Dummy", 0x2: "LVDS (pannello interno)", 0x4: "DigitalDVI", 0x8: "SVID", 0x10: "VGA", 0x80: "S-Video",
        0x200: "Composite", 0x400: "DisplayPort", 0x800: "HDMI", 0x1000: "AnalogDVI"}
DDI = {0: "A", 1: "B", 2: "C", 3: "D", 4: "E"}
PIN = {0: "nessuno", 4: "C", 5: "B", 6: "D"}          # GMBUS di Sunrise Point: il busId dice da quale uscita
DP, HDMI = 0x400, 0x800


def voce(drv):
    # dopo memoria-kbl.py la voce ha stolen 19 MB e fbmem 9 o 0: si accettano tutti e due
    v = mk.cerca(drv, 19 * mk.MiB, 9 * mk.MiB)
    if len(v) != 1:
        raise mk.Errore(f"voce {mk.PIATTAFORMA:#010x} trovata {len(v)} volte invece di una (driver diverso da Tahoe 25G342?)")
    return v[0]


def tabella(fu, m):
    righe = []
    for i in range(4):
        a = m + CONNETTORI + 12 * i
        idx, bus, pipe = (fu.numero(a + k, 1) for k in range(3))
        tipo, fl = fu.numero(a + 4), fu.numero(a + 8)
        righe.append((a, idx, bus, pipe, tipo, fl))
    return righe


def scrivi_tabella(fu, m, out=print):
    porte = fu.numero(m + 0x12, 1)
    out(f"{mk.PIATTAFORMA:#010x}: {porte} uscite, flag {fu.numero(m + FLAG):#010x}")
    for n, (a, idx, bus, pipe, tipo, fl) in enumerate(tabella(fu, m)):
        if None in (idx, bus, pipe, tipo, fl):
            out(f"  [{n}] non leggibile (numeri che vengono da un conto)")
            continue
        if n >= porte and not tipo:
            continue
        nome = TIPI.get(tipo, f"{tipo:#x}")
        out(f"  [{n}] indice {idx} (DDI {DDI.get(idx, '?')}), busId {bus:#04x} (GMBUS {PIN.get(bus, '?')}), pipe {pipe}, "
            f"tipo {tipo:#010x} {nome}, flags {fl:#010x}" + ("" if n < porte else " (oltre il numero di uscite)"))


def correggi(dati, porte, out=print):
    drv = mk.Driver(dati)
    fu, m = voce(drv)
    cambi = {}
    for p in porte:
        idx = " BC".index(p)
        righe = [r for r in tabella(fu, m) if r[1] == idx]
        if len(righe) != 1:
            raise mk.Errore(f"uscita con indice {idx} (DDI {p}) trovata {len(righe)} volte")
        a, _, _, _, tipo, _ = righe[0]
        if tipo == DP:
            out(f"  DDI {p}: già DisplayPort")
            continue
        if tipo != HDMI:
            raise mk.Errore(f"DDI {p}: tipo {tipo:#x}, né HDMI né DisplayPort: non lo cambio")
        prima, dopo = fu.leggi_mem(a + 4, 4), DP.to_bytes(4, "little")
        for k in range(4):
            v, q = prima[k]
            if v == dopo[k]:
                continue
            if q is None:
                raise mk.Errore(f"DDI {p}: il tipo non è scritto nel file (viene da un registro o da un conto)")
            if q in fu.altri:
                raise mk.Errore(f"DDI {p}: il byte del tipo serve anche a un'altra istruzione")
            for b in fu.usi.get(q, ()):
                if b != a + 4 + k:
                    raise mk.Errore(f"DDI {p}: lo stesso byte del file finisce anche in {b:#x}: non lo cambio")
            if fu.inizio is not None and mk.riferimenti(drv, q) - fu.letture:
                raise mk.Errore(f"DDI {p}: la costante è usata anche da altro codice")
            cambi[q] = dopo[k]
        out(f"  DDI {p}: da HDMI a DisplayPort ({len([k for k in range(4) if prima[k][0] != dopo[k]])} byte)")
    nuovo = bytearray(dati)
    for q, v in cambi.items():
        nuovo[q] = v
    nuovo = bytes(nuovo)
    # controprova: rifatto il conto, nella tabella sono cambiati solo i tipi chiesti
    fu2, m2 = voce(mk.Driver(nuovo))
    voluti = {r[0] + 4 + k for r in tabella(fu, m) if r[1] in [" BC".index(p) for p in porte] for k in range(4)}
    diversi = {x for x in fu.mem.keys() | fu2.mem.keys() if fu.mem.get(x, mk.NIENTE)[0] != fu2.mem.get(x, mk.NIENTE)[0]}
    if m2 != m or diversi - voluti or any(r[4] != DP for r in tabella(fu2, m2) if r[1] in [" BC".index(p) for p in porte]):
        raise mk.Errore("controprova fallita: è cambiato anche altro, o il tipo non è quello voluto")
    out(f"  byte cambiati nel file: {len(cambi)}")
    return nuovo, fu2, m2


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("driver")
    ap.add_argument("--dp", default="", help="B, C o BC: uscite da dichiarare DisplayPort")
    ap.add_argument("--guarda", action="store_true", help="non scrive il file")
    a = ap.parse_args()
    porte = sorted(set(a.dp.upper()))
    if any(p not in "BC" for p in porte):
        sys.exit("connettori-kbl: --dp vale B, C o BC")
    with open(a.driver, "rb") as f:
        dati = f.read()
    try:
        fu, m = voce(mk.Driver(dati))
        scrivi_tabella(fu, m)
        if not porte:
            return
        nuovo, fu2, m2 = correggi(dati, porte)
        print("dopo la correzione:")
        scrivi_tabella(fu2, m2)
    except mk.Errore as e:
        sys.exit(f"connettori-kbl: {e}")
    if not a.guarda:
        with open(a.driver, "wb") as f:
            f.write(nuovo)


if __name__ == "__main__":
    main()
