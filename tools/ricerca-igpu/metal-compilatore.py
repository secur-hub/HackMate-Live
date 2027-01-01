#!/usr/bin/env python3
"""Metal: da cosa dipende il compilatore degli shader Intel di Tahoe (AppleIntelGraphicsShared.bundle)?

  metal-compilatore.py --dir CARTELLA_CON_LE_LIBRERIE [--cache27 DIR --dsc CARTELLA_CACHE_DYLIB] [--servizio FILE]

MTLCompilerService (macOS 27) carica libMTLIGCCompilerPlugin.dylib, che usa libigc.dylib. Qui, per ogni libreria:
comandi di caricamento, librerie richieste con le versioni, percorsi @rpath, firma (tipo e opzioni), funzioni
esportate, e i simboli presi da fuori, divisi per libreria. Per quelli di LLVM (C++) si contano le classi: le
strutture interne di LLVM cambiano da una versione all'altra anche quando i nomi restano uguali.
Con --cache27 (cache x86_64 di macOS 27, letta con dsc.py di hao) confronta le funzioni AIRNT* che il compilatore di
macOS 27 nomina con quelle che la libreria Intel esporta: chiamarne una che manca vuol dire saltare all'indirizzo 0.
--servizio: il programma MTLCompilerService di macOS 27 (processore, librerie, firma).
Scrive solo nomi e numeri, mai istruzioni. Vuole llvm-nm e llvm-cxxfilt.
"""
import argparse, collections, glob, mmap, os, re, shutil, struct, subprocess, sys

COMANDI = {0xc: "richiede", 0x80000018: "richiede (debole)", 0x8000001f: "riesporta", 0xd: "nome proprio",
           0x20: "richiede (ritardata)", 0x8000001c: "rpath"}
OPZIONI = {0x2: "adhoc", 0x100: "hard", 0x200: "kill", 0x800: "restrict", 0x2000: "library-validation",
           0x10000: "runtime", 0x20000: "linker-signed"}


ESPORTATI = set()   # le funzioni esportate da libMTLIGCCompilerPlugin


def strumento(nome):
    if shutil.which(nome):
        return nome
    v = sorted(glob.glob(f"/usr/bin/{nome}-*") + glob.glob(f"/usr/lib/llvm-*/bin/{nome}"))
    if not v:
        sys.exit(f"manca {nome}")
    return v[-1]


def x86(dati):
    """La parte x86_64(h) di un file universale, o il file stesso."""
    if dati[:4] == b"\xca\xfe\xba\xbe":
        n = struct.unpack_from(">I", dati, 4)[0]
        for i in range(n):
            cpu, sub, off, size, _ = struct.unpack_from(">5I", dati, 8 + i * 20)
            if cpu == 0x1000007:
                return dati[off:off + size]
    return dati if dati[:4] == b"\xcf\xfa\xed\xfe" else None


def ver(v):
    return f"{v >> 16}.{v >> 8 & 255}.{v & 255}"


def firma(b):
    """Tipo e opzioni della firma (niente certificati, solo se ci sono)."""
    if struct.unpack_from(">I", b, 0)[0] != 0xfade0cc0:
        return "illeggibile"
    r = []
    for i in range(struct.unpack_from(">I", b, 8)[0]):
        tipo, off = struct.unpack_from(">II", b, 12 + i * 8)
        magic, lung = struct.unpack_from(">II", b, off)
        if magic == 0xfade0c02:
            versione, flags, _, ident = struct.unpack_from(">IIII", b, off + 8)
            nome = b[off + ident:b.index(b"\0", off + ident)].decode()
            piatt = b[off + 38]
            opz = [n for k, n in OPZIONI.items() if flags & k] or ["nessuna"]
            r.append(f"{nome}, opzioni {'+'.join(opz)}, piattaforma {piatt}")
        elif magic == 0xfade0b01:
            r.append("firmata da un certificato" if lung > 8 else "senza certificato")
    return "; ".join(r)


def comandi(d):
    off = 32
    for _ in range(struct.unpack_from("<I", d, 16)[0]):
        cmd, size = struct.unpack_from("<II", d, off)
        if cmd in COMANDI:
            s = struct.unpack_from("<I", d, off + 8)[0]
            t = d[off + s:off + size].split(b"\0")[0].decode()
            if cmd != 0x8000001c:
                _, cur, comp = struct.unpack_from("<III", d, off + 12)
                t += f"  (versione {ver(cur)}, compatibile {ver(comp)})"
            print(f"  {COMANDI[cmd]}: {t}")
        elif cmd == 0x32:
            p, minimo, sdk = struct.unpack_from("<III", d, off + 8)
            print(f"  costruita per: piattaforma {p}, minimo {ver(minimo)}, sdk {ver(sdk)}")
        elif cmd == 0x2a:
            v = struct.unpack_from("<Q", d, off + 8)[0]
            print(f"  versione del sorgente: {v >> 40}.{v >> 30 & 1023}.{v >> 20 & 1023}")
        elif cmd == 0x1d:
            o, n = struct.unpack_from("<II", d, off + 8)
            print(f"  firma: {firma(d[o:o + n])}")
        off += size


def nm(percorso, *opz):
    r = subprocess.run([strumento("llvm-nm"), *opz, percorso], capture_output=True, text=True, timeout=300)
    if r.returncode:
        print(f"  llvm-nm: errore {r.stderr.strip()[:200]}")
    return r.stdout.splitlines()


def leggibili(nomi):
    r = subprocess.run([strumento("llvm-cxxfilt"), "--no-strip-underscore"], input="\n".join(n[1:] for n in nomi),
                       capture_output=True, text=True, timeout=300)
    return r.stdout.splitlines()


def classe(nome):
    nome = re.sub(r"^(vtable|typeinfo( name)?|guard variable|non-virtual thunk) (for|to) ", "", nome)
    m = re.search(r"(llvm(?:::[A-Za-z_0-9]+)+)", nome.split("(")[0])
    if not m:
        return nome.split("(")[0][:60]
    p = m.group(1).split("::")
    return "::".join(p[:-1]) if len(p) > 2 else m.group(1)


def libreria(p):
    d = x86(open(p, "rb").read())
    print(f"\n== {os.path.basename(p)} ({os.path.getsize(p)} byte)")
    if d is None:
        print("  non è un file Mach-O x86_64")
        return
    print(f"  processore: {'x86_64h (Haswell e successivi)' if struct.unpack_from('<I', d, 8)[0] & 0xffffff == 8 else 'x86_64'}")
    comandi(d)
    esp = [r.split()[-1] for r in nm(p, "--defined-only", "--extern-only", "--no-sort") if r.split()]
    c = [n for n in esp if not n.startswith(("__Z", "___"))]
    print(f"  esportati: {len(esp)}; in C: {len(c)}: {', '.join(sorted(c)[:60])}")
    if "CompilerPlugin" in p:
        ESPORTATI.update(n[1:] for n in esp)
    perc = sorted({x.decode() for x in re.findall(rb"[A-Za-z0-9_@./-]*/[A-Za-z0-9_@./-]+\.(?:dylib|bundle|split|framework)", d)
                   if b"AppleInternal" not in x})
    print(f"  file nominati: {', '.join(perc) or 'nessuno'}")
    da = collections.defaultdict(list)
    for r in nm(p, "-m", "--undefined-only"):
        m = re.search(r"external (\S+)(?: \(from ([^)]+)\))?", r)
        if m:
            da[m.group(2) or "?"].append((m.group(1), "weak" in r))
    print(f"  presi da fuori: {sum(map(len, da.values()))}")
    for lib, nomi in sorted(da.items(), key=lambda x: -len(x[1])):
        solo = [n for n, _ in nomi]
        print(f"    {lib}: {len(nomi)}, deboli {sum(w for _, w in nomi)}")
        if re.search(r"LLVM|GPUCompiler|MTLCompiler|igc|IGC|ISA", lib):
            cl = collections.Counter(classe(n) if n.startswith("llvm") or "llvm::" in n else "(in C) " + n
                                     for n in leggibili(solo))
            for k, n in cl.most_common(60):
                print(f"        {n:3d}  {k}")


def _fine(c, inizio, file):
    return next(e - s for s, e, f, *_ in c.mappings if s == inizio and f == file)


def confronto(cartella, strumento_hao):
    sys.path.insert(0, strumento_hao)
    import dsc
    c = dsc.Cache(cartella, "x86_64")
    print("\n== Compilatori nella cache x86_64 di macOS 27")
    for _, nome in c.image_list:
        if re.search(r"MTLCompiler|GPUCompiler|IGC|/Metal$", nome):
            print(f"  {nome}")
    print("\n== Il compilatore di macOS 27 (cache x86_64) e le funzioni AIRNT*")
    chiesti = {}
    for _, nome in c.image_list:
        if not re.search(r"/(MTLCompiler|GPUCompiler)\.framework/", nome):
            continue
        im = c.image(nome)
        s = im.section("__cstring", "__TEXT")
        testo = c.read(s.addr, s.size) if s and s.size else b""
        # senza trattino basso davanti: sono i nomi cercati con dlsym, non i simboli della libreria stessa
        n = {x.decode() for x in testo.split(b"\0") if re.fullmatch(rb"AIRNT[A-Za-z0-9_]+", x)}
        breve = nome.split("PrivateFrameworks/")[-1]
        propri = sum(e.startswith("_AIRNT") for e in im.exports())
        print(f"  {breve}: nomi AIRNT cercati {len(n)}, esportati {propri}")
        for x in n:
            chiesti.setdefault(x, []).append(breve)
    # la cache può unire le stringhe uguali di più librerie: si guarda anche dappertutto
    ovunque = collections.defaultdict(set)
    for inizio, _, file, off, *_ in c.mappings:
        with open(os.path.join(cartella, file), "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            fine = off + _fine(c, inizio, file)
            for r in re.finditer(rb"\0(AIRNT[A-Za-z0-9_]+)(?=\0)", m):
                if off <= r.start(1) < fine:
                    try:
                        im = c.image_at(inizio + r.start(1) - off)
                    except Exception:
                        im = None
                    ovunque[r.group(1).decode()].add(os.path.basename(im.path) if im else "fuori dalle librerie")
    dove = collections.Counter(x for v in ovunque.values() for x in v)
    print(f"  in tutta la cache: {len(ovunque)} nomi AIRNT cercati; dove: "
          + ", ".join(f"{k} {n}" for k, n in dove.most_common(12)))
    for x in sorted(set(ovunque) - set(chiesti)):
        print(f"    solo altrove: {x}  ({', '.join(sorted(ovunque[x]))}){'' if x in ESPORTATI else '  <- assente nella libreria Intel'}")
    print(f"  chiesti da macOS 27: {len(chiesti)}; esportati dalla libreria Intel: "
          f"{sum(e.startswith('AIRNT') for e in ESPORTATI)}")
    manca = sorted(set(chiesti) - ESPORTATI)
    print(f"  CHIESTI MA ASSENTI nella libreria Intel: {len(manca)}")
    for x in manca:
        print(f"    {x}  ({', '.join(chiesti[x])})")
    print("  esportati ma non chiesti: " + (", ".join(sorted(e for e in ESPORTATI - set(chiesti) if e[0] == "A")) or "nessuno"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--cache27")
    ap.add_argument("--dsc")
    ap.add_argument("--servizio")
    a = ap.parse_args()
    f = [os.path.join(r, x) for r, _, n in os.walk(a.dir) for x in n if x.endswith(".dylib")]
    if not f:
        sys.exit("nessuna libreria")
    for p in sorted(f):
        libreria(p)
    if a.servizio:
        libreria(a.servizio)
    if a.cache27:
        confronto(a.cache27, a.dsc)


if __name__ == "__main__":
    main()
