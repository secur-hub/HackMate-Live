#!/usr/bin/env python3
"""Dove va il tempo di un programma Windows mentre si avvia, dai campioni di «sample» di macOS.
  profilo.py CAMPIONI.txt [MODULI.txt|-] [CARTELLA_WINE]
MODULI.txt viene da moduli.exe (base misura nome): serve a dare un nome alle librerie di Windows, che sample vede solo come indirizzi.
Per ogni filo che lavora: quanto tempo nelle librerie di Windows, nei pezzi Unix di Wine, in macOS, in attesa di wineserver,
in attesa di altro. Poi le librerie e le funzioni Unix con più campioni. Solo nomi e numeri."""
import re, sys, os, struct, bisect, collections
MOTORE = None

riga = re.compile(r'^(\s*[+!|:\s]*?)(\d+)\s+(.*)$')
FERMO = re.compile(r'^(mach_msg\w*|semaphore_\w*wait|__psynch_\w*wait|__workq_kernreturn|kevent\w*|__select|__semwait\w*|poll|__sigsuspend|__wait4|__ulock_wait\w*|__pselect|__recvmsg|__read_nocancel|read|__recvfrom|write|__sendmsg|__write_nocancel|pread|__accept)\b')
SERVER = ('server_call', 'wine_server_call', 'wait_reply', 'read_reply_data', 'send_request', 'server_select', 'server_wait')

def moduli(f):
    m = []
    for l in open(f, errors='replace'):
        p = l.split(None, 2)
        if len(p) == 3:
            try: m.append((int(p[0], 16), int(p[1], 16), p[2].strip().lower()))
            except ValueError: pass
    return sorted(m)

ESPORTATE = {}
def esportate(nome):
    """Le funzioni esportate da una libreria di Wine del motore: [(rva, nome)] in ordine."""
    if nome in ESPORTATE: return ESPORTATE[nome]
    r = []
    for d in ('x86_64-windows', 'i386-windows'):
        f = os.path.join(MOTORE, 'lib', 'wine', d, nome) if MOTORE else ''
        if not f or not os.path.isfile(f): continue
        try:
            b = open(f, 'rb').read(); pe = struct.unpack_from('<I', b, 0x3c)[0]; magia = struct.unpack_from('<H', b, pe + 24)[0]
            dd = pe + 24 + (112 if magia == 0x20b else 96); erva, _ = struct.unpack_from('<II', b, dd)
            nsez = struct.unpack_from('<H', b, pe + 6)[0]; sez = pe + 24 + struct.unpack_from('<H', b, pe + 20)[0]
            tab = [struct.unpack_from('<IIII', b, sez + 40 * i + 8) for i in range(nsez)]   # vsize, va, rawsize, rawptr
            def off(rva):
                for vs, va, rs, rp in tab:
                    if va <= rva < va + max(vs, rs): return rva - va + rp
                return None
            e = off(erva)
            if not erva or e is None: break
            nf, nn, af, an, ao = struct.unpack_from('<IIIII', b, e + 20)
            funz = [struct.unpack_from('<I', b, off(af) + 4 * i)[0] for i in range(nf)]
            for i in range(nn):
                p = struct.unpack_from('<I', b, off(an) + 4 * i)[0]; o = struct.unpack_from('<H', b, off(ao) + 2 * i)[0]
                q = off(p); r.append((funz[o], b[q:b.index(b'\0', q)].decode('latin1')))
            r.sort(); break
        except Exception: r = []
    ESPORTATE[nome] = r; return r

def dove(testo, mod):
    m = re.search(r'\(in ([^)]*)\)', testo); b = m.group(1) if m else '?'
    if b != '<unknown binary>': return b, testo.split('  (in')[0].strip()
    a = re.search(r'\[(0x[0-9a-f]+)', testo)
    if a:
        x = int(a.group(1), 16)
        for base, n, nome in mod:
            if base <= x < base + n:
                e = esportate(nome); i = bisect.bisect_right(e, (x - base, '\xff')) - 1
                return nome, ('%s!%s+%x' % (nome, e[i][1], x - base - e[i][0])) if i >= 0 else '%s+%x' % (nome, x - base)
    return 'windows?', '?'

def leggi(f, mod):
    """I fili del «Call graph»: per ognuno l'elenco dei nodi [profondità, campioni, testo, antenati]."""
    fili = collections.OrderedDict(); pila = []; dentro = False; filo = None
    for l in open(f, errors='replace'):
        if l.startswith('Call graph:'): dentro = True; continue
        if not dentro: continue
        if l.startswith('Total number'): break
        m = riga.match(l.rstrip('\n'))
        if not m: continue
        prof, n, testo = len(m.group(1)), int(m.group(2)), m.group(3)
        if testo.startswith('Thread_'):
            filo = testo.split()[0] + (' (principale di macOS)' if 'main-thread' in testo else ''); fili[filo] = []; pila = []; continue
        if filo is None: continue
        while pila and pila[-1][0] >= prof: pila.pop()
        fili[filo].append([prof, n, testo, [p[1].split('  (in')[0].strip() for p in pila], [p[1] for p in pila]])
        pila.append((prof, testo))
    return fili

def conta(fili, mod):
    out = {}
    for filo, nodi in fili.items():
        # tempo proprio = campioni del nodo meno quelli dei figli diretti
        figli = collections.Counter()
        st = []
        for i, nd in enumerate(nodi):
            while st and nodi[st[-1]][0] >= nd[0]: st.pop()
            if st: figli[st[-1]] += nd[1]
            st.append(i)
        tipi = collections.Counter(); libr = collections.Counter(); funz = collections.Counter(); pile = collections.Counter(); tot = 0
        for i, nd in enumerate(nodi):
            proprio = nd[1] - figli[i]
            if proprio <= 0: continue
            nome = nd[2].split('  (in')[0].strip(); antenati = ' '.join(nd[3])
            if FERMO.match(nome):
                if any(s in antenati for s in SERVER): t = 'attesa di wineserver'
                elif 'NtWaitFor' in antenati or 'msync' in antenati or 'NtDelayExecution' in antenati or 'NtRemoveIoCompletion' in antenati: t = 'attesa voluta dal programma'
                else: t = 'fermo'
            else:
                b, f = dove(nd[2], mod)
                if b.endswith('.so') or b in ('wine', 'wineserver', 'wine64-preloader', 'wine-preloader'): t = 'pezzi Unix di Wine'; funz[b + ' ' + f] += proprio
                elif b.startswith('lib') or b.endswith('.dylib') or b in ('dyld', 'AppKit', 'CoreFoundation', 'Foundation', 'Metal', 'OpenGL', 'GLEngine', 'CoreGraphics', 'SkyLight', 'QuartzCore', 'HIToolbox', 'CoreText', 'ImageIO') or b[:1].isupper(): t = 'macOS'; funz[b + ' ' + f] += proprio
                else: t = 'librerie di Windows'; libr[b] += proprio
            tipi[t] += proprio; tot += proprio
            if t.startswith('attesa'):
                c = [dove(x, mod)[1] for x in nd[4] + [nd[2]]]
                c = [x for x in c if x and x != '?' and not x.startswith(('_pthread', 'thread_start', 'start_thread'))]
                pile[t + ': ' + ' < '.join(reversed(c[-14:]))] += proprio
        out[filo] = (tot, tipi, libr, funz, pile)
    return out

def main():
    global MOTORE
    mod = moduli(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] != '-' else []
    MOTORE = sys.argv[3] if len(sys.argv) > 3 else None
    r = conta(leggi(sys.argv[1], mod), mod)
    lav = sorted(r.items(), key=lambda kv: -(kv[1][0] - kv[1][1]['fermo']))
    insieme = [collections.Counter() for _ in range(3)]
    for filo, (tot, tipi, libr, funz, pile) in lav[:4]:
        att = tot - tipi['fermo']
        if att <= 0: continue
        print(f"-- {filo}: {tot} campioni, {att} non fermi")
        for t, n in tipi.most_common(): print(f"   {t:30s} {n:7d}  {100*n/max(tot,1):5.1f}%")
        insieme[0].update(tipi); insieme[1].update(libr); insieme[2].update(funz)
        for p, n in pile.most_common(4):
            if n * 20 >= att: print(f"   {n:7d} {p[:600]}")
    print("-- librerie di Windows con più campioni (fili che lavorano)")
    for b, n in insieme[1].most_common(15): print(f"   {n:7d} {b}")
    print("-- funzioni Unix e di macOS con più campioni")
    for b, n in insieme[2].most_common(15): print(f"   {n:7d} {b[:110]}")

main()
