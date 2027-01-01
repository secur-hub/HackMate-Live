#!/usr/bin/env python3
"""Sottotipo della CPU in macOS 27 sotto Anathema: perché dyld rifiuta il plugin degli shader x86_64h di Tahoe
(«incompatible architecture (have 'x86_64h', need 'x86_64')») anche con un processore Haswell simulato.

Il kernel (XNU, cpuid_set_info) dà ai programmi il sottotipo x86_64h (8) se il processore ha FMA, SSE4.2, MOVBE,
POPCNT, AVX, LZCNT, BMI1, AVX2 e BMI2 (non servono HLE/RTM). dyld legge il sottotipo con host_info(HOST_BASIC_INFO)
e solo con 8 accetta le librerie x86_64h (GradedArchitectures::load_macHaswell), altrimenti solo x86_64.

    sottotipo-cpu.py statico --kernel XKERNEL --dyld DYLD
        quello che si vede nei file senza avviarli: nel kernel se c'è ancora la scelta di x86_64h (argomenti
        -enable_x86_64h/-disable_x86_64h, valore 8 scritto in cpuid_set_info); in dyld se la scelta delle
        architetture chiede il sottotipo al kernel (host_info) e conosce la lista x86_64h. Solo nomi e numeri.
    sottotipo-cpu.py eseguibile-h IN OUT
        copia la parte x86_64 di un eseguibile (singolo o universale) e ne cambia il sottotipo in 8 (x86_64h);
        poi va rifirmato ad hoc (m27aot --sign). Il codice non cambia: serve solo a vedere chi lo rifiuta.
    sottotipo-cpu.py radice CARTELLA
        scrive in CARTELLA (percorsi come nel disco) i servizi di launchd che all'avvio mandano sulla console
        (quindi nel registro seriale) i sysctl del processore, `machine`, `arch` e l'esito dell'avvio dei due
        eseguibili di prova (x86_64 e x86_64h); ogni riga comincia con HMLSOTTOTIPO.
    sottotipo-cpu.py rapporto SERIALE
        dal registro seriale: le righe HMLSOTTOTIPO e le funzioni del processore decodificate.
"""
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys

CPU_TYPE_X86_64 = 0x01000007
CARTELLA = "usr/local/hml-sottotipo"   # nel disco: /usr/local/hml-sottotipo

# funzioni che XNU chiede per x86_64h (osfmk/i386/cpuid.h, CPUID_X86_64_H_*_SUBSET)
F1 = {"FMA": 12 + 32, "SSE4.2": 20 + 32, "MOVBE": 22 + 32, "POPCNT": 23 + 32, "AVX1.0": 28 + 32}
EXT = {"LZCNT": 5 + 32}
L7 = {"BMI1": 3, "AVX2": 5, "BMI2": 8}
L7_ALTRO = {"HLE": 4, "RTM": 11}


def strumento(nome):
    for c in (nome, *(f"/usr/lib/llvm-{v}/bin/{nome}" for v in (20, 19, 18, 17, 16))):
        p = shutil.which(c) or (c if os.path.isfile(c) else None)
        if p:
            return p
    sys.exit(f"manca {nome}")


def fetta_x86_64(d):
    """(inizio, fine) della parte x86_64 di un Mach-O singolo o universale."""
    m = struct.unpack_from(">I", d, 0)[0]
    if m in (0xCAFEBABE, 0xCAFEBABF):
        n = struct.unpack_from(">I", d, 4)[0]
        for i in range(n):
            if m == 0xCAFEBABE:
                t, s, o, z = struct.unpack_from(">5I", d, 8 + 20 * i)[:4]
            else:
                t, s, o, z = struct.unpack_from(">iiQQ", d, 8 + 32 * i)
            if t == CPU_TYPE_X86_64:
                return o, o + z
        sys.exit("nessuna parte x86_64")
    if d[:4] == b"\xcf\xfa\xed\xfe" and struct.unpack_from("<I", d, 4)[0] == CPU_TYPE_X86_64:
        return 0, len(d)
    sys.exit("non è un Mach-O x86_64")


def simboli(nm, path):
    """{nome: indirizzo} e lista ordinata degli indirizzi (per i confini delle funzioni)."""
    r = subprocess.run([nm, "--arch=x86_64", "-n", "--defined-only", path], capture_output=True, text=True)
    tab, ind = {}, []
    for riga in r.stdout.splitlines():
        p = riga.split()
        if len(p) >= 3:
            try:
                a = int(p[0], 16)
            except ValueError:
                continue
            tab.setdefault(p[2], a)
            ind.append(a)
    return tab, sorted(set(ind))


def disassembla(od, path, inizio, fine):
    r = subprocess.run([od, "-d", "--no-show-raw-insn", "--arch-name=x86-64", f"--start-address={inizio:#x}",
                        f"--stop-address={fine:#x}", path], capture_output=True, text=True)
    return [x for x in r.stdout.splitlines() if re.match(r"^\s*[0-9a-f]+:", x)]


def funzione(od, path, tab, ind, nome):
    if nome not in tab:
        return None
    a = tab[nome]
    dopo = [x for x in ind if x > a]
    return disassembla(od, path, a, dopo[0] if dopo else a + 0x2000)


def statico(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--dyld", required=True)
    A = ap.parse_args(argv)
    nm, od = strumento("llvm-nm"), strumento("llvm-objdump")

    print("== kernel (xkernel della chiavetta)")
    k = open(A.kernel, "rb").read()
    print(f"   grandezza {len(k)} byte")
    for s in (b"-enable_x86_64h", b"-disable_x86_64h", b"Unsupported CPU"):
        print(f"   stringa {s.decode()!r}: {'presente' if s in k else 'ASSENTE'}")
    tab, ind = simboli(nm, A.kernel)
    print(f"   simboli: {len(tab)}")
    for f in ("_cpuid_set_info", "_cpuid_cpusubtype", "_cpu_subtype", "_ml_grade_binary", "_grade_binary", "_host_info"):
        print(f"   {f}: {'%#x' % tab[f] if f in tab else 'assente'}")
    ist = funzione(od, A.kernel, tab, ind, "_cpuid_set_info")
    if ist is not None:
        # il sottotipo: il valore 8 (x86_64h) o 3 (x86_64) messo in un registro o scritto in memoria
        g = lambda v: [x for x in ist if re.search(rf"movl\s+\${v},", x)]
        otto, tre = g("0x8"), g("0x3")
        print(f"   _cpuid_set_info: {len(ist)} istruzioni; «movl $8»: {len(otto)}, «movl $3»: {len(tre)}")
        # le tre condizioni: le maschere delle funzioni come costanti (64 bit: ECX nella metà alta)
        imm = [m.group(1).lstrip("0") for x in ist for m in [re.search(r"\$0x([0-9a-f]+)", x)] if m]
        for v, n in (("10d01000", "foglia 1 ECX: FMA|SSE4.2|MOVBE|POPCNT|AVX (0x10d01000)"),
                     ("128", "foglia 7 EBX: BMI1|AVX2|BMI2 (0x128)"),
                     ("2000000000", "foglia 0x80000001 ECX: LZCNT (bit 37 del valore a 64 bit)")):
            print(f"   costante {n}: {'presente' if any(i.startswith(v) and (len(i) == len(v) or set(i[len(v):]) == {'0'}) for i in imm) else 'non vista'}")
    print("== dyld (/usr/lib/dyld del disco)")
    d = open(A.dyld, "rb").read()
    o, f = fetta_x86_64(d)
    s = struct.unpack_from("<I", d, o + 8)[0] & 0xFFFFFF
    print(f"   parte x86_64: sottotipo {s} ({'x86_64h' if s == 8 else 'x86_64'}); grandezza {f - o} byte; universale: {'sì' if o else 'no'}")
    for st in (b"x86_64h", b"dyld_shared_cache_x86_64h", b"incompatible architecture"):
        print(f"   stringa {st.decode()!r}: {'presente' if st in d[o:f] else 'ASSENTE'}")
    tab, ind = simboli(nm, A.dyld)
    print(f"   simboli: {len(tab)}")
    interessanti = sorted(n for n in tab if re.search(r"Haswell|GradedArch|host_info|mach_host_self|currentLoad|currentLaunch", n))
    for n in interessanti[:40]:
        print(f"   simbolo {n}")
    for n in interessanti:
        if re.search(r"currentLoad|currentLaunch", n) and "GradedArch" in n:
            ist = funzione(od, A.dyld, tab, ind, n)
            if ist is None:
                continue
            rif = sorted({m.group(1) for x in ist for m in [re.search(r"<([^>+]+)", x)] if m and ("macHaswell" in m.group(1) or "load_mac" in m.group(1) or "launch_mac" in m.group(1) or "host" in m.group(1))})
            print(f"   {n}: {len(ist)} istruzioni; usa: {', '.join(rif) or '(nessun riferimento riconosciuto)'}")
    return 0


def eseguibile_h(argv):
    src, dst = argv
    d = open(src, "rb").read()
    o, f = fetta_x86_64(d)
    b = bytearray(d[o:f])
    prima = struct.unpack_from("<I", b, 8)[0]
    struct.pack_into("<I", b, 8, prima & 0xFF000000 | 8)
    open(dst, "wb").write(b)
    os.chmod(dst, 0o755)
    print(f"{os.path.basename(dst)}: parte x86_64 di {len(b)} byte, sottotipo {prima:#x} -> {prima & 0xFF000000 | 8:#x}")
    return 0


SCRIPT = r"""#!/bin/sh
# HackMate, ricerca: sottotipo della CPU (tools/ricerca-igpu/sottotipo-cpu.py). Tutto sulla console.
exec >/dev/console 2>&1
D=/usr/local/hml-sottotipo
p() { while IFS= read -r l; do echo "HMLSOTTOTIPO $1 $l"; done; }
for giro in 1 2; do
  echo "HMLSOTTOTIPO inizio giro $giro (pid $$)"
  /usr/sbin/sysctl hw.cputype hw.cpusubtype hw.cpufamily hw.cpu64bit_capable 2>&1 | p sysctl
  /usr/sbin/sysctl machdep.cpu.vendor machdep.cpu.brand_string machdep.cpu.family machdep.cpu.model machdep.cpu.stepping machdep.cpu.signature 2>&1 | p sysctl
  /usr/sbin/sysctl machdep.cpu.features machdep.cpu.leaf7_features machdep.cpu.extfeatures 2>&1 | p sysctl
  /usr/sbin/sysctl machdep.cpu.feature_bits machdep.cpu.leaf7_feature_bits machdep.cpu.extfeature_bits 2>&1 | p sysctl
  /usr/sbin/sysctl hw.optional.avx1_0 hw.optional.avx2_0 hw.optional.bmi1 hw.optional.bmi2 hw.optional.fma hw.optional.hle hw.optional.rtm 2>&1 | p sysctl
  /usr/sbin/sysctl kern.osversion kern.bootargs 2>&1 | p sysctl
  echo "machine: $(/usr/bin/machine 2>&1)" | p comandi
  echo "arch: $(/usr/bin/arch 2>&1)" | p comandi
  echo "uname -m: $(/usr/bin/uname -m 2>&1)" | p comandi
  for e in true-x true-h; do
    out=$("$D/$e" 2>&1); rc=$?
    echo "$e: uscita $rc ${out:+, dice: $out}" | p avvio
  done
  sleep 90
done
echo "HMLSOTTOTIPO fine"
"""


def servizio(etichetta, argomenti):
    return {"Label": etichetta, "ProgramArguments": argomenti, "RunAtLoad": True, "KeepAlive": False,
            "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console"}


def radice(argv):
    r, = argv
    c = os.path.join(r, CARTELLA)
    os.makedirs(c, exist_ok=True)
    with open(os.path.join(c, "prova.sh"), "w") as f:
        f.write(SCRIPT)
    os.chmod(os.path.join(c, "prova.sh"), 0o755)
    # due servizi: uno con la shell (tutto), uno con sysctl da solo (se la shell mancasse); in /Library e in /System
    for base, nome, arg in (
            ("Library/LaunchDaemons", "org.hackmate.sottotipo", ["/bin/sh", "/" + CARTELLA + "/prova.sh"]),
            ("System/Library/LaunchDaemons", "org.hackmate.sottotipo-sysctl",
             ["/usr/sbin/sysctl", "hw.cputype", "hw.cpusubtype", "hw.cpufamily", "machdep.cpu.features",
              "machdep.cpu.leaf7_features", "machdep.cpu.extfeatures", "machdep.cpu.family", "machdep.cpu.model"])):
        os.makedirs(os.path.join(r, base), exist_ok=True)
        with open(os.path.join(r, base, nome + ".plist"), "wb") as f:
            plistlib.dump(servizio(nome, arg), f, fmt=plistlib.FMT_XML)
    for d, _, fs in os.walk(r):
        for x in sorted(fs):
            print("   " + os.path.relpath(os.path.join(d, x), r))
    return 0


def bit(v, n):
    return (v >> n) & 1


def rapporto(argv):
    s, = argv
    righe = [x.rstrip("\n") for x in open(s, encoding="utf-8", errors="replace")]
    mie = [x[x.index("HMLSOTTOTIPO"):] for x in righe if "HMLSOTTOTIPO" in x]
    print(f"== righe HMLSOTTOTIPO: {len(mie)}")
    vista = set()
    for x in mie:
        if x not in vista:
            vista.add(x)
            print("   " + x[:300])
    # anche il servizio che chiama sysctl da solo (righe «hw.cpusubtype: N» senza prefisso)
    sole = [x.strip() for x in righe if re.match(r"^\s*(hw\.cpu|machdep\.cpu\.)", x.strip())]
    if sole:
        print("== sysctl dal servizio senza shell")
        for x in dict.fromkeys(sole):
            print("   " + x[:300])
    tutto = "\n".join(mie + sole)
    m = re.search(r"hw\.cpusubtype:\s*(\d+)", tutto)
    if m:
        v = int(m.group(1))
        print(f"== sottotipo dato dal kernel ai programmi: {v} ({'x86_64h' if v == 8 else 'x86_64 (ARCH1)' if v == 3 else '?'})")
    m = re.search(r"hw\.cpufamily:\s*(-?\d+)", tutto)
    if m:
        v = int(m.group(1)) & 0xFFFFFFFF
        nomi = {0x78ea4fbc: "PENRYN", 0x10b282dc: "HASWELL", 0x582ed09c: "BROADWELL", 0x37fc219f: "SKYLAKE",
                0x0f817246: "KABYLAKE", 0x1cf8a03e: "COMETLAKE", 0x38435547: "ICELAKE"}
        print(f"== cpufamily: {v:#x} ({nomi.get(v, 'altro')})")
    # i valori numerici delle funzioni, se sysctl li dà in esadecimale/decimale (feature_bits)
    for chiave, tab, sposta in (("machdep.cpu.feature_bits", F1, 0), ("machdep.cpu.leaf7_feature_bits", {**L7, **L7_ALTRO}, 0),
                                ("machdep.cpu.extfeature_bits", EXT, 0)):
        m = re.search(re.escape(chiave) + r":\s*(\d+)", tutto)
        if m:
            v = int(m.group(1))
            print(f"== {chiave} = {v:#x}: " + ", ".join(f"{n} {'sì' if bit(v, b) else 'NO'}" for n, b in tab.items()))
    for chiave, nomi in (("machdep.cpu.features", ("FMA", "SSE4.2", "MOVBE", "POPCNT", "AVX1.0")),
                         ("machdep.cpu.leaf7_features", ("BMI1", "AVX2", "BMI2", "HLE", "RTM")),
                         ("machdep.cpu.extfeatures", ("LZCNT",))):
        m = re.search(re.escape(chiave) + r":\s*(.*)", tutto)
        if m:
            parole = set(m.group(1).split())
            print(f"== {chiave}: " + ", ".join(f"{n} {'sì' if n in parole else 'NO'}" for n in nomi))
    return 0


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, argv = sys.argv[1], sys.argv[2:]
    return {"statico": statico, "eseguibile-h": eseguibile_h, "radice": radice, "rapporto": rapporto}[cmd](argv)


if __name__ == "__main__":
    sys.exit(main())
