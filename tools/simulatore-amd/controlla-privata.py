#!/usr/bin/env python3
"""Cerca nei registri pezzi di un file privato (la ROM vera della scheda), prima di mostrarli o caricarli.

  controlla-privata.py PRIVATO REGISTRO...        esce con 1 se trova qualcosa; non stampa mai il contenuto

Cerca: 16 byte di fila uguali (con almeno 8 valori diversi: gli zeri non contano), gli stessi byte scritti in esadecimale
(anche separati da spazi o a gruppi) e le parole lette dalla ROM una per una (righe «rom R» o «ROM_DATA» con un valore).
"""
import re
import sys

N = 16
d = open(sys.argv[1], "rb").read()
finestre = {d[i:i + N] for i in range(len(d) - N + 1) if len(set(d[i:i + N])) >= 8}
male = 0
for nome in sys.argv[2:]:
    try:
        r = open(nome, "rb").read()
    except FileNotFoundError:
        continue
    trovati = sum(r[i:i + N] in finestre for i in range(len(r) - N + 1))
    esa = 0
    for m in re.finditer(rb"(?:[0-9a-fA-F]{2}[ :,]?){%d,}" % N, r):
        cifre = re.sub(rb"[^0-9a-fA-F]", b"", m.group())
        for sfaso in (0, 1):
            c = cifre[sfaso:]
            b = bytes.fromhex(c[:len(c) // 2 * 2].decode())
            esa += sum(b[i:i + N] in finestre for i in range(len(b) - N + 1))
    parole = len(re.findall(rb"hml-amd: rom R ", r)) + len(re.findall(rb"R C c0600014 (?!cacacaca)", r))
    print("%s: %d byte, pezzi trovati %d, in esadecimale %d, parole lette %d" % (nome, len(r), trovati, esa, parole))
    male |= bool(trovati or esa or parole)
sys.exit(1 if male else 0)
