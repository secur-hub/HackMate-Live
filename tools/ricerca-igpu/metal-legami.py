#!/usr/bin/env python3
"""Metal, fase 1b: quanto è ancora legato alla cache di Tahoe il driver Metal Intel estratto con ipsw?

  metal-legami.py --dylib FILE --cache DSC

Per rendere il file caricabile da dyld fuori dalla cache servono le informazioni di collegamento che la cache ha
tolto (come fa tools/m27/aot/dsc_uncache.py di Anathema per arm64). Qui si conta soltanto:
  - i puntatori nei dati dell'immagine, dalle informazioni di scorrimento (slide info) della cache: quanti puntano
    dentro l'immagine (da ricollocare, rebase) e quanti fuori (da ricollegare a un simbolo, bind);
  - nel codice x86_64: le chiamate e i salti diretti verso altre immagini (la cache toglie i ponti) e gli accessi
    RIP-relativi a indirizzi fuori dall'immagine;
  - i ponti (__stubs) e le tabelle di indirizzi (__got, __la_symbol_ptr) che ipsw ha rimesso.
Scrive solo numeri e nomi di sezioni.
"""
import argparse, glob, os, struct, sys


def segments(data):
    """(nome segmento, nome sezione, indirizzo, grandezza, offset nel file) del Mach-O a 64 bit."""
    ncmds = struct.unpack_from("<I", data, 16)[0]
    off, segs, secs = 32, [], []
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, off)
        if cmd == 0x19:
            name = data[off + 8:off + 24].split(b"\0")[0].decode()
            va, vs, fo, fs = struct.unpack_from("<QQQQ", data, off + 24)
            nsect = struct.unpack_from("<I", data, off + 64)[0]
            segs.append((name, va, vs, fo, fs))
            for i in range(nsect):
                s = off + 72 + i * 80
                sname = data[s:s + 16].split(b"\0")[0].decode()
                addr, ssize = struct.unpack_from("<QQ", data, s + 32)
                soff = struct.unpack_from("<I", data, s + 48)[0]
                secs.append((name, sname, addr, ssize, soff))
        off += size
    return segs, secs


class Cache:
    """Le mappe della cache (principale e sottocache) con le loro informazioni di scorrimento."""

    def __init__(self, path):
        self.maps = []
        for f in sorted(glob.glob(path + "*")):
            if f.endswith((".map", ".atlas")) or ".symbols" in f:
                continue
            with open(f, "rb") as h:
                hd = h.read(0x200)
            if not hd.startswith(b"dyld_v1"):       # per esempio l'indice .a2s che ipsw scrive accanto alla cache
                continue
            magic = hd[:16].split(b"\0")[0].decode(errors="replace")
            # mappingWithSlideOffset / mappingWithSlideCount (dyld 4: 0x138)
            o, c = struct.unpack_from("<II", hd, 0x138)
            with open(f, "rb") as h:
                h.seek(o)
                raw = h.read(c * 56)
            for i in range(c):
                a, s, fo, so, ss = struct.unpack_from("<QQQQQ", raw, i * 56)
                self.maps.append((a, s, fo, f, so, ss))
        self.magic = magic
        self.maps.sort()

    def pointers_in(self, lo, hi):
        """Le posizioni (indirizzo, valore grezzo, versione) dei puntatori tra lo e hi, dalla slide info."""
        out = []
        for a, s, fo, f, so, ss in self.maps:
            if not ss or a >= hi or a + s <= lo:
                continue
            with open(f, "rb") as h:
                h.seek(so)
                si = h.read(ss)
                ver = struct.unpack_from("<I", si, 0)[0]
                if ver == 2:
                    (page_size, starts_off, starts_count, extras_off, extras_count, delta_mask,
                     value_add) = struct.unpack_from("<IIIIIQQ", si, 4)
                    starts = struct.unpack_from(f"<{starts_count}H", si, starts_off)
                    shift = (delta_mask & -delta_mask).bit_length() - 1 - 2
                    for p, st in enumerate(starts):
                        page = a + p * page_size
                        if st == 0x4000 or page + page_size <= lo or page >= hi:      # DYLD_CACHE_SLIDE_PAGE_ATTR_NO_REBASE
                            continue
                        if st & 0x8000:                                                # extras: non gestiti, contati
                            out.append((page, None, "extra"))
                            continue
                        off = (st & 0x3FFF) * 4
                        while True:
                            h.seek(fo + p * page_size + off)
                            raw = struct.unpack("<Q", h.read(8))[0]
                            addr = page + off
                            if lo <= addr < hi:
                                val = raw & ~delta_mask
                                out.append((addr, val + value_add if val else 0, 2))
                            delta = (raw & delta_mask) >> shift
                            if not delta:
                                break
                            off += delta
                elif ver == 3:
                    page_size, starts_count = struct.unpack_from("<II", si, 4)
                    auth_base = struct.unpack_from("<Q", si, 12)[0]
                    starts = struct.unpack_from(f"<{starts_count}H", si, 20)
                    for p, st in enumerate(starts):
                        page = a + p * page_size
                        if st == 0xFFFF or page + page_size <= lo or page >= hi:
                            continue
                        off = st
                        while True:
                            h.seek(fo + p * page_size + off)
                            raw = struct.unpack("<Q", h.read(8))[0]
                            addr = page + off
                            if lo <= addr < hi:
                                out.append((addr, raw & 0x7FFFFFFFFFF, 3))
                            delta = (raw >> 51) & 0x7FF
                            if not delta:
                                break
                            off += delta * 8
                else:
                    out.append((a, None, f"v{ver}"))
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dylib", required=True)
    ap.add_argument("--cache", required=True)
    a = ap.parse_args()
    data = open(a.dylib, "rb").read()
    segs, secs = segments(data)
    # nella cache i segmenti di un'immagine stanno lontani fra loro: si conta per segmento, non da min a max
    ranges = [(s[1], s[1] + s[2]) for s in segs if s[0] != "__LINKEDIT"]
    mine = lambda x: any(a <= x < b for a, b in ranges)
    print("segmenti: " + ", ".join(f"{s[0]} {s[1]:#x} {s[2] // 1024} KiB" for s in segs))
    print("sezioni di collegamento: " + ", ".join(f"{s[0]},{s[1]} {s[3]} byte" for s in secs
                                                    if s[1] in ("__stubs", "__got", "__la_symbol_ptr", "__auth_got",
                                                                "__stub_helper", "__auth_stubs", "__const")))
    c = Cache(a.cache)
    print(f"cache: {c.magic}, {len(c.maps)} mappe")
    ptrs = []
    for s in segs:
        if s[0].startswith("__DATA") or s[0].startswith("__AUTH"):
            ptrs += c.pointers_in(s[1], s[1] + s[2])
    vers = sorted({str(p[2]) for p in ptrs})
    inside = sum(1 for p in ptrs if p[1] and mine(p[1]))
    outside = sum(1 for p in ptrs if p[1] and not mine(p[1]))
    print(f"puntatori nei dati (slide info {', '.join(vers) or '-'}): {len(ptrs)}; dentro l'immagine (rebase) "
          f"{inside}; verso altre immagini (bind) {outside}; nulli o non letti {len(ptrs) - inside - outside}")
    ext = {p[1] for p in ptrs if p[1] and not mine(p[1])}
    print(f"indirizzi diversi fuori dall'immagine (simboli da trovare per i bind): {len(ext)}")
    try:
        import capstone
    except ImportError:
        print("capstone assente: codice non analizzato")
        return
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    calls_out = calls_stub = rip_out = 0
    call_targets, rip_targets = set(), set()
    stubs = [s for s in secs if s[1] in ("__stubs", "__auth_stubs")]
    for sg, sn, addr, size, off in secs:
        if sn != "__text":
            continue
        code = data[off:off + size]
        for ins in md.disasm(code, addr):
            if ins.mnemonic in ("call", "jmp") and ins.operands and ins.operands[0].type == capstone.x86.X86_OP_IMM:
                t = ins.operands[0].imm
                if not mine(t):
                    calls_out += 1
                    call_targets.add(t)
                elif any(s[2] <= t < s[2] + s[3] for s in stubs):
                    calls_stub += 1
            for op in ins.operands:
                if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
                    t = ins.address + ins.size + op.mem.disp
                    if not mine(t):
                        rip_out += 1
                        rip_targets.add(t)
    print(f"codice: chiamate/salti diretti verso altre immagini {calls_out} (da far passare per ponti nuovi); "
          f"chiamate ai ponti dell'immagine {calls_stub}; accessi RIP-relativi fuori dall'immagine {rip_out}")
    print(f"destinazioni diverse: chiamate {len(call_targets)}, accessi RIP-relativi {len(rip_targets)}")


if __name__ == "__main__":
    main()
