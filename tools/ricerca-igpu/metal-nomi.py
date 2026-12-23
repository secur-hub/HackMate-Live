#!/usr/bin/env python3
"""Metal, fase 1c: a quali simboli di quali librerie puntano i legami esterni del driver Metal Intel estratto, ed
esistono ancora in macOS 27?

  metal-nomi.py --dylib FILE --cache DSC --tree DIR [--tree27 DIR]

  --dylib   il driver estratto con ipsw (indirizzi della cache di Tahoe)
  --cache   la cache x86_64h di Tahoe (per i puntatori, dalla slide info v2)
  --tree    tutte le immagini di quella cache estratte (ipsw dyld extract --all): indirizzi e simboli di ognuna
  --tree27  le immagini di macOS 27 che servono (estratte dalla cache Rosetta), per controllare i nomi

Come tools/m27/aot/dsc_uncache.py di Anathema (Index.owner/symbol): per ogni indirizzo esterno la libreria che lo
contiene e il simbolo esportato più vicino (con lo scarto). Solo testo; con --json scrive l'elenco per la fase 2.
"""
import argparse, bisect, collections, json, os, struct, sys

import importlib.util
_spec = importlib.util.spec_from_file_location("legami", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                     "metal-legami.py"))
leg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(leg)

LC_SYMTAB, LC_ID_DYLIB, LC_REEXPORT = 0x2, 0xd, 0x8000001f


def load_cmds(d):
    n = struct.unpack_from("<I", d, 16)[0]
    o, out = 32, []
    for _ in range(n):
        c, sz = struct.unpack_from("<II", d, o)
        out.append((o, c, sz))
        o += sz
    return out


def segments(d):
    out = []
    for o, c, _ in load_cmds(d):
        if c == 0x19:
            name = d[o + 8:o + 24].split(b"\0")[0].decode()
            va, vs = struct.unpack_from("<QQ", d, o + 24)
            out.append((name, va, vs))
    return out


def sections(d):
    """(segmento, sezione, indirizzo, grandezza, offset nel file)"""
    out = []
    for o, c, _ in load_cmds(d):
        if c == 0x19:
            seg = d[o + 8:o + 24].split(b"\0")[0].decode()
            for i in range(struct.unpack_from("<I", d, o + 64)[0]):
                q = o + 72 + i * 80
                addr, size = struct.unpack_from("<QQ", d, q + 32)
                out.append((seg, d[q:q + 16].split(b"\0")[0].decode(), addr, size,
                            struct.unpack_from("<I", d, q + 48)[0]))
    return out


def dylib_name(d, cmd):
    for o, c, _ in load_cmds(d):
        if c == cmd:
            return d[o + struct.unpack_from("<I", d, o + 8)[0]:].split(b"\0")[0].decode()
    return None


class Index:
    def __init__(self, root):
        self.root, self.ranges, self.files, self.exp, self.secs = root, [], {}, {}, []
        for dp, _, fs in os.walk(root):
            for f in fs:
                p = os.path.join(dp, f)
                try:
                    with open(p, "rb") as h:
                        hd = h.read(0x10000)
                except OSError:
                    continue
                if len(hd) < 32 or struct.unpack_from("<I", hd, 0)[0] != 0xFEEDFACF:
                    continue
                try:
                    name = dylib_name(hd, LC_ID_DYLIB) or "/" + os.path.relpath(p, root)
                    reexp = [hd[o + struct.unpack_from("<I", hd, o + 8)[0]:].split(b"\0")[0].decode()
                             for o, c, _ in load_cmds(hd) if c == LC_REEXPORT]
                    self.files[name] = (p, reexp)
                    for sname, va, vs in segments(hd):
                        if vs and sname != "__LINKEDIT":
                            self.ranges.append((va, va + vs, name, sname))
                    for seg, sec, va, vs, fo in sections(hd):
                        if vs:
                            self.secs.append((va, va + vs, name, seg + "," + sec, p, fo))
                except (struct.error, ValueError):
                    continue
        self.ranges.sort()
        self.starts = [r[0] for r in self.ranges]
        self.secs.sort()
        self.sstarts = [r[0] for r in self.secs]

    def section(self, a):
        """(immagine, segmento,sezione, è una stringa C) dell'indirizzo a"""
        i = bisect.bisect_right(self.sstarts, a) - 1
        if i < 0 or not self.secs[i][0] <= a < self.secs[i][1]:
            return None
        lo, hi, img, sec, path, fo = self.secs[i]
        try:
            with open(path, "rb") as h:
                h.seek(fo + a - lo)
                b = h.read(128)
        except OSError:
            b = b""
        z = b.find(b"\0")
        text = z > 0 and all(32 <= x < 127 for x in b[:z])
        return img, sec, text

    def owner(self, a):
        i = bisect.bisect_right(self.starts, a) - 1
        if i >= 0 and self.ranges[i][0] <= a < self.ranges[i][1]:
            return self.ranges[i][2], self.ranges[i][3]
        return None, None

    def syms(self, name):
        if name not in self.exp:
            d = open(self.files[name][0], "rb").read()
            out = []
            for o, c, _ in load_cmds(d):
                if c == LC_SYMTAB:
                    so, ns, st, _ = struct.unpack_from("<IIII", d, o + 8)
                    for i in range(ns):
                        strx, ty, _, _, val = struct.unpack_from("<IBBHQ", d, so + i * 16)
                        if ty & 0xE0 == 0 and ty & 1 and ty & 0xE == 0xE:       # esterno e definito in una sezione
                            out.append((val, d[st + strx:d.index(b"\0", st + strx)].decode()))
            self.exp[name] = sorted(set(out))
        return self.exp[name]

    def symbol(self, a):
        img, seg = self.owner(a)
        if not img:
            return None, "nessuna immagine"
        ss = self.syms(img)
        i = bisect.bisect_right(ss, (a, "\uffff")) - 1
        if i < 0:
            return None, "nessun simbolo"
        j = i
        while j > 0 and ss[j - 1][0] == ss[i][0]:
            j -= 1
        name = min((n for _, n in ss[j:i + 1]), key=lambda n: (n.startswith("__"), len(n)))
        add = a - ss[i][0]
        if add and seg == "__TEXT":
            return None, "a metà di una funzione"
        if add >= 0x10000:
            return None, "lontano da ogni simbolo"
        return (img, name, add), None

    def has(self, name, sym, seen=None):
        seen = seen if seen is not None else set()
        if name in seen or name not in self.files:
            return False
        seen.add(name)
        if any(n == sym for _, n in self.syms(name)):
            return True
        return any(self.has(r, sym, seen) for r in self.files[name][1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dylib", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--tree", required=True)
    ap.add_argument("--tree27")
    ap.add_argument("--json")
    a = ap.parse_args()
    data = open(a.dylib, "rb").read()
    segs, _ = leg.segments(data)
    ranges = [(s[1], s[1] + s[2]) for s in segs if s[0] != "__LINKEDIT"]
    mine = lambda x: any(lo <= x < hi for lo, hi in ranges)
    c = leg.Cache(a.cache)
    ptrs = []
    for s in segs:
        if s[0].startswith("__DATA"):
            ptrs += c.pointers_in(s[1], s[1] + s[2])
    idx = Index(a.tree)
    print(f"immagini di Tahoe indicizzate: {len(idx.files)}")
    ext = [(p[0], p[1]) for p in ptrs if p[1] and not mine(p[1])]
    found, why, libs = {}, collections.Counter(), collections.Counter()
    for where, t in ext:
        if t in found:
            continue
        r, reason = idx.symbol(t)
        found[t] = r
        if r:
            libs[r[0]] += 1
        else:
            why[reason] += 1
    ok = sum(1 for v in found.values() if v)
    print(f"indirizzi esterni diversi: {len(found)}; con un nome {ok}; senza {len(found) - ok}")
    for k, v in why.most_common():
        print(f"  senza nome, {k}: {v}")
    where = collections.Counter()
    for t, r in found.items():
        if r:
            continue
        sct = idx.section(t)
        where[(sct[0].split("/")[-1], sct[1], "stringa" if sct[2] else "dati") if sct else ("?", "?", "?")] += 1
    print("  dove cadono quelli senza nome (immagine, sezione, contenuto):")
    for (img, sec, kind), v in where.most_common(25):
        print(f"    {v:5}  {img}  {sec}  {kind}")
    with_add = sum(1 for v in found.values() if v and v[2])
    print(f"  con scarto dal simbolo (simbolo+N): {with_add}")
    print("librerie a cui il driver è legato (indirizzi diversi):")
    for k, v in libs.most_common():
        print(f"  {v:5}  {k}")
    if a.tree27:
        idx27 = Index(a.tree27)
        print(f"immagini di macOS 27 indicizzate: {len(idx27.files)}")
        miss = collections.Counter()
        names = {(v[0], v[1]) for v in found.values() if v}
        for img, sym in sorted(names):
            if img not in idx27.files:
                miss[f"libreria assente: {img}"] += 1
            elif not idx27.has(img, sym):
                miss[img] += 1
                if sum(miss.values()) <= 40:
                    print(f"  manca in macOS 27: {sym} ({img})")
        print(f"nomi controllati in macOS 27: {len(names)}; mancanti {sum(miss.values())}")
        for k, v in miss.most_common(20):
            print(f"  {v:5}  {k}")
    if a.json:
        out = {"rebase": [w for w, t in ((p[0], p[1]) for p in ptrs if p[1]) if mine(t)],
               "bind": [[w, *found[t]] for w, t in ext if found.get(t)],
               "senza_nome": [[w, t] for w, t in ext if not found.get(t)]}
        json.dump(out, open(a.json, "w"))


main()
