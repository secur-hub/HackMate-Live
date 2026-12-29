#!/usr/bin/env python3
"""Verdetto della prova di Metal sulla RX 570 finta: esce con 1 se i registri mostrano un guasto.

  verdetto.py serial.log qemu.log

Rosso con: panic, blocchi della scheda (GPU HangState), scadenze della KIQ, lavori di HMLProvaPolaris fermi o in errore,
riempimento o copia non finiti o con parole sbagliate, buffer d'arrivo che aveva già il valore atteso, programma di prova mai
arrivato ai lavori. «calcolo», «fondo» e «triangolo» devono finire, ma le parole giuste non si chiedono: li fanno gli shader,
che il simulatore non esegue. I pacchetti non simulati si elencano: un blocco con pacchetti saltati parla del simulatore.
"""
import re
import sys

ser, sch = (open(f, "rb").read().decode("utf-8", "replace").splitlines() for f in sys.argv[1:3])
mali = []


def conta(nome, prova):
    n = sum(1 for r in ser if re.search(prova, r))
    print("   %s: %d" % (nome, n))
    if n:
        mali.append("%s: %d" % (nome, n))


conta("panic", r"panic\(cpu")
conta("blocchi della scheda", r"^AMD Cail: .*GPU HangState")
conta("scadenze della KIQ", r"Stamp Timeout for KIQ")

lavori = [m.groups() for m in (re.search(r"HMLPOL\[(\d+) lavoro\] (\w+): (.*)", r) for r in ser) if m]
giri = list(dict.fromkeys(m.group(1) for m in (re.search(r"HMLPOL\[(\d+) lavoro\]", r) for r in ser) if m))
if not giri:
    mali.append("nessun giro di lavori di HMLProvaPolaris")
for g in giri:
    for nome in ("riempimento", "copia", "fondo", "calcolo", "triangolo"):
        mie = [t for pid, n, t in lavori if pid == g and n == nome]
        fine = next((t for t in mie if t.startswith("command buffer")), "non mandato o senza esito")
        parole = next((t for t in mie if t.startswith("parole giuste")), "")
        uguali = next((re.search(r"uguali all'attesa (\d+)", t) for t in mie if "uguali all'attesa" in t), None)
        print("   giro %s, %s: %s%s" % (g, nome, fine, "; " + parole if parole else ""))
        if "FINITO" not in fine:
            mali.append("giro %s, %s: %s" % (g, nome, fine))
        if nome in ("riempimento", "copia"):
            m = re.search(r"parole giuste (\d+) su (\d+)", parole)
            if not m or m.group(1) != m.group(2) or m.group(2) == "0":
                mali.append("giro %s, %s: %s" % (g, nome, parole or "parole non lette"))
            if not uguali or uguali.group(1) != "0":
                mali.append("giro %s, %s: partenza del buffer non verificata o già uguale all'attesa" % (g, nome))
for r in dict.fromkeys(r[:160] for r in sch if "non simulat" in r or "NON eseguita" in r or "GUASTO" in r):
    print("   scheda finta: " + r)
for m in mali:
    print("::error::" + m)
print("VERDETTO: " + ("ROSSO, %d motivi" % len(mali) if mali else "verde"))
sys.exit(1 if mali else 0)
