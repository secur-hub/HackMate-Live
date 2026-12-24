#!/usr/bin/env python3
"""Quali modi dello schermo accetta il driver KBL di Tahoe con una certa memoria «stolen» (piattaforma 0x59160000).

    modi-kbl.py [DRIVER] [--stolen 19,34] [--bios 32] [--modi 3840x2160,2560x1440,...]

Il controllo è in AppleIntelFramebuffer::ValidateSourceSize, chiamata da validateDetailedTiming per ogni modo che
IOFramebuffer propone (quelli dell'EDID del monitor): un'immagine dello schermo a 32 bit, con le righe allineate a 512
byte, deve stare nella memoria «stolen» di un framebuffer, il numero a +0x14 della voce della piattaforma (34 MB nel
driver così com'è, 19 con la correzione dei 32 MB, memoria-kbl.py):

    ((larghezza x 4 + 511) & ~511) x altezza  <=  stolen

La frequenza non conta: 3840x2160 a 30 Hz pesa come a 60. Se non ci sta, il modo è rifiutato con «Mode is unsupported by
driver: Source size is out of bounds» (registro os_log, non sulla seriale) e macOS non lo prova mai.

All'avvio (FBMemMgr_Init) il driver controlla anche che la memoria che chiede stia in quella riservata dal BIOS:
stolen (una volta sola: la 0x59160000 ha il bit 0x2 delle flag, le altre immagini vanno nella RAM) + fbmem (solo se la
compressione FBC è accesa, bit 0x4 delle flag: spenta per la 0x59160000) + 1 MB per il cursore <= BIOS - 4 KiB.
Se no, panic «minStolenSize <= fStolenMemorySize». Quindi con 32 MB riservati stolen arriva al massimo a 30 MB interi.

Con DRIVER (l'eseguibile di AppleIntelKBLGraphicsFramebuffer, x86_64) si controlla che il driver faccia proprio questo
conto e si legge il valore della voce; senza, si fa solo il conto. Scrive solo nomi e numeri.
"""
import argparse
import importlib.util
import os
import struct
import sys

MiB = 1 << 20
SIMBOLO = b"__ZN21AppleIntelFramebuffer18ValidateSourceSizeEP29IODetailedTimingInformationV2"
INIT = b"__ZN31AppleIntelFramebufferController13FBMemMgr_InitEv"
MODI = ("3840x2160 3440x1440 3840x1600 3200x1800 2880x1800 2560x1600 2560x1440 2560x1080 1920x1200 1920x1080")


def peso(w, h):
    """byte di un'immagine a 32 bit con le righe allineate a 512 byte, come ValidateSourceSize"""
    return ((w * 4 + 0x1FF) & ~0x1FF) * h


def massimo_stolen(bios_mb, fbc=0):
    """MB interi di stolen che passano il controllo di FBMemMgr_Init con questa memoria riservata dal BIOS"""
    return (bios_mb * MiB - 0x1000 - MiB - fbc * MiB) // MiB


def simboli(d):
    """{nome: indirizzo} dalla tabella dei simboli del Mach-O (LC_SYMTAB)"""
    if struct.unpack_from("<II", d) != (0xFEEDFACF, 0x01000007):
        raise SystemExit("modi-kbl: non è un eseguibile Mach-O x86_64")
    p, out = 32, {}
    for _ in range(struct.unpack_from("<I", d, 16)[0]):
        cmd, size = struct.unpack_from("<II", d, p)
        if cmd == 0x2:
            so, n, st, _ = struct.unpack_from("<4I", d, p + 8)
            for k in range(n):
                sx, t, _, _, v = struct.unpack_from("<IBBHQ", d, so + k * 16)
                if t & 0x0E == 0x0E:
                    out[d[st + sx:d.index(b"\0", st + sx)]] = v
        p += size
    return out


def guarda_driver(percorso):
    import capstone
    with open(percorso, "rb") as f:
        d = f.read()
    sym = simboli(d)
    qui = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("memoria_kbl", os.path.join(qui, "memoria-kbl.py"))
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    drv = mk.Driver(d)

    def codice(nome, n):
        if nome not in sym:
            raise SystemExit(f"modi-kbl: manca {nome.decode()} (driver diverso da Tahoe 25G342?)")
        a = sym[nome]
        f, _ = drv.posto(a)
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        return [(i.mnemonic, i.op_str) for i in md.disasm(d[f:f + n], a)]

    ins = codice(SIMBOLO, 0x160)
    testo = [f"{m} {o}" for m, o in ins]
    passi = [any("lea" in t and "*4 + 0x1ff]" in t for t in testo),
             any(t.startswith("and") and "0xfffffe00" in t for t in testo),
             any(t.startswith("imul") for t in testo),
             any(t.startswith("cmp") and "+ 0x14]" in t for t in testo)]
    if not all(passi):
        raise SystemExit("modi-kbl: ValidateSourceSize non fa il conto atteso (driver diverso?)")
    print("ValidateSourceSize: ((larghezza x 4 + 511) & ~511) x altezza <= stolen della piattaforma (+0x14): trovato")
    ini = [f"{m} {o}" for m, o in codice(INIT, 0x580)]
    if any("0x100000" in t and t.startswith("add") for t in ini) and any("0xff800000" in t for t in ini):
        print("FBMemMgr_Init: stolen + (fbmem se FBC) + 1 MB di cursore <= BIOS - 4 KiB: trovato")
    voci = mk.cerca(drv)
    for s in range(1, 34):                       # driver già corretto da memoria-kbl.py
        if voci:
            break
        voci = mk.cerca(drv, s * MiB, None)
    if len(voci) != 1:
        raise SystemExit("modi-kbl: voce 0x59160000 non trovata una volta sola")
    fu, voce = voci[0]
    stolen, fbmem, flag = fu.numero(voce + 0x14), fu.numero(voce + 0x18), fu.numero(voce + 0x60)
    print(f"voce 0x59160000: stolen {stolen / MiB:g} MB, fbmem {fbmem / MiB:g} MB, immagini {fu.numero(voce + 0x10) >> 24},"
          f" flag {flag:#x} (stolen contata {'una volta' if flag & 2 else 'per ogni immagine'},"
          f" FBC {'accesa' if flag & 4 else 'spenta'})")
    return stolen // MiB


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("driver", nargs="?")
    ap.add_argument("--stolen", default="", help="MB, separati da virgole (oltre al valore del driver)")
    ap.add_argument("--bios", type=int, default=32, help="MB riservati dal BIOS (32 sul Latitude 5285)")
    ap.add_argument("--modi", default=MODI.replace(" ", ","))
    a = ap.parse_args()
    valori = [int(x) for x in a.stolen.split(",") if x]
    if a.driver:
        valori.insert(0, guarda_driver(a.driver))
    if not valori:
        valori = [34, 19]
    tetto = massimo_stolen(a.bios)
    print(f"con {a.bios} MB dal BIOS: stolen al massimo {tetto} MB (stolen + 1 MB di cursore <= {a.bios} MB - 4 KiB)")
    print("modo        MiB    " + "  ".join(f"{s:>3} MB" for s in valori))
    for m in a.modi.split(","):
        w, h = (int(x) for x in m.lower().split("x"))
        b = peso(w, h)
        print(f"{m:<10} {b / MiB:6.2f}  " + "  ".join(f"{'sì' if b <= s * MiB else 'no':>6}" for s in valori))
    q = peso(3840, 2160)
    print(f"3840x2160 vuole {q / MiB:.2f} MiB di stolen, più 1 MB di cursore: {(q + MiB) / MiB:.2f} MiB, "
          f"{'più' if q + MiB > a.bios * MiB - 0x1000 else 'meno'} dei {a.bios} MB riservati")


if __name__ == "__main__":
    main()
