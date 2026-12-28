# riassunto.py wine FILE [N] | office CARTELLE...: dai registri solo messaggi, nomi e codici di errore, senza ripetizioni.
import collections, glob, os, re, sys
def leggi(f):
    d = open(f, 'rb').read(400_000_000)
    return d.decode('utf-16-le' if d[:2] == b'\xff\xfe' or d[1:2] == b'\0' else 'utf-8', 'replace').replace('\r', '').split('\n')
if sys.argv[1] == 'wine':
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 70
    r = [re.sub(r'^(\d+\.\d+:)?([0-9a-f]{4}:){1,2}', '', l) for l in leggi(sys.argv[2]) if l.strip()]
    c = collections.Counter(re.sub(r'0x[0-9a-fA-F]+|\b[0-9A-F]{8,16}\b', '#', l)[:210] for l in r)
    grave = [k for k in c if re.search(r'err:|unimplemented|Unhandled|not found|exception|Assertion', k)]; g = set(grave)
    print(f'-- righe {len(r)}, messaggi diversi {len(c)}; gravi:')
    for k in grave[:n]: print(f'{c[k]:6} {k}')
    print('-- altri, i piu frequenti:')
    for k, v in [x for x in c.most_common() if x[0] not in g][:n]: print(f'{v:6} {k}')
    print('-- ultime:')
    for l in r[-15:]: print('   ', l[:210])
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
