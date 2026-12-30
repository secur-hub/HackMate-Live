"""Due motori a confronto, per contenuto: che cosa cambia davvero e che cosa è solo la data o la firma della compilazione.
   confronta-motori.py VECCHIO NUOVO [--tieni] FILE_ATTESI...      esce con 1 se cambia un file fuori dagli attesi, o se un atteso è uguale
Con --tieni i file uguali per contenuto si riprendono dal vecchio, byte per byte: così restano validi i risultati già avuti con quelli."""
import pathlib, shutil, struct, sys

def con_la_data(a, b):
    """Una libreria Windows a cui si dà la data di b, dovunque sia scritta."""
    if a[:2] != b"MZ" or b[:2] != b"MZ":
        return None
    d = [x[struct.unpack_from("<I", x, 60)[0] + 8:][:4] for x in (a, b)]
    return a.replace(*d)

def liberi(x):
    """I pezzi di un file del Mac che cambiano a ogni compilazione: LC_UUID e LC_CODE_SIGNATURE."""
    if x[:4] != b"\xcf\xfa\xed\xfe":
        return None
    p, r = 32, []
    for _ in range(struct.unpack_from("<I", x, 16)[0]):
        c, l = struct.unpack_from("<II", x, p)
        if c == 0x1b:
            r.append((p + 8, p + 24))
        elif c == 0x1d:
            dove, quanto = struct.unpack_from("<II", x, p + 8)
            r.append((dove, dove + quanto))
        p += l
    return r

def come(a, b):
    if a == b:
        return "identico"
    if len(a) == len(b):
        if con_la_data(a, b) == b:
            return "solo la data"
        r = liberi(a)
        if r is not None and r == liberi(b):
            x, y = bytearray(a), bytearray(b)
            for i, f in r:
                x[i:f] = y[i:f] = bytes(f - i)
            if x == y:
                return "solo identificativo e firma"
    return "CAMBIA"

sys.stdout.reconfigure(encoding="utf-8")
tieni = "--tieni" in sys.argv
vecchio, nuovo, *attesi = [x for x in sys.argv[1:] if x != "--tieni"]
v, n = pathlib.Path(vecchio), pathlib.Path(nuovo)
a, b = ({p.relative_to(c).as_posix() for p in c.rglob("*") if p.is_file()} for c in (v, n))
conta, cambiati = {}, sorted(a ^ b)
for f in cambiati:
    print("solo nel", "vecchio:" if f in a else "nuovo:", f)
for f in sorted(a & b):
    x, y = (v / f).read_bytes(), (n / f).read_bytes()
    c = come(x, y)
    conta[c] = conta.get(c, 0) + 1
    if c == "CAMBIA":
        cambiati.append(f)
        print(f"cambia {f}: {len(x)} -> {len(y)} byte")
    elif tieni and c != "identico":
        shutil.copyfile(v / f, n / f)
print(f"{len(a)} file nel vecchio, {len(b)} nel nuovo:", ", ".join(f"{k} {conta[k]}" for k in sorted(conta)))
if set(cambiati) != set(attesi):
    print("::error::cambia altro da quello che ci si aspettava, o un file atteso è uguale:", *sorted(set(cambiati) ^ set(attesi)))
    sys.exit(1)
print("cambiano solo i file attesi:", *cambiati, "(gli altri ripresi dal vecchio)" if tieni else "")
