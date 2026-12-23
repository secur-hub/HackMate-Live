#!/usr/bin/env python3
"""Riassunto dei lavori sul motore video vcs dal registro del simulatore (igd.log con gt-debug=on).

Per ogni contesto (indirizzo del contesto) quante volte è stato eseguito e quanti comandi; per i comandi MI_* e
MFX/MFC (tipo 3) quante volte compaiono; i registri letti con MI_STORE_REGISTER_MEM e quelli caricati con
MI_LOAD_REGISTER_MEM, i MI_CONDITIONAL_BATCH_BUFFER_END e i MI_SEMAPHORE_WAIT; poi i comandi della prima esecuzione
del contesto eseguito più volte (di solito il codificatore). Solo numeri: nessun dato dell'immagine.
Uso: riassumi-vcs.py igd.log [MOTORE] (vcs, predefinito, oppure rcs, bcs, vcs2, vecs)
"""
import collections
import re
import sys

MI = {0x00: "NOOP", 0x02: "USER_INTERRUPT", 0x0A: "BATCH_BUFFER_END", 0x1A: "MATH", 0x1C: "SEMAPHORE_WAIT",
      0x20: "STORE_DATA_IMM", 0x21: "STORE_DATA_INDEX", 0x22: "LOAD_REGISTER_IMM", 0x24: "STORE_REGISTER_MEM",
      0x26: "FLUSH_DW", 0x29: "LOAD_REGISTER_MEM", 0x2A: "LOAD_REGISTER_REG", 0x2F: "ATOMIC", 0x31: "BATCH_BUFFER_START",
      0x36: "CONDITIONAL_BATCH_BUFFER_END", 0x13: "SEMAPHORE_SIGNAL", 0x12: "?0x12", 0x28: "REPORT_PERF_COUNT",
      0x04: "ARB_ON_OFF", 0x05: "ARB_CHECK", 0x08: "SUSPEND_FLUSH", 0x0B: "TOPOLOGY_FILTER", 0x03: "WAIT_FOR_EVENT"}


def main():
    path = sys.argv[1]
    eng = sys.argv[2] if len(sys.argv) > 2 else "vcs"
    ctx_re = re.compile(r"hml-igd: gt: (\w+): contesto (0x[0-9a-f]+) modo (\d+), anello \S+ head \S+ tail \S+ \((\d+) comandi\)")
    cmd_re = re.compile(r"hml-igd: gt:   (anello|batch)\[(\d+)\] ((?:[0-9a-f]{8} ?){6})")
    st_re = re.compile(r"hml-igd: gt:   scrivo ([0-9a-f]{8})(\+?) a (0x[0-9a-f]+)")
    runs = collections.Counter()
    cmds = collections.Counter()
    ops = collections.defaultdict(collections.Counter)
    srm = collections.defaultdict(collections.Counter)
    lrm = collections.defaultdict(collections.Counter)
    cond = collections.defaultdict(collections.Counter)
    stores = collections.defaultdict(collections.Counter)
    first = {}
    cur = None
    with open(path, "rb") as f:
        for raw in f:
            line = raw.decode("ascii", "replace").rstrip("\n")
            m = ctx_re.search(line)
            if m:
                cur = m.group(2) if m.group(1) == eng else None
                if cur:
                    runs[cur] += 1
                    cmds[cur] += int(m.group(4))
                    if runs[cur] == 1:
                        first[cur] = [line[line.find("gt:"):]]
                continue
            if not cur:
                continue
            if "hml-igd: gt: " in line and ": contesto " not in line and "CSB" not in line:
                pass
            m = cmd_re.search(line)
            if m:
                d = [int(x, 16) for x in m.group(3).split()]
                h = d[0]
                t = h >> 29
                if t == 0:
                    op = (h >> 23) & 0x3F
                    name = MI.get(op, f"MI 0x{op:02x}")
                    ops[cur][name] += 1
                    if op == 0x24:
                        srm[cur][f"{d[1] & 0x7FFFFC:#07x}"] += 1
                    elif op == 0x29:
                        lrm[cur][f"{d[1] & 0x7FFFFC:#07x}"] += 1
                    elif op == 0x36:
                        cond[cur][f"dato {d[1]:#010x} maschera {'sì' if h & (1 << 19) else 'no'}"] += 1
                elif t == 3:
                    ops[cur][f"tipo3 {h >> 16:#06x}"] += 1
                elif t == 2:
                    ops[cur]["2D"] += 1
                else:
                    ops[cur][f"tipo{t}"] += 1
            else:
                m = st_re.search(line)
                if m:
                    stores[cur][m.group(1) + m.group(2)] += 1
            if runs[cur] == 1 and len(first[cur]) < 160 and "hml-igd: gt" in line:
                first[cur].append(line[line.find("gt:"):])
    print(f"motore {eng}: {len(runs)} contesti diversi, {sum(runs.values())} esecuzioni, {sum(cmds.values())} comandi dell'anello")
    for c, n in runs.most_common(8):
        print(f"- contesto {c}: {n} esecuzioni, {cmds[c]} comandi dell'anello")
        print("    comandi:", ", ".join(f"{k} {v}" for k, v in ops[c].most_common(24)))
        if srm[c]:
            print("    STORE_REGISTER_MEM dai registri:", ", ".join(f"{k} {v}" for k, v in srm[c].most_common(20)))
        if lrm[c]:
            print("    LOAD_REGISTER_MEM nei registri:", ", ".join(f"{k} {v}" for k, v in lrm[c].most_common(20)))
        if cond[c]:
            print("    CONDITIONAL_BATCH_BUFFER_END:", ", ".join(f"{k} {v}" for k, v in cond[c].most_common(8)))
        if stores[c]:
            print("    valori scritti in memoria:", ", ".join(f"{k} {v}" for k, v in stores[c].most_common(12)))
    if runs:
        c = runs.most_common(1)[0][0]
        print(f"prima esecuzione del contesto {c} (al massimo 160 righe):")
        for l in first[c]:
            print("   ", l[:200])


if __name__ == "__main__":
    main()
