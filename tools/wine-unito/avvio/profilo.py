#!/usr/bin/env python3
"""Dove va il tempo di un programma Windows mentre si avvia, dai campioni di «sample» di macOS.
  profilo.py CAMPIONI.txt [MODULI.txt]
MODULI.txt viene da moduli.exe (base misura nome): serve a dare un nome alle librerie di Windows, che sample vede solo come indirizzi.
Per ogni filo che lavora: quanto tempo nelle librerie di Windows, nei pezzi Unix di Wine, in macOS, in attesa di wineserver,
in attesa di altro. Poi le librerie e le funzioni Unix con più campioni. Solo nomi e numeri."""
import re, sys, collections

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

def dove(testo, mod):
    m = re.search(r'\(in ([^)]*)\)', testo); b = m.group(1) if m else '?'
    if b != '<unknown binary>': return b, testo.split('  (in')[0].strip()
    a = re.search(r'\[(0x[0-9a-f]+)', testo)
    if a:
        x = int(a.group(1), 16)
        for base, n, nome in mod:
            if base <= x < base + n: return nome, '%s+%x' % (nome, x - base)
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
        fili[filo].append([prof, n, testo, [p[1].split('  (in')[0].strip() for p in pila]])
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
        tipi = collections.Counter(); libr = collections.Counter(); funz = collections.Counter(); tot = 0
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
        out[filo] = (tot, tipi, libr, funz)
    return out

def main():
    mod = moduli(sys.argv[2]) if len(sys.argv) > 2 else []
    r = conta(leggi(sys.argv[1], mod), mod)
    lav = sorted(r.items(), key=lambda kv: -(kv[1][0] - kv[1][1]['fermo']))
    insieme = [collections.Counter() for _ in range(3)]
    for filo, (tot, tipi, libr, funz) in lav[:4]:
        att = tot - tipi['fermo']
        if att <= 0: continue
        print(f"-- {filo}: {tot} campioni, {att} non fermi")
        for t, n in tipi.most_common(): print(f"   {t:30s} {n:7d}  {100*n/max(tot,1):5.1f}%")
        insieme[0].update(tipi); insieme[1].update(libr); insieme[2].update(funz)
    print("-- librerie di Windows con più campioni (fili che lavorano)")
    for b, n in insieme[1].most_common(15): print(f"   {n:7d} {b}")
    print("-- funzioni Unix e di macOS con più campioni")
    for b, n in insieme[2].most_common(15): print(f"   {n:7d} {b[:110]}")

main()
