# riassunto.py wine FILE [N] | disegno FILE | guasti FILE | tratto FILE SEGNO | eccezioni FILE | dopo FILE NOME | campione FILE | giri FILE TEMPI | fili FILE | office CARTELLE...: dai registri solo messaggi, nomi e codici di errore, senza ripetizioni.
import collections, glob, os, re, sys
def leggi(f):
    d = open(f, 'rb').read(400_000_000)
    return d.decode('utf-16-le' if d[:2] == b'\xff\xfe' or d[1:2] == b'\0' else 'utf-8', 'replace').replace('\r', '').split('\n')
if sys.argv[1] == 'wine':
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 70
    r = [re.sub(r'^(\d+\.\d+:)?([0-9a-f]{4}:){1,2}', '', l) for l in leggi(sys.argv[2]) if l.strip() and not re.search(r'(:|^)(trace:(seh|process|loaddll|dxgi|d2d)|warn:(d2d|dwrite|dxgi|d3d11|d3d)):', l)]
    c = collections.Counter(re.sub(r'0x[0-9a-fA-F]+|\b[0-9A-F]{8,16}\b', '#', l)[:210] for l in r)
    grave = [k for k in c if re.search(r'err:|unimplemented|Unhandled|not found|exception|Assertion', k)]; g = set(grave)
    print(f'-- righe {len(r)}, messaggi diversi {len(c)}; gravi:')
    for k in grave[:n]: print(f'{c[k]:6} {k}')
    print('-- altri, i piu frequenti:')
    for k, v in [x for x in c.most_common() if x[0] not in g][:n]: print(f'{v:6} {k}')
    print('-- ultime:')
    for l in r[-15:]: print('   ', l[:210])
elif sys.argv[1] == 'disegno':
    # Che cosa chiede Office a Direct2D, DirectWrite e DXGI: funzioni più usate, avvisi, catene di immagini
    r = [l for l in leggi(sys.argv[2]) if re.search(r'(trace|warn):(dxgi|d2d|dwrite|d3d11|d3d|dcomp):', l)]; N = lambda l: re.sub(r'0x[0-9a-fA-F]+|\b[0-9A-Fa-f]{8,16}\b', '#', re.sub(r'^.*?(?=(trace|warn|fixme|err):)', '', l))[:200]
    c = collections.Counter(re.split(r'[ (]', N(l))[0] for l in r if 'trace:' in l); print('-- chiamate:', '; '.join(f'{k[6:]} {v}' for k, v in c.most_common(150)))
    c = collections.Counter(N(l) for l in r if 'warn:' in l); print(f'-- avvisi: {sum(c.values())}')
    for k, v in c.most_common(200): print(f'{v:6} {k}')
    c = collections.Counter(N(l) for l in leggi(sys.argv[2]) if re.search(r'(fixme|err):(dxgi|d2d|dwrite|d3d11|d3d|dcomp):', l)); print(f'-- segnaposti ed errori: {sum(c.values())}')
    for k, v in c.most_common(200): print(f'{v:6} {k}')
    c = collections.Counter(N(l) for l in r if re.search(r'swapchain.*(init|desc|create)|create_swapchain|CreateSwapChain|SwapEffect|Width|Present1? ', l, re.I)); print('-- catene:')
    for k, v in c.most_common(30): print(f'{v:6} {k}')
elif sys.argv[1] == 'guasti':
    # Gli errori dei blocchi con l'ora, le eccezioni gravi e le ultime mosse del filo che cade
    r = leggi(sys.argv[2]); T = lambda l: re.findall(r'\b([0-9a-f]{4}):', l[:24])[:1]
    for l in [x for x in r if re.search(r'loader_section|already unregistered|Unhandled|err:(seh|virtual|module|service|rpc)', x)][:40]: print('  ', l[:260])
    c = collections.Counter(m[1] for l in r for m in [re.search(r'dispatch_exception code=([0-9a-f]+)', l)] if m); print('-- eccezioni per codice:', dict(c.most_common(12)))
    lib = collections.Counter(m[1].lower().replace('\\\\', '\\') + ' ' + m[2] for l in r for m in [re.search(r'Loaded L"([^"]*(?:vcruntime|ucrtbase|msvcp|msvcr|concrt)[^"]*)" at \S+: (\w+)', l, re.I)] if m)
    for k, v in lib.most_common(40): print(f'   libreria {v:4} {k}')
    for l in [x for x in r if 'CreateProcessInternalW app' in x][:60]: print('   avvio', l[:12], l.split('app', 1)[1][:200])
    for i in [i for i, l in enumerate(r) if re.search(r'already unregistered|Unhandled (page|exc)', l)][:2]:
        t = T(r[i]) or re.findall(r'thread ([0-9a-f]{4})', r[i]); s = [l for l in r[max(0, i - 40000):i + 1] if T(l) == t and not re.search(r' (rax|rsi|r[0-9]+|rip|xmm)', l)]
        print('-- filo', t, 'prima della riga', i)
        for l in s[-90:]: print('  ', l[:190])
elif sys.argv[1] == 'tratto':
    # Che cosa succede in Wine fra due segni lasciati da uso.exe: tratto FILE TESTO_DEL_SEGNO_FINALE
    r = leggi(sys.argv[2]); seg = [i for i, l in enumerate(r) if 'HMLSEGNO' in l]; fine = [i for i in seg if sys.argv[3] in r[i]][:1]
    if fine:
        inizio = max([i for i in seg if i < fine[0]] or [0]); P = lambda l: re.sub(r'(?!(0x)?(8[08][0-9a-f]{6}|c0000[0-9a-f]{3})\b)(0x[0-9a-fA-F]+|\b[0-9a-fA-F]{8,16}\b)', '#', re.sub(r'^([0-9a-f]{4}:){1,2}', '', l))[:190]
        t = [l for l in r[inizio + 1:fine[0]] if l.strip() and not re.search(r' (rip|rax|rsi|r10|r14)=|RtlUnwindEx|RestoreContext|desktop\.ini|glsl|WinEventHook|EtwEvent|trace:seh:(?!dispatch_exception code)|skip_dword|xmlreader_IsDefault|:nsi:', l)]
        c = collections.Counter(P(l) for l in t); print(f'-- fino a «{sys.argv[3]}»: {len(t)} righe, {len(c)} diverse; errori e segnaposti:')
        for k, v in [x for x in c.items() if re.match(r'(err|fixme):', x[0])][:50]: print(f'{v:6} {k}')
        # Che cosa ha fatto lo stesso filo subito prima di ogni eccezione C++
        # (la prima di ogni gruppo: le altre sono la stessa che risale), e le risposte con un codice di errore di tutto il tratto
        e = [n for n, l in enumerate(t) if 'dispatch_exception code=e06d7363' in l]; N = re.compile(r'Rtl(Dos|Get)|NtQueryObject|Nt(Read|Write)File|get_nt_and_unix_names|_(AddRef|Release) |append_entry|storage:stream|:seh:')
        for n in [n for k, n in enumerate(e) if not k or n - e[k - 1] > 25][:4]:
            filo = re.match(r'^(?:[0-9a-f]{4}:)*', t[n])[0]; print(f'-- prima dell\'eccezione alla riga {n}, stesso filo:'); [print('   ', P(l)) for l in [l for l in t[:n + 1] if l.startswith(filo) and not N.search(l)][-45:]]
        c = collections.Counter(P(l) for l in t if re.search(r'\b(0x)?(8[08][0-9a-f]{6}|c00000[0-9a-f]{2})\b|[Ff]ailed|invalid', l)); print('-- risposte con un errore:'); [print(f'{v:6} {k}') for k, v in c.most_common(30)]
elif sys.argv[1] == 'eccezioni':
    # Le ultime chiamate a Wine dello stesso filo prima delle prime eccezioni C++, senza indirizzi né registri del processore
    P = lambda l: re.sub(r'(?!(0x)?(8[08][0-9a-f]{6}|c0000[0-9a-f]{3})\b)(0x[0-9a-fA-F]+|\b[0-9a-fA-F]{8,16}\b)', '#', re.sub(r'^([0-9a-f]{4}:)+', '', l))[:200]
    r = [l for l in leggi(sys.argv[2]) if l.strip() and not re.search(r' (rip|rax|rsi|r8|r10|r14)=|RtlUnwindEx|RestoreContext|desktop\\.ini|glsl|WinEventHook|EtwEvent|trace:seh:(?!dispatch_exception code)|skip_dword|xmlreader_IsDefault|:nsi:', l)]
    e = [n for n, l in enumerate(r) if 'dispatch_exception code=e06d7363' in l]; print('-- eccezioni C++:', len(e))
    N = re.compile(r'Rtl(Dos|Get)|NtQueryObject|Nt(Read|Write)File|get_nt_and_unix_names|:font:')
    for n in [n for k, n in enumerate(e) if not k or n - e[k - 1] > 40][-5:]:     # le ultime, una per gruppo: le prime Office se le aspetta
        filo = re.match(r'^(?:[0-9a-f]{4}:)*', r[n])[0]; print(f'-- prima dell\'eccezione alla riga {n}, stesso filo:')
        for l in [l for l in r[max(0, n - 20000):n + 1] if l.startswith(filo) and not N.search(l)][-30:]: print('   ', P(l))
elif sys.argv[1] == 'dopo':
    # Che cosa succede dopo le aperture di un file, nel filo che lo apre: dopo FILE NOME
    P = lambda l: re.sub(r'0x[0-9a-fA-F]+|\b[0-9a-fA-F]{12,16}\b', '#', re.sub(r'^([0-9a-f]{4}:)+', '', l))[:200]
    r = [l for l in leggi(sys.argv[2]) if l.strip() and not re.search(r' (rip|rax|rsi|r8|r10|r14)=|EtwEvent|trace:seh:(?!dispatch_exception code)|Rtl(Dos|Get)|desktop\\.ini|glsl|WinEventHook|IsDefault|:nsi:|skip_dword|:font:|d3d', l)]
    a = [n for n, l in enumerate(r) if 'CreateFileW L"' in l and sys.argv[3].lower() in l.lower()]; print(f'-- aperture di {sys.argv[3]}: {len(a)}')
    for n in a: print('   ', P(r[n]))
    for n in a[-1:]:
        filo = re.match(r'^(?:[0-9a-f]{4}:)*', r[n])[0]; print('-- dopo l\'ultima, stesso filo:'); u = ''
        for l in [P(l) for l in r[n:n + 30000] if l.startswith(filo)][:110]:
            if l != u: print('   ', l)
            u = l
elif sys.argv[1] == 'campione':
    # Uscita di «sample» del Mac: per ogni filo le funzioni in cui passa almeno metà del tempo, senza indirizzi
    tot, n = 0, 0
    for l in leggi(sys.argv[2]):
        m = re.match(r'^([ +!:|]*)(\d+) (.*)', l)
        if not m or l.startswith('Sort') or n > 260: continue
        k = int(m[2]); nome = re.sub(r'\s*\[0x.*|\s*load address.*|0x[0-9a-f]+', '', m[3]).strip()
        if nome.startswith('Thread_'): tot = k; print('  filo', re.sub(r'^Thread_\d+:?\s*', '', nome)[:80], k); n += 1; continue
        if tot and k * 2 >= tot: print(f'    {k:5} {nome[:130]}'); n += 1
elif sys.argv[1] == 'giri':
    # Per ogni riga «GIRO … da A a B» quanto hanno lavorato in quel tempo il compilatore OpenGL e Excel (righe «ora compilatore Excel»)
    k = [tuple(map(float, l.split())) for l in leggi(sys.argv[3]) if len(l.split()) >= 3]
    def a(t, c):
        p = [x for x in k if x[0] <= t]; d = [x for x in k if x[0] > t]
        if not p or not d: return (p or d or [(0, 0, 0)])[-1 if p else 0][c]
        return p[-1][c] + (d[0][c] - p[-1][c]) * (t - p[-1][0]) / (d[0][0] - p[-1][0])
    for l in leggi(sys.argv[2]):
        m = re.match(r'GIRO (\S+ \d+).* da ([\d.]+) a ([\d.]+)', l)
        if m: x, y = float(m[2]), float(m[3]); print(f'  {m[1]}: {y - x:.1f} s, compilatore {a(y, 1) - a(x, 1):.1f} s, Excel {a(y, 2) - a(x, 2):.1f} s')
elif sys.argv[1] == 'pile':
    # Dalle righe di pile.exe: librerie e funzioni in cima, prima libreria di Wine incontrata risalendo, e le pile intere (le piu' frequenti per prime)
    r = [l for l in leggi(sys.argv[2]) if l.strip()]; off = {l.split()[3] for l in r if l.startswith('MODULO') and l.endswith(' office')}; M = lambda p: re.split(r'[+ ]', p)[0]
    for l in r:
        if l.startswith('PUNTI'): print('  ' + l[:900])
    for che in ('blocco', 'normale'):
        p = [(l.split(':', 1)[0], l.split(': ', 1)[1].split(' < ')) for l in r if l.startswith('PILA ' + che)]; print(f'-- pile, {che}: {len(p)}')
        for nome, g in (('in cima', lambda q: q[0]), ('prima funzione fuori da Office', lambda q: next((x for x in q if M(x) not in off), '-')), ('primo punto di Office', lambda q: next((x for x in q if M(x) in off), '-'))):
            c = collections.Counter(g(q) for _, q in p); print(f'   {nome}:', '; '.join(f'{k} {v}' for k, v in c.most_common(14)))
        c = collections.Counter(x for _, q in p for x in set(re.sub(r'\+[0-9a-f]+\((.+)\+[0-9a-f]+\)$', r'!\1', y) for y in q)); print('   punti presenti in piu pile:', '; '.join(f'{k} {v}' for k, v in c.most_common(60)))
        for t, q in p[:4] + p[len(p) // 2:len(p) // 2 + 3] + p[-3:] if che == 'blocco' else p[:4]: print(f'   {t}: ' + ' < '.join(q)[:3500])
elif sys.argv[1] == 'indirizzi':
    # Un campione del Mac: gli indirizzi senza nome diventano libreria+distanza con le basi trovate da pile.exe
    m = sorted((int(l.split()[1], 16), int(l.split()[2], 16), l.split()[3]) for l in leggi(sys.argv[3]) if l.startswith('MODULO')); c = collections.Counter(); lib = collections.Counter(); filo = 0; tot = 0
    for l in leggi(sys.argv[2]):
        x = re.match(r'^([ +!:|]*)(\d+) (.*)', l)
        if not x or l.startswith('Sort'): continue
        if x[3].startswith('Thread_'): filo += 1; continue
        if filo != 2 or 'unknown binary' not in x[3]: continue     # il secondo filo e' il primo di Windows, quello della finestra
        for a in re.findall(r'0x[0-9a-f]+', x[3])[:1]:
            a = int(a, 16); q = next((f'{n}+{a - b:x}' for b, d, n in m if b <= a < b + d), f'fuori {a:x}'); c[q] += int(x[2]); lib[re.split(r'[+ ]', q)[0]] += int(x[2])
    print('-- campione del Mac, filo della finestra, punti senza nome:', '; '.join(f'{k} {v}' for k, v in lib.most_common(12))); print('   ', '; '.join(f'{k} {v}' for k, v in c.most_common(25)))
elif sys.argv[1] == 'conta':
    # Chiamate al secondo del filo della finestra: durante i blocchi e fuori, solo mentre giravano le nostre prove
    P = leggi(sys.argv[3]); filo = [l.split()[1] for l in P if l.startswith('FILO')][-1:]; I = lambda rr: [(float(x[1]), float(x[2])) for l in rr for x in [re.search(r'^GIRO .* da ([\d.]+) a ([\d.]+)', l)] if x]
    b = I(P); g = [x for f in sys.argv[4:] if os.path.exists(f) for x in I(leggi(f))]; dentro = lambda t, v: any(x <= t < y for x, y in v); n = [collections.Counter(), collections.Counter()]; s = [set(), set()]; altri = collections.Counter()
    for l in leggi(sys.argv[2]):
        q = l.split(' ', 3)
        if len(q) < 4: continue
        t = int(q[0]) + .5; k = 0 if dentro(t, b) else 1
        if k and not dentro(t, g): continue
        s[k].add(q[0])
        if filo and q[1] == filo[0]: n[k][q[3]] += int(q[2])
        elif not k: altri[q[1] + ' ' + q[3]] += int(q[2])
    a, z = max(len(s[0]), 1), max(len(s[1]), 1); print(f'   filo {filo}, secondi di blocco {len(s[0])}, normali {len(s[1])}; chiamate al secondo: blocco, normale')
    for k in [k for k, _ in (n[0] + n[1]).most_common(70)]: print(f'   {n[0][k] / a:9.1f} {n[1][k] / z:9.1f}  {k}')
    # Quanti contesti di disegno e quanti shader nascono, in tutti i fili: per giro di finestra e durante i blocchi
    V = re.compile(r'CreateDeviceContext|CreateCompatibleRenderTarget|CreateDevice\b|Create\w*Surface\w*RenderTarget|CreateHwndRenderTarget|CreateDCRenderTarget|CreateWicBitmapRenderTarget|D3DCompile|Create(Pixel|Vertex)Shader|D3D11CreateDevice|d2d_device_context_(init|create)|d2d_device_init'); v = [l.split(' ', 3) for l in leggi(sys.argv[2]) if V.search(l)]
    nomi = collections.Counter(); [nomi.update({q[3]: int(q[2])}) for q in v]
    for k, tot in nomi.most_common(25):
        T = [(int(q[0]) + .5, int(q[2])) for q in v if q[3] == k]; print(f'   nati: {k}: {tot} in tutto, nei blocchi {sum(c for t, c in T if dentro(t, b))}, per giro:', ' '.join(str(sum(c for t, c in T if x <= t < y)) for x, y in g))
    print('   altri fili durante i blocchi:', '; '.join(f'{k} {v / a:.1f}/s' for k, v in altri.most_common(25)))
elif sys.argv[1] == 'registro':
    # le forme con curve scritte da registra-forme.patch: ora programma filo PRIMA numero figure curve uguali quasi larghezza altezza | DOPO numero microsecondi esito
    r = [l.split() for l in leggi(sys.argv[2])] if os.path.exists(sys.argv[2]) else []; P = {(x[1], x[4]): x for x in r if len(x) > 10 and x[3] == 'PRIMA'}; D = {(x[1], x[4]): x for x in r if len(x) > 5 and x[3] == 'DOPO'}
    print(f'forme con curve: {len(P)}, finite {sum(k in D for k in P)}, mai finite {sum(k not in D for k in P)}; tutte le forme, almeno {max([int(x[4]) for x in r if len(x) > 4 and x[3] == "TOTALE"] or [0])}'); G = collections.defaultdict(list)
    for k, x in P.items(): G[tuple(x[5:9])].append((float(x[0]), int(D[k][5]) / 1000 if k in D else None, x[9] + 'x' + x[10]))
    s = {k: v for k, v in G.items() if k[2] != '0' or k[3] != '0' or any(a[1] is None or a[1] > 100 for a in v)}
    print(f'forme sospette: {sum(map(len, s.values()))}, con curve uguali {sum(len(v) for k, v in s.items() if int(k[2]) > 0)}, solo quasi uguali {sum(len(v) for k, v in s.items() if int(k[2]) == 0 and int(k[3]) > 0)}, oltre 100 ms {sum((a[1] or 0) > 100 for v in s.values() for a in v)}, mai finite {sum(a[1] is None for v in s.values() for a in v)}')
    for k, v in sorted(s.items(), key=lambda z: (-sum(a[1] is None for a in z[1]), -max(a[1] or 0 for a in z[1])))[:30]:
        print(f'  SOSPETTA {k[0]} figure, {k[1]} curve, {k[2]} coppie uguali, {k[3]} quasi uguali: {len(v)} volte, mai finita {sum(a[1] is None for a in v)}, massimo {max(a[1] or 0 for a in v):.1f} ms, in tutto {sum(a[1] or 0 for a in v):.1f} ms, prima alle {v[0][0]:.1f}, grandezze {" ".join(sorted({a[2] for a in v})[:6])}')
    for k, v in sorted(((k, v) for k, v in G.items() if k not in s), key=lambda z: -len(z[1]))[:8]: print(f'  normale: {k[0]} figure, {k[1]} curve: {len(v)} volte, massimo {max(a[1] for a in v):.1f} ms')
    for l in leggi(sys.argv[3]):
        m = re.match(r'GIRO blocco (\d+): da ([\d.]+) a ([\d.]+)', l)
        if m and float(m[3]) - float(m[2]) > 20:
            a, b = float(m[2]), float(m[3]); q = [x for x in P.values() if a - 5 <= float(x[0]) <= b]; f = [x for x in P.values() if float(x[0]) <= b and (x[1], x[4]) not in D or (x[1], x[4]) in D and float(x[0]) <= b and float(D[(x[1], x[4])][0]) >= a and int(D[(x[1], x[4])][5]) > 100000]
            print(f'  BLOCCO LUNGO {m[1]}: {b - a:.1f} s, da {a:.1f}; forme con curve cominciate dentro {len(q)}; forme ferme o lente in quel tempo:', '; '.join(f'{x[5]} figure {x[6]} curve {x[7]} uguali {x[8]} quasi alle {x[0]}' for x in f[:4]) or 'nessuna')
elif sys.argv[1] == 'forme':
    # le forme lente o con curve coincidenti scritte da misura-forme.patch: ora programma filo FORMA|VECCHIA microsecondi figure curve uguali quasi esito
    r = [l.split() for l in leggi(sys.argv[2])] if os.path.exists(sys.argv[2]) else []; F = collections.defaultdict(list); t = [x for x in r if len(x) > 5 and x[3] == 'TOTALE']; u = {x[1]: x for x in t}
    for x in r:
        if len(x) > 8 and x[3] in ('FORMA', 'VECCHIA'): F[(x[3], *x[5:9])].append((float(x[0]), int(x[4]) / 1000, x[9] if len(x) > 9 else ''))
    print('forme preparate, almeno:', '; '.join(f'programma {k}: {x[4]} in {x[5]} ms' for k, x in u.items()) or 'nessuna')
    n = [v for k, v in F.items() if k[0] == 'FORMA']; print(f'forme sospette: {sum(map(len, n))}, con curve uguali {sum(len(v) for k, v in F.items() if k[0] == "FORMA" and int(k[3]) > 0)}, solo quasi uguali {sum(len(v) for k, v in F.items() if k[0] == "FORMA" and int(k[3]) == 0 and int(k[4]) > 0)}, oltre 100 ms {sum(a[1] > 100 for v in n for a in v)}')
    for k, v in sorted(F.items(), key=lambda z: (z[0][0], -max(a[1] for a in z[1])))[:40]:
        print(f'  {"regola nuova" if k[0] == "FORMA" else "REGOLA DI PRIMA"}: {k[1]} figure, {k[2]} curve, {k[3]} coppie uguali, {k[4]} quasi uguali: {len(v)} volte, massimo {max(a[1] for a in v):.1f} ms, in tutto {sum(a[1] for a in v):.1f} ms{", fermata dopo 20 s" if any("80004004" in a[2] for a in v) else ""}, prima {v[0][0]:.0f}')
elif sys.argv[1] == 'fili':
    q, n, tot = False, 0, 0
    for l in leggi(sys.argv[2]):
        if l.startswith('Backtracing'): q, n = bool(re.search(r'setup|clicktorun|integrat|winword|excel|powerpnt|c2r|lsass', l, re.I)), 0
        if q and re.match(r'Backtracing|=>| *\d+ 0x', l) and n < 13 and tot < 420: n += 1; tot += 1; print('  ', l[:150])
else:
    fs = sorted({f for d in sys.argv[2:] for f in glob.glob(d + '/**/*.log', recursive=True)}, key=os.path.getmtime)
    for f in fs[-12:]:
        r = [l for l in leggi(f) if l.strip()]; print(f'== {os.path.basename(f)}: {len(r)} righe'); visti = set()
        for i, l in enumerate(r):
            if not re.search(r'error|fail|unexpected|exception|0x8[0-9a-f]{7}|rollback|denied', l, re.I): continue
            c = re.split(r'\t+', l); t = ' | '.join(c[3:]) if len(c) > 5 else l; s = re.sub(r'\d+', '', t)[:140]
            if s in visti or len(visti) > 45: continue
            if re.search(r'Identity\.|biyhq|MachineMetadata|"ErrorCode": 0,', t): continue
            t = re.sub(r'"(MachineId|SessionID|GeoID|Ver|C2RClientVer|CV|AriaTenantToken)": ("[^"]*"|\d+),? ?', '', t)
            visti.add(s); print(f'  {i}: {t[:700]}')
        print('  -- ultime:')
        for l in [x for x in r if not re.search(r'Telemetry\.|biyhq|Identity\.', x)][-14:]: print('  ', re.sub(r'"(MachineId|SessionID|GeoID|Ver|C2RClientVer|CV|AriaTenantToken)": ("[^"]*"|\d+),? ?', '', ' | '.join(re.split(r'\t+', l)[1:]))[:420])
