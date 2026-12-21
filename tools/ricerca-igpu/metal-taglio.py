#!/usr/bin/env python3
"""Metal, fase 2a: ricostruisce dalla cache x86_64h di Tahoe i pezzi Metal Intel come librerie caricabili, con
cache-dylib di hao (github.com/lythka/hao, licenza MIT, release/host-tools/cache-dylib), e controlla che ogni simbolo
che legano esista anche nella cache x86_64 di macOS 27 (Rosetta).

    metal-taglio.py --strumento DIR --tahoe DIR [--arch x86_64h] --m27 DIR --out DIR [--immagine PERCORSO ...]

Senza --immagine taglia ogni immagine della cache di Tahoe che sta in un bundle Intel grafico (MTLDriver, GLDriver,
VADriver, GraphicsShared...). Rapporto solo testo: nomi, numeri, simboli. I file ricostruiti sono di Apple: vanno solo
nella cartella --out, che il workflow cifra.
"""
import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PAROLE = re.compile(r"/AppleIntel[^/]*\.bundle/|/IntelGraphics|/libigd|/libigc", re.I)


def carica(strumento):
    sys.path.insert(0, str(strumento))
    spec = importlib.util.spec_from_file_location("cache_dylib", Path(strumento) / "cache_dylib.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, sys.modules["dsc"]


class Esportazioni:
    """I simboli che una libreria della cache del 27 offre, comprese quelle che ri-esporta."""

    def __init__(self, dsc, cache):
        self.dsc, self.cache, self.memo = dsc, cache, {}

    def di(self, percorso, visti=None):
        if percorso in self.memo:
            return self.memo[percorso]
        visti = visti or set()
        if percorso in visti:
            return set()
        visti.add(percorso)
        try:
            img = self.cache.image(percorso)
        except LookupError:
            self.memo[percorso] = None
            return None
        nomi = set(img.exports())
        for cmd, figlio in img.dylibs:
            if cmd == self.dsc.LC_REEXPORT_DYLIB:
                nomi |= self.di(figlio, visti) or set()
        self.memo[percorso] = nomi
        return nomi


def controlla_llvm(dylib, segmenti=None):
    """Controlli che si possono fare su Linux con llvm-objdump. SEGMENTI: {"NOME@0xINDIRIZZO": dimensione} dal
    rapporto di cache-dylib; meglio delle sezioni, perché alcune intestazioni di sezione possono essere tolte."""
    righe = []

    def conta(*opz):
        try:
            out = subprocess.run(["llvm-objdump", "--macho", *opz, dylib], capture_output=True, text=True,
                                 timeout=600)
        except FileNotFoundError:
            return None, "llvm-objdump assente"
        if out.returncode:
            return None, (out.stderr.strip().splitlines() or ["errore"])[-1][:160]
        return out.stdout, None

    testa, err = conta("--private-headers")
    if err:
        return [f"    intestazione: ILLEGGIBILE ({err})"]
    cmds = re.findall(r"^\s*cmd (LC_\w+)", testa, re.M)
    righe.append(f"    comandi di caricamento: {len(cmds)} (" + ", ".join(sorted(set(cmds))) + ")")
    for opz, nome in (("--rebase", "rebase"), ("--bind", "bind"), ("--weak-bind", "bind deboli")):
        out, err = conta(opz)
        n = "?" if out is None else sum(1 for r in out.splitlines() if re.match(r"^\s*__\w+\s+__\w+", r))
        righe.append(f"    {nome} letti da llvm: {n}" + (f" ({err})" if err else ""))
    # Ogni accesso RIP-relativo del codice deve cadere dentro la libreria.
    segs = []
    for chiave, dim in (segmenti or {}).items():
        nome, _, ind = chiave.partition("@")
        if nome != "__LINKEDIT":
            segs.append((int(ind, 16), int(ind, 16) + dim))
    out, err = (None, None) if segs else conta("--section-headers")
    if out:
        for m in re.finditer(r"^\s*\d+\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)", out, re.M):
            ini, dim = int(m[3], 16), int(m[2], 16)
            segs.append((ini, ini + dim))
    dis = subprocess.run(["llvm-objdump", "-d", "--no-show-raw-insn", dylib], capture_output=True, text=True,
                         timeout=1800).stdout
    fuori, tot = 0, 0
    for m in re.finditer(r"\(%rip\).*#\s*0x([0-9a-f]+)", dis):
        tot += 1
        a = int(m[1], 16)
        if segs and not any(i <= a < f for i, f in segs):
            fuori += 1
    righe.append(f"    accessi RIP-relativi: {tot}, fuori dalla libreria: {fuori}")
    return righe


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strumento", required=True, help="cartella release/host-tools/cache-dylib di hao")
    ap.add_argument("--tahoe", required=True, help="cartella con dyld_shared_cache_x86_64h di Tahoe")
    ap.add_argument("--arch", default="x86_64h")
    ap.add_argument("--m27", required=True, help="cartella con dyld_shared_cache_x86_64 di macOS 27")
    ap.add_argument("--arch27", default="x86_64")
    ap.add_argument("--out", required=True)
    ap.add_argument("--immagine", action="append", default=[])
    A = ap.parse_args()

    cd, dsc = carica(A.strumento)
    for cart, attr in ((A.tahoe, "arch"), (A.m27, "arch27")):
        if not (Path(cart) / f"dyld_shared_cache_{getattr(A, attr)}").is_file():
            alt = "x86_64" if getattr(A, attr) == "x86_64h" else "x86_64h"
            if (Path(cart) / f"dyld_shared_cache_{alt}").is_file():
                setattr(A, attr, alt)
    print(f"  cache: Tahoe {A.arch}, macOS 27 {A.arch27}")
    out = Path(A.out)
    out.mkdir(parents=True, exist_ok=True)

    print("== Metal fase 2a: pezzi Intel ricostruiti con cache-dylib (hao)")
    t = dsc.Cache(A.tahoe, A.arch)
    try:
        intel = sorted(p for _, p in t.image_list if PAROLE.search(p))
    finally:
        t.close()
    print(f"  immagini Intel grafiche nella cache di Tahoe: {len(intel)}")
    for p in intel:
        print(f"    {p}")
    scelte = A.immagine or intel
    if not scelte:
        print("  niente da tagliare")
        return 1

    c27 = dsc.Cache(A.m27, A.arch27)
    esp = Esportazioni(dsc, c27)
    riassunto = []
    try:
        for img in scelte:
            nome = os.path.basename(img)
            print(f"\n== {nome}")
            dest = out / (nome + ".dylib")
            try:
                rec = cd.extract(A.tahoe, A.arch, img, str(dest))
            except cd.ExtractError as e:
                print(f"  NON ricostruibile: {e}")
                riassunto.append((nome, "non ricostruibile", 0))
                continue
            except Exception as e:  # noqa: BLE001
                print(f"  errore dello strumento: {type(e).__name__}: {e}")
                riassunto.append((nome, "errore", 0))
                continue
            (out / (nome + ".json")).write_text(json.dumps(rec, indent=2) + "\n")
            print(f"  ricostruito: {dest.stat().st_size} byte")
            for k, v in sorted(rec["stats"].items()):
                print(f"    {k}: {v}")
            print("  librerie da cui dipende:")
            manca_tot = 0
            for d in rec["dependencies"]:
                p = d["path"]
                simboli = rec["binds"].get(p, [])
                offerti = esp.di(p)
                tipo = " (debole)" if d["weak"] else (" (ri-esportata)" if d["reexport"] else "")
                if offerti is None:
                    stato = "NON nella cache del 27 (forse sul disco di sistema)"
                    mancanti = []
                else:
                    mancanti = [s for s in simboli if s not in offerti]
                    stato = f"nel 27; simboli usati {len(simboli)}, mancanti {len(mancanti)}"
                    manca_tot += len(mancanti)
                print(f"    {p}{tipo}: {stato}")
                for s in mancanti[:25]:
                    print(f"      manca: {s}")
                if len(mancanti) > 25:
                    print(f"      ... e altri {len(mancanti) - 25}")
            print("  controlli su Linux:")
            for r in controlla_llvm(str(dest), rec["stats"].get("segments")):
                print(r)
            riassunto.append((nome, "ricostruito", manca_tot))
    finally:
        c27.close()

    print("\n== Riassunto fase 2a")
    for nome, stato, manca in riassunto:
        print(f"  {nome}: {stato}" + (f", simboli mancanti nel 27: {manca}" if stato == "ricostruito" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
