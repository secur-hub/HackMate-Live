#!/usr/bin/env python3
"""Prepara i pacchetti dello spazio utente di Polaris di Tahoe 26.7.3 per il disco di macOS 27 (lo usa polaris-pezzi.sh).

    polaris-taglia.py --hao DIR --cache DIR --ext DIR --out DIR --firma FILE PACCHETTO...

Per ogni PACCHETTO (per esempio AMDMTLBronzeDriver.bundle) di --ext (System/Library/Extensions di Tahoe):
  - copia il pacchetto in --out (Info.plist, risorse, file già sul disco), con i collegamenti simbolici;
  - ogni immagine della cache --cache (x86_64h, o x86_64 se manca) che sta nel pacchetto viene ricostruita con
    cache-dylib di hao (cache_dylib.extract) e messa al suo posto;
  - ogni Mach-O sul disco che ha solo la parte x86_64h (sottotipo 8) diventa x86_64 (sottotipo 3, il codice resta
    quello, AVX2): dyld di macOS 27 su un processore AMD rifiuta x86_64h («incompatible architecture», A9). Dai
    contenitori universali si tiene la sola parte x86_64 (o x86_64h);
  - se un file del pacchetto è cambiato, la firma del pacchetto (_CodeSignature) si toglie: copre i file di Tahoe.
Scrive in --firma i file da firmare ad hoc (percorso, tab, identità), uno per riga: li firma m27aot nello script.
Rapporto solo testo: nomi, architetture e grandezze. I file prodotti sono di Apple: restano nella macchina della prova.
"""
import argparse
import importlib.util
import os
import plistlib
import shutil
import struct
import sys
from pathlib import Path

CPU_X86_64 = 0x01000007


def fette(d):
    if d[:4] == b"\xca\xfe\xba\xbe" and struct.unpack(">I", d[4:8])[0] < 40:
        for i in range(struct.unpack(">I", d[4:8])[0]):
            t, s, o, k, _ = struct.unpack(">5I", d[8 + 20 * i:28 + 20 * i])
            yield t, s, d[o:o + k]
    elif d[:4] == b"\xcf\xfa\xed\xfe":
        t, s = struct.unpack_from("<II", d, 4)
        yield t, s, d


def nome(s):
    return {3: "x86_64", 8: "x86_64h"}.get(s & 0xFFFFFF, f"sottotipo {s & 0xFFFFFF}")


def main():
    ap = argparse.ArgumentParser()
    for k in ("--hao", "--cache", "--ext", "--out", "--firma"):
        ap.add_argument(k, required=True)
    ap.add_argument("pacchetti", nargs="+")
    A = ap.parse_args()
    sys.path.insert(0, A.hao)
    spec = importlib.util.spec_from_file_location("cache_dylib", Path(A.hao) / "cache_dylib.py")
    cd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cd)
    dsc = sys.modules["dsc"]
    arch = "x86_64h" if (Path(A.cache) / "dyld_shared_cache_x86_64h").is_file() else "x86_64"
    cache = dsc.Cache(A.cache, arch)
    percorsi = [p for _, p in cache.image_list]
    out, ext = Path(A.out), Path(A.ext)
    firme = []
    for b in A.pacchetti:
        src, dst = ext / b, out / b
        if not src.is_dir():
            print(f"  {b}: NON presente in Tahoe")
            continue
        shutil.copytree(src, dst, symlinks=True)
        info = {}
        try:
            info = plistlib.loads((dst / "Contents/Info.plist").read_bytes())
        except Exception:  # noqa: BLE001
            pass
        bid, exe = info.get("CFBundleIdentifier", f"com.apple.{b.split('.')[0]}"), info.get("CFBundleExecutable")
        print(f"  {b}: id {bid}, eseguibile {exe}, versione {info.get('CFBundleShortVersionString', '?')}")
        cambiato = False
        prefisso = f"/System/Library/Extensions/{b}/"
        for p in sorted(x for x in percorsi if x.startswith(prefisso)):
            rel = p[len(prefisso):]
            f = dst / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            if f.is_symlink():
                f = Path(os.path.realpath(f))
            try:
                rec = cd.extract(A.cache, arch, p, str(f))
            except Exception as e:  # noqa: BLE001
                print(f"    {rel}: taglio NON riuscito: {type(e).__name__}: {str(e)[:300]}")
                continue
            f.chmod(0o755)
            st = rec.get("stats", {})
            libs = sorted(rec.get("binds", {}))
            print(f"    {rel}: tagliato dalla cache {arch}, {f.stat().st_size} byte; librerie legate per nome {len(libs)}; "
                  + ", ".join(f"{k} {v}" for k, v in sorted(st.items()) if isinstance(v, int))[:600])
            problemi = rec.get("problems") or []
            if problemi:
                print(f"      problemi segnalati da cache-dylib: {len(problemi)}: " + "; ".join(map(str, problemi[:5]))[:600])
            cambiato = True
            ident = bid if exe and rel == f"Contents/MacOS/{exe}" else f"{bid}.{Path(rel).name.split('.')[0]}"
            firme.append((str(f), ident))
        for f in sorted(dst.rglob("*")):
            if f.is_symlink() or not f.is_file() or any(str(f) == x for x, _ in firme):
                continue
            d = f.read_bytes()
            parti = [(t, s, x) for t, s, x in fette(d) if t == CPU_X86_64 and x[:4] == b"\xcf\xfa\xed\xfe"]
            if not parti:
                continue
            rel = f.relative_to(dst)
            archi = [nome(s) for _, s, _ in parti]
            if d[:4] == b"\xcf\xfa\xed\xfe" and archi == ["x86_64"]:
                print(f"    {rel}: sul disco, x86_64, {len(d)} byte: resta com'è (firma di Apple)")
                continue
            if d[:4] != b"\xcf\xfa\xed\xfe" and "x86_64" in archi:
                print(f"    {rel}: sul disco, universale ({', '.join(archi)}), {len(d)} byte: resta com'è")
                continue
            t, s, x = sorted(parti, key=lambda z: z[1] & 0xFFFFFF != 3)[0]
            x = bytearray(x)
            struct.pack_into("<I", x, 8, (s & 0xFF000000) | 3)
            f.write_bytes(bytes(x))
            f.chmod(0o755)
            print(f"    {rel}: sul disco {', '.join(archi)} ({len(d)} byte) -> x86_64 singolo, {len(x)} byte, da firmare")
            cambiato = True
            ident = bid if exe and str(rel) == f"Contents/MacOS/{exe}" else f"{bid}.{f.name.split('.')[0]}"
            firme.append((str(f), ident))
        if cambiato and (dst / "Contents/_CodeSignature").exists():
            shutil.rmtree(dst / "Contents/_CodeSignature")
            print("    _CodeSignature tolta (copriva i file di Tahoe)")
        tot = sum(x.stat().st_size for x in dst.rglob("*") if x.is_file() and not x.is_symlink())
        print(f"    pacchetto pronto: {tot / 2**20:.1f} MB")
    with open(A.firma, "w") as fh:
        for f, i in firme:
            fh.write(f"{f}\t{i}\n")
    print(f"  file da firmare ad hoc: {len(firme)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
