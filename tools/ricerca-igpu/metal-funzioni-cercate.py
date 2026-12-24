#!/usr/bin/env python3
"""Come il compilatore degli shader di macOS 27 cerca le funzioni del plugin Intel (AIRNT*) e se le controlla.

Per ogni nome: dove viene cercato, dove finisce l'indirizzo trovato e se, prima di usarlo, si guarda che non sia 0.
Una funzione assente nel plugin e chiamata senza controllo vuol dire un salto all'indirizzo 0.
Rapporto di soli nomi e numeri: niente istruzioni, niente testi.

  metal-funzioni-cercate.py --pezzi27 CARTELLA --plugin libMTLIGCCompilerPlugin.dylib
"""
import argparse, bisect, collections, glob, os, re, shutil, struct, subprocess, sys

import capstone

CS = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)


class MachO:
    def __init__(self, percorso):
        d = open(percorso, "rb").read()
        if d[:4] == b"\xca\xfe\xba\xbe":
            for i in range(struct.unpack(">I", d[4:8])[0]):
                tipo, _, off, dim, _ = struct.unpack(">5I", d[8 + 20 * i:28 + 20 * i])
                if tipo == 0x01000007:
                    d = d[off:off + dim]
                    break
        assert d[:4] == b"\xcf\xfa\xed\xfe", percorso
        self.d, self.nome = d, os.path.basename(percorso)
        self.seg, self.sez, self.sim = [], [], {}
        inizi = None
        p = 32
        for _ in range(struct.unpack_from("<I", d, 16)[0]):
            c, n = struct.unpack_from("<2I", d, p)
            if c == 0x19:
                va, _, fo, fs = struct.unpack_from("<4Q", d, p + 24)
                self.seg.append((va, fo, fs))
                for i in range(struct.unpack_from("<I", d, p + 64)[0]):
                    q = p + 72 + 80 * i
                    a, dim, off = struct.unpack_from("<QQI", d, q + 32)
                    self.sez.append((d[q:q + 16].rstrip(b"\0").decode(), a, dim, off))
            elif c == 2:
                so, ns, sto, sts = struct.unpack_from("<4I", d, p + 8)
                for i in range(ns):
                    x, t, _, _, v = struct.unpack_from("<IBBHQ", d, so + 16 * i)
                    if v and not t & 0xE0 and t & 0x0E == 0x0E:
                        self.sim.setdefault(v, d[sto + x:d.index(b"\0", sto + x)].decode("latin1"))
            elif c == 0x26:
                inizi = struct.unpack_from("<2I", d, p + 8)
            p += n
        self.testo = next(s for s in self.sez if s[0] == "__text")
        f = set(a for a in self.sim if self.testo[1] <= a < self.testo[1] + self.testo[2])
        if inizi and inizi[1]:
            a, v, sh = self.seg[0][0], 0, 0
            for b in d[inizi[0]:inizi[0] + inizi[1]]:
                v |= (b & 127) << sh
                sh += 7
                if not b & 128:
                    if not v:
                        break
                    a += v
                    f.add(a)
                    v = sh = 0
        self.fun = sorted(f)

    def off(self, va):
        for a, fo, fs in self.seg:
            if a <= va < a + fs:
                return va - a + fo

    def funzione(self, va):
        i = bisect.bisect_right(self.fun, va) - 1
        fine = self.testo[1] + self.testo[2]
        if i < 0:
            return self.testo[1], min(fine, self.testo[1] + 4096)
        return self.fun[i], self.fun[i + 1] if i + 1 < len(self.fun) else fine

    def istruzioni(self, a, b):
        o = self.off(a)
        return list(CS.disasm_lite(self.d[o:o + b - a], a))


def leggibile(n):
    if n and n.startswith("__Z") and shutil.which("c++filt"):
        n = subprocess.run(["c++filt", n[1:]], capture_output=True, text=True).stdout.strip()
    return (n or "senza nome")[:110]


def nomi(m):
    return {m_.start(1): m_.group(1).decode() for m_ in re.finditer(rb"\0(AIRNT[A-Za-z0-9_]+)(?=\0)", m.d)}


CAMPO = re.compile(r"qword ptr \[(\w+)(?: \+ (0x[0-9a-f]+|\d+))?\]")


def analizza(m, plugin, uso):
    va = {}
    for o, n in nomi(m).items():
        for a, fo, fs in m.seg:
            if fo <= o < fo + fs:
                va[a + o - fo] = n
    _, ta, td, to = m.testo
    trovati = []
    for r in re.finditer(rb"(?=[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d])", m.d[to:to + td]):
        i = r.start()
        dest = ta + i + 7 + struct.unpack_from("<i", m.d, to + i + 3)[0]
        if dest in va:
            trovati.append((ta + i, va[dest]))
    print(f"\n== {m.nome}: {len(va)} nomi nel testo, {len(trovati)} riferimenti dal codice, "
          f"{len(m.fun)} funzioni, {td} byte di codice")
    esport = {s[1:] for s in m.sim.values() if s.startswith("_AIRNT")}
    campi, righe = {}, collections.Counter()
    for ind, n in sorted(trovati):
        a, b = m.funzione(ind)
        ist = m.istruzioni(a, b)
        k = next((i for i, x in enumerate(ist) if x[0] == ind), None)
        stato, bers = "non seguito", None
        if k is not None:
            c = next((i for i in range(k + 1, min(k + 12, len(ist))) if ist[i][2] == "call"), None)
            if c is not None:
                bers = ist[c][3]
                stato = "chiamata trovata, risultato non seguito"
                for x in ist[c + 1:c + 12]:
                    if x[2] == "test" and x[3] == "rax, rax":
                        stato = "controllato subito"
                        break
                    g = CAMPO.match(x[3])
                    if x[2] == "mov" and g and x[3].endswith(", rax"):
                        v = int(g.group(2) or "0", 0)
                        stato = f"salvato nel campo {v}"
                        campi.setdefault(v, set()).add(n)
                        break
                    if x[2] == "call":
                        break
        righe[f"  {'ASSENTE ' if n not in plugin else 'presente'} {n}: {stato}; "
              f"in «{leggibile(m.sim.get(a))}»; cercatore {bers}{'; anche esportata da qui' if n in esport else ''}"] += 1
    for x, k in sorted(righe.items()):
        print(x + (f"  (x{k})" if k > 1 else ""))
    if not (uso and campi):
        return
    # Uso dei campi salvati, funzione per funzione. Una chiamata [R+48] dove R è appena stato letto da [oggetto+0] è una
    # chiamata virtuale del C++, non una funzione del plugin: si conta a parte.
    print("  -- uso dei campi con le funzioni del plugin (le chiamate virtuali del C++ sono contate a parte)")
    esiti, virtuali = collections.defaultdict(list), collections.Counter()
    for a in m.fun:
        ist = m.istruzioni(*m.funzione(a))
        visti, tabella = set(), set()
        for i, x in enumerate(ist):
            primo = x[3].split(",")[0]
            g = CAMPO.search(x[3])
            v = int(g.group(2) or "0", 0) if g else None
            if g and v in campi and g.group(1) not in ("rip", "rsp", "rbp"):
                if g.group(1) in tabella:
                    virtuali[v] += x[2] in ("call", "jmp", "mov")
                elif x[2] == "cmp" and x[3].endswith(", 0"):
                    visti.add(v)
                elif x[2] in ("call", "jmp"):
                    esiti[v].append((a, v in visti))
                elif x[2] == "mov" and primo.isalnum():
                    for y in ist[i + 1:i + 60]:
                        if y[2] == "test" and y[3] == f"{primo}, {primo}":
                            visti.add(v)
                        elif y[2] in ("call", "jmp") and y[3] == primo:
                            esiti[v].append((a, v in visti))
                            break
                        elif y[2] in ("mov", "lea", "xor", "pop") and y[3].split(",")[0] == primo:
                            break
            if x[2] == "mov" and g and not x[3].startswith("qword") and primo.isalnum():
                (tabella.add if g.group(2) is None and g.group(1) != "rip" else tabella.discard)(primo)
            elif x[2] in ("mov", "lea", "xor", "pop") and primo.isalnum():
                tabella.discard(primo)
            elif x[2] == "call":
                tabella -= {"rax", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11"}
    for v, n in sorted(campi.items()):
        q = "ASSENTE" if n - plugin else "presente"
        print(f"  campo {v} {q} ({', '.join(sorted(n))}): {len(esiti[v])} chiamate, {virtuali[v]} virtuali escluse")
        for (a, ok), k in sorted(collections.Counter(esiti[v]).items()):
            altri = sorted(w for w in campi if w != v and any(b == a for b, _ in esiti[w]))
            print(f"      {'controllata' if ok else 'SENZA CONTROLLO'} x{k} nella funzione n. {m.fun.index(a)}"
                  f"{'; usa anche i campi ' + ', '.join(map(str, altri)) if altri else ''}")


IMM = re.compile(r", (0x[0-9a-f]+|\d+)$")


def versioni(plugin, m):
    """Numeri di versione: quelli che il plugin dichiara e quelli con cui macOS 27 li confronta."""
    print("\n== Versioni: costanti nelle funzioni del plugin")
    pl = MachO(plugin)
    for a, n in sorted(pl.sim.items(), key=lambda x: x[1]):
        if re.search(r"_AIRNTGet(LLVMVersion|Version|SupportedBitcodeVersion|PreferredAIRArch|DefaultArch|VendorName)$", n):
            ist = pl.istruzioni(*pl.funzione(a))
            k = [int(g.group(1), 0) for x in ist if x[2] in ("mov", "movabs", "push") and (g := IMM.search(x[3]))]
            print(f"  {n[1:]}: {len(ist)} istruzioni, costanti {k[:12]}")
    print("== Versioni: costanti confrontate da macOS 27 dopo aver caricato il plugin")
    for a, n in m.sim.items():
        if "airnt6Plugin4load" in n or "BitcodeVersion" in n:
            k = collections.Counter(int(g.group(1), 0) for x in m.istruzioni(*m.funzione(a))
                                    if x[2] == "cmp" and (g := IMM.search(x[3])))
            print(f"  {leggibile(n)}: {sorted(v for v in k if v > 3)[:40]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pezzi27", required=True)
    ap.add_argument("--plugin", required=True)
    a = ap.parse_args()
    r = subprocess.run([shutil.which("llvm-nm") or "llvm-nm", "-gU", "--arch=x86_64h", a.plugin], capture_output=True, text=True)
    if not r.stdout.strip():
        r = subprocess.run(["llvm-nm", "-gU", a.plugin], capture_output=True, text=True)
    plugin = {x.split()[-1][1:] for x in r.stdout.splitlines() if x.split() and x.split()[-1].startswith("_AIRNT")}
    if not plugin:
        sys.exit("funzioni del plugin non lette: " + r.stderr[:200])
    print(f"Plugin Intel: {len(plugin)} funzioni AIRNT esportate")
    for p in sorted(glob.glob(os.path.join(a.pezzi27, "*"))):
        if re.search(r"3202[34].*_MTLCompiler\.dylib|libGPUCompilerImpl|MTLCompilerService$", p):
            m = MachO(p)
            analizza(m, plugin, "GPUCompilerImpl" not in p)
            if "GPUCompilerImpl" in p:
                versioni(a.plugin, m)


if __name__ == "__main__":
    main()
