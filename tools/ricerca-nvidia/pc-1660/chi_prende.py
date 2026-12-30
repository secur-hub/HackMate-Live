#!/usr/bin/env python3
"""Chi prende le due schede video del PC della prova, letto dagli elenchi dei driver (non serve la scheda).

  chi_prende.py XKC              una collezione di Anathema (elenco nella sua testa, come collezione-anathema.py)
  chi_prende.py KEXT...          cartelle .kext, o cartelle con Info.plist

Esce con 1 se un driver di Anathema, o uno AMD di Apple, può prendere la RX 570 rimasta nello slot (video o audio), o se
nessuno prende la GTX 1660. Il confronto è quello di IOPCIFamily: IOPCIMatch (id della scheda o del produttore),
IOPCIPrimaryMatch, IOPCISecondaryMatch, IOPCIClassMatch e IONameMatch; una voce per IOPCIDevice senza confronti vale per tutte.
AnathemaFB si segnala e basta: chiede ogni scheda video, ma parte solo con anfb=1 (probe_policy.h), che la prova toglie.
"""
import plistlib
import re
import struct
import sys
from pathlib import Path

MAGIC = 0x434B58414E41
# (nome, id, classe, id del sottosistema): quello del sottosistema della RX 570 non si sa, 0 non corrisponde a niente
GTX = ("GTX 1660", 0x218410DE, 0x030000, 0x3FC81458)
AMD = (("RX 570, video", 0x67DF1002, 0x030000, 0), ("RX 570, audio", 0xAAF01002, 0x040300, 0))
CHIAVI = ("IOPCIMatch", "IOPCIPrimaryMatch", "IOPCISecondaryMatch", "IOPCIClassMatch", "IONameMatch")


def uno(testo, valore):
    """«0x67df1002&0xffffffff 0x...»: basta una."""
    for t in str(testo).split():
        v, _, m = t.partition("&")
        if valore and (int(v, 16) ^ valore) & (int(m, 16) if m else 0xFFFFFFFF) == 0:
            return True
    return False


def prende(p, scheda):
    _, ident, classe, sotto = scheda
    if p.get("IOProviderClass") != "IOPCIDevice":
        return False
    if not any(k in p for k in CHIAVI):
        return True
    if "IOPCIMatch" in p and not (uno(p["IOPCIMatch"], ident) or uno(p["IOPCIMatch"], sotto)):
        return False
    if "IOPCIPrimaryMatch" in p and not uno(p["IOPCIPrimaryMatch"], ident):
        return False
    if "IOPCISecondaryMatch" in p and not uno(p["IOPCISecondaryMatch"], sotto):
        return False
    if "IOPCIClassMatch" in p and not uno(p["IOPCIClassMatch"], classe << 8):
        return False
    if "IONameMatch" in p:
        n = p["IONameMatch"]
        nomi = {f"pci{ident & 0xffff:x},{ident >> 16:x}", f"pciclass,{classe:06x}", f"pciclass,{classe >> 8:04x}", "display" if classe >> 16 == 3 else "hdau"}
        return bool(nomi & {str(x).lower() for x in (n if isinstance(n, list) else [n])})
    return True


def elenco(cose):
    if len(cose) == 1 and Path(cose[0]).is_file():
        b = Path(cose[0]).read_bytes()
        w = struct.unpack_from("<8Q", b, 0)
        if w[0] != MAGIC:
            sys.exit("non è una collezione di Anathema")
        return [k for k in plistlib.loads(b[64 + w[3]:64 + w[3] + w[4]].rstrip(b"\0")).get("_PrelinkInfoDictionary", []) if isinstance(k, dict)]
    return [plistlib.loads(next(f for f in (Path(c) / "Contents/Info.plist", Path(c) / "Info.plist") if f.is_file()).read_bytes()) for c in cose]


def main():
    kext = elenco(sys.argv[1:])
    male, gtx = [], []
    for k in kext:
        ident = str(k.get("CFBundleIdentifier", "?"))
        for nome, p in (k.get("IOKitPersonalities") or {}).items():
            if not isinstance(p, dict):
                continue
            if prende(p, GTX):
                gtx.append(ident)
            for s in AMD:
                if not prende(p, s):
                    continue
                nostro = ident.startswith("net.summyt.")
                if ident == "net.summyt.anathema.fb":
                    print(f"nota: {ident} chiede anche la {s[0]}, ma senza anfb=1 rinuncia")
                elif nostro or re.search(r"(?i)\b(amd|ati)|radeon", ident):
                    male.append(f"{ident} ({nome}) prende la {s[0]}")
                else:
                    print(f"nota: {ident} ({nome}), di Apple, può prendere la {s[0]}")
    print(f"{len(kext)} driver letti; la GTX 1660 la chiedono: {', '.join(sorted(set(gtx))) or 'nessuno'}")
    if "net.summyt.anathema.nvclean" not in gtx:
        male.append("NVClean non prende la GTX 1660")
    print("\n".join(f"MALE: {m}" for m in male) or "nessun driver di Anathema prende la RX 570")
    sys.exit(1 if male else 0)


if __name__ == "__main__":
    main()
