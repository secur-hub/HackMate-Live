#!/usr/bin/env python3
"""macOS 27 accanto agli altri sistemi: installare nello spazio libero di un disco GPT, o in una sua partizione, senza
toccare le altre (Windows, Linux, un altro macOS, dati).

Il disco costruito dal passo 82 di Anathema è fatto così: p1 EFI di 200 MiB a LBA 40, p2 APFS con il contenitore (circa
36 GB) a LBA 409640. Il caricatore trova il kernel nella sua partizione EFI (\\anathema\\xkernel, letto dal file system da
cui parte) e macOS il suo volume per UUID (rd=uuid boot-uuid=..., in \\anathema\\xargs.txt): il numero e la posizione della
partizione non contano. Allora qui si copia solo il contenitore (gli stessi byte, quindi lo stesso UUID del volume) in una
partizione nuova grande quanto lui, all'inizio dello spazio scelto; il resto dello spazio resta libero subito dopo e il
servizio «disco intero» (disco-intero/allarga-disco.sh, diskutil apfs resizeContainer PARTIZIONE 0) al primo avvio
allarga partizione e contenitore solo dentro quello spazio: diskutil con 0 prende lo spazio libero che segue la
partizione, fino alla partizione dopo, e le altre non le tocca.

Il caricatore va nella partizione EFI che c'è già, in \\anathema\\ (con BOOTX64.EFI lì dentro: \\EFI\\BOOT, \\EFI\\Microsoft,
\\EFI\\OC... restano come sono), se ha abbastanza spazio e non ha già un \\anathema\\ di un altro macOS 27. Altrimenti una
partizione EFI nuova, all'inizio dello spazio scelto, fatta come quella del disco intero.

Uso (costruisci-in-alpine.sh, fase scrivi; la guida usa le stesse funzioni da hmlanathema.py):
  accanto.py tabella DISCO                  la tabella delle partizioni in JSON (sola lettura)
  accanto.py sorgente TESTA                 il byte dove comincia la partizione 2 nel disco costruito (TESTA: il suo
                                            primo MiB)
  accanto.py piano DISCO TESTA SUPERBLOCCO  le variabili per lo script (sola lettura). TESTA: il primo MiB del disco
                                            costruito; SUPERBLOCCO: i primi 4096 byte della sua partizione 2. Dall'ambiente:
                                            HML_DOVE (libero o partizione), HML_DOVE_INIZIO e HML_DOVE_FINE (settori dello
                                            spazio libero) o HML_DOVE_PARTE (la partizione da cancellare), HML_DOVE_TABELLA
                                            (l'impronta della tabella vista nella guida), HML_ESP_CARTELLA (i file del caricatore)
                                            o HML_ESP_SERVE (byte che servono),
                                            HML_ESP_NUOVA_MIB (misura di una EFI nuova), HML_M27_UUID (il volume di macOS 27)
                                            Con HML_ACCANTO_JSON=FILE scrive lì tabella e piano, per «controlla»
  accanto.py applica DISCO FILE.json        le partizioni del piano con una sola chiamata di sgdisk, poi il controllo
  accanto.py controlla DISCO FILE.json      le altre partizioni sono identiche a prima?
"""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import uuid as _uuid

SETTORE = 512
ALLINEA = 2048                     # settori: 1 MiB, come fanno Windows, Linux e macOS
GPT_EFI = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
GPT_APFS = "7c3457ef-0000-11aa-aa11-00306543ecac"
GPT_MSR = "e3c9e316-0b5c-4db8-817d-f92df00215ae"
TIPI = {GPT_EFI: "EFI", GPT_APFS: "APFS (macOS)", GPT_MSR: "riservata di Microsoft",
        "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7": "dati di Windows", "de94bba4-06d1-4d40-a16a-bfd50179d6ac": "ripristino di Windows",
        "0fc63daf-8483-4772-8e79-3d69d8477de4": "Linux", "0657fd6d-a4ab-43c4-84e5-0933c84b4f4f": "swap di Linux",
        "48465300-0000-11aa-aa11-00306543ecac": "HFS+ (macOS)", "e6d6d379-f507-44c2-a23c-238f2a3df928": "LVM di Linux",
        "a19d880f-05fc-4d3b-a006-743f0f84911e": "RAID di Linux", "426f6f74-0000-11aa-aa11-00306543ecac": "Apple Boot"}
ESP_NUOVA_MIB = 300
NOME_APFS = "macOS 27"
NOME_ESP = "EFI macOS 27"


def _guid(raw: bytes) -> str:
    return str(_uuid.UUID(bytes_le=raw))


def leggi_tabella(percorso: str, settore: int = SETTORE) -> dict:
    """La tabella delle partizioni, letta direttamente (niente sgdisk): {'tipo': 'gpt' | 'mbr' | 'vuoto',
    'settori', 'primo', 'ultimo' (settori usabili), 'parti': [{'n', 'inizio', 'fine', 'tipo', 'guid', 'nome', 'attr'}]}.
    Solo la tabella principale: se è rovinata il disco non si usa (sgdisk la rifarebbe dalla copia in fondo)."""
    with open(percorso, "rb") as f:
        f.seek(0, os.SEEK_END)
        settori = f.tell() // settore
        f.seek(0)
        mbr = f.read(settore)
        f.seek(settore)
        h = f.read(settore)
        out = {"tipo": "vuoto", "settori": settori, "primo": 0, "ultimo": 0, "parti": [], "settore": settore}
        if h[:8] != b"EFI PART":
            voci = [mbr[446 + 16 * i:462 + 16 * i] for i in range(4)] if mbr[510:512] == b"\x55\xaa" else []
            if any(v[4] not in (0, 0xEE) for v in voci):
                out["tipo"] = "mbr"
            return out
        primo, ultimo = struct.unpack_from("<QQ", h, 40)
        tabella, quante, lunga = struct.unpack_from("<QII", h, 72)
        f.seek(tabella * settore)
        dati = f.read(quante * lunga)
    out.update(tipo="gpt", primo=primo, ultimo=ultimo)
    for i in range(quante):
        e = dati[i * lunga:(i + 1) * lunga]
        if len(e) < 128 or e[:16] == b"\0" * 16:
            continue
        inizio, fine, attr = struct.unpack_from("<QQQ", e, 32)
        out["parti"].append({"n": i + 1, "inizio": inizio, "fine": fine, "tipo": _guid(e[:16]), "guid": _guid(e[16:32]),
                             "nome": e[56:128].decode("utf-16-le", "replace").split("\0")[0], "attr": attr})
    out["parti"].sort(key=lambda p: p["inizio"])
    return out


def impronta(tab: dict) -> str:
    """Un'impronta della tabella (tipo, numeri, inizio, fine, codici): la guida la mostra e lo script, subito prima di
    scrivere, controlla che sia la stessa. Se nel frattempo è cambiato qualcosa non si scrive niente."""
    voci = [tab["tipo"], str(tab["settori"])] + [f"{p['n']}:{p['inizio']}:{p['fine']}:{p['tipo']}:{p['guid']}"
                                                  for p in tab["parti"]]
    return hashlib.sha256("|".join(voci).encode()).hexdigest()[:16]


def su(n: int, a: int = ALLINEA) -> int:
    return -(-n // a) * a


def spazi_liberi(tab: dict, minimo: int = ALLINEA) -> list[tuple[int, int]]:
    """Gli spazi liberi (inizio allineato a 1 MiB, fine compresa) di almeno «minimo» settori."""
    if tab["tipo"] != "gpt":
        return []
    out, dopo = [], tab["primo"]
    for p in sorted(tab["parti"], key=lambda p: p["inizio"]) + [{"inizio": tab["ultimo"] + 1, "fine": tab["ultimo"]}]:
        a, b = su(dopo), p["inizio"] - 1
        if b - a + 1 >= minimo:
            out.append((a, b))
        dopo = max(dopo, p["fine"] + 1)
    return out


def numeri_liberi(tab: dict, quanti: int, liberando: int = 0) -> list[int]:
    usati = {p["n"] for p in tab["parti"]} - {liberando}
    out = [n for n in range(1, 129) if n not in usati]
    if liberando:                    # la partizione cancellata lascia il suo numero a macOS 27
        out = [liberando] + [n for n in out if n != liberando]
    if len(out) < quanti:
        raise Errore("la tabella delle partizioni è piena (128 partizioni)")
    return out[:quanti]


class Errore(Exception):
    pass


def contenitore(superblocco: bytes) -> int:
    """Byte del contenitore APFS dal suo superblocco (NXSB): grandezza dei blocchi per numero di blocchi."""
    if superblocco[32:36] != b"NXSB":
        raise Errore("la partizione 2 del disco costruito non comincia con un contenitore APFS")
    blocco, quanti = struct.unpack_from("<IQ", superblocco, 36)
    if not 4096 <= blocco <= 65536 or not quanti:
        raise Errore("superblocco APFS strano")
    return blocco * quanti


def sorgente(testa: bytes, n: int = 2, settore: int = SETTORE) -> dict:
    """La partizione n del disco costruito, dal suo primo MiB: {'inizio', 'fine'} in settori."""
    if testa[settore:settore + 8] != b"EFI PART":
        raise Errore("il disco costruito non ha una tabella GPT")
    tabella, quante, lunga = struct.unpack_from("<QII", testa, settore + 72)
    e = testa[tabella * settore + (n - 1) * lunga:tabella * settore + n * lunga]
    if len(e) < 128 or _guid(e[:16]) != GPT_APFS:
        raise Errore(f"la partizione {n} del disco costruito non è APFS")
    inizio, fine = struct.unpack_from("<QQ", e, 32)
    return {"inizio": inizio, "fine": fine}


def piano(tab: dict, dove: str, contenitore_byte: int, esp: dict | None, inizio: int = 0, fine: int = 0,
          parte: int = 0, esp_nuova_mib: int = ESP_NUOVA_MIB) -> dict:
    """Dove vanno le partizioni. dove: 'libero' (lo spazio inizio..fine, che deve essere libero) o 'partizione' (parte,
    che si cancella). esp: la partizione EFI che c'è già e si può usare ({'n', 'inizio'}), None = farne una nuova.
    Ritorna {'cancella', 'apfs_n', 'apfs_inizio', 'apfs_fine', 'esp_n', 'esp_inizio', 'esp_fine', 'esp_nuova',
    'fine_spazio', 'libero_dopo'} (settori). Solo calcoli: non si scrive niente."""
    if tab["tipo"] != "gpt":
        raise Errore("il disco non ha una tabella GPT")
    if dove == "libero":
        a, b, cancella = su(inizio), fine, 0
        if not any(x <= a and b <= y for x, y in spazi_liberi(tab, 1)):
            raise Errore("lo spazio scelto non è (più) libero")
    elif dove == "partizione":
        p = next((p for p in tab["parti"] if p["n"] == parte), None)
        if not p:
            raise Errore(f"la partizione {parte} non c'è")
        if p["tipo"] == GPT_EFI:
            raise Errore("la partizione EFI non si cancella: serve agli altri sistemi")
        if esp and esp["n"] == parte:
            raise Errore("la partizione scelta è quella EFI")
        a, b, cancella = su(p["inizio"], 8), p["fine"], parte
    else:
        raise Errore(f"HML_DOVE sconosciuto: {dove}")
    serve = -(-contenitore_byte // tab["settore"])
    nuova = esp is None
    numeri = numeri_liberi(tab, 2 if nuova else 1, cancella)
    out = {"cancella": cancella, "esp_nuova": int(nuova), "fine_spazio": b}
    if nuova:
        out.update(esp_n=numeri[1], esp_inizio=a, esp_fine=a + esp_nuova_mib * 2048 - 1)
        a = su(out["esp_fine"] + 1)
    else:
        out.update(esp_n=esp["n"], esp_inizio=esp["inizio"], esp_fine=esp.get("fine", 0))
    out.update(apfs_n=numeri[0], apfs_inizio=a, apfs_fine=a + serve - 1)
    if out["apfs_fine"] > b:
        manca = (out["apfs_fine"] - b) * tab["settore"]
        raise Errore(f"lo spazio scelto è troppo piccolo: mancano {manca // 2**20} MiB")
    out["libero_dopo"] = b - out["apfs_fine"]
    return out


def sgdisk_argomenti(p: dict) -> list[str]:
    """Una sola chiamata di sgdisk: o tutto, o niente."""
    args = ["-d", str(p["cancella"])] if p["cancella"] else []
    if p["esp_nuova"]:
        n = p["esp_n"]
        args += ["-n", f"{n}:{p['esp_inizio']}:{p['esp_fine']}", "-t", f"{n}:EF00", "-c", f"{n}:{NOME_ESP}"]
    n = p["apfs_n"]
    args += ["-n", f"{n}:{p['apfs_inizio']}:{p['apfs_fine']}", "-t", f"{n}:AF0A", "-c", f"{n}:{NOME_APFS}"]
    return args


def confronta(prima: dict, dopo: dict, p: dict) -> list[str]:
    """Che cosa è cambiato nella tabella oltre a quello che si voleva: [] se va tutto bene."""
    nostre = {p["apfs_n"]} | ({p["esp_n"]} if p["esp_nuova"] else set())
    problemi = []
    a = {q["n"]: q for q in prima["parti"] if q["n"] != p["cancella"]}
    b = {q["n"]: q for q in dopo["parti"] if q["n"] not in nostre}
    for n in sorted(set(a) | set(b)):
        if a.get(n) != b.get(n):
            problemi.append(f"la partizione {n} è cambiata: prima {a.get(n)}, dopo {b.get(n)}")
    for n, inizio, fine, tipo in ((p["apfs_n"], p["apfs_inizio"], p["apfs_fine"], GPT_APFS),) + \
            (((p["esp_n"], p["esp_inizio"], p["esp_fine"], GPT_EFI),) if p["esp_nuova"] else ()):
        q = next((q for q in dopo["parti"] if q["n"] == n), None)
        if not q or (q["inizio"], q["fine"], q["tipo"]) != (inizio, fine, tipo):
            problemi.append(f"la partizione {n} non è come doveva: {q}")
    return problemi


# ----------------------------------------------------------------------------- la partizione EFI che c'è già
def _mtools(*args: str, entrata: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["m" + args[0], *args[1:]], input=entrata, capture_output=True,
                          env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))


def esp_libera(disco: str, inizio: int, settore: int = SETTORE) -> int | None:
    """Byte liberi nella partizione EFI che comincia al settore «inizio» (mtools, senza montare). None se non si apre."""
    r = _mtools("dir", "-i", f"{disco}@@{inizio * settore}", "::/")
    m = re.search(r"([\d .,']+) bytes free", r.stdout.decode(errors="replace"))
    if r.returncode != 0 or not m:
        return None
    return int(re.sub(r"\D", "", m.group(1)))


def esp_anathema(disco: str, inizio: int, settore: int = SETTORE) -> str | None:
    """Il boot-uuid di \\anathema\\xargs.txt se c'è già un caricatore di Anathema in quella EFI ('' se c'è la cartella
    ma non si legge), None se non c'è."""
    img = f"{disco}@@{inizio * settore}"
    if _mtools("dir", "-i", img, "::/anathema").returncode != 0:
        return None
    r = _mtools("copy", "-n", "-i", img, "::/anathema/xargs.txt", "-")
    m = re.search(r"boot-uuid=([0-9A-Fa-f-]{36})", r.stdout.decode(errors="replace")) if r.returncode == 0 else None
    return m.group(1).lower() if m else ""


def scegli_esp(disco: str, tab: dict, serve: int, m27_uuid: str = "", cancella: int = 0) -> tuple[dict | None, str]:
    """La partizione EFI da usare ({'n', 'inizio', 'fine'}) e perché; None = ne serve una nuova."""
    motivi = []
    for p in [p for p in tab["parti"] if p["tipo"] == GPT_EFI and p["n"] != cancella]:
        libera = esp_libera(disco, p["inizio"], tab["settore"])
        if libera is None:
            motivi.append(f"la partizione EFI {p['n']} non si apre")
            continue
        gia = esp_anathema(disco, p["inizio"], tab["settore"])
        if gia is not None and (not gia or gia != (m27_uuid or "").lower()):
            motivi.append(f"nella partizione EFI {p['n']} c'è già il caricatore di un altro macOS 27")
            continue
        if gia is None and libera < serve:
            motivi.append(f"la partizione EFI {p['n']} ha solo {libera // 2**20} MiB liberi (ne servono {-(-serve // 2**20)})")
            continue
        return {"n": p["n"], "inizio": p["inizio"], "fine": p["fine"]}, \
            f"il caricatore va nella partizione EFI {p['n']} che c'è già, in \\anathema\\"
    if not motivi:
        motivi.append("sul disco non c'è una partizione EFI")
    return None, "; ".join(motivi) + ": se ne fa una nuova"


def esp_serve(cartella: str) -> int:
    """Byte che servono nella partizione EFI per i file del caricatore (a blocchi di 4 KiB), più 8 MiB di margine."""
    tot = 0
    for radice, _cartelle, file in os.walk(cartella or "/nessuna"):
        tot += sum(-(-os.path.getsize(os.path.join(radice, f)) // 4096) * 4096 for f in file)
    return tot + 8 * 2**20


def applica(disco: str, file_json: str) -> int:
    """Le partizioni del piano, con una sola chiamata di sgdisk; poi si rilegge e si confronta. 0 = tutto come previsto."""
    with open(file_json, encoding="utf-8") as f:
        dati = json.load(f)
    prima, p = dati["tabella"], dati["piano"]
    if impronta(leggi_tabella(disco)) != impronta(prima):
        print("accanto: la tabella è cambiata dopo il piano: non scrivo niente", file=sys.stderr)
        return 3
    r = subprocess.run(["sgdisk", *sgdisk_argomenti(p), disco], capture_output=True, text=True)
    print((r.stdout + r.stderr).strip())
    problemi = confronta(prima, leggi_tabella(disco), p)
    for x in problemi:
        print(f"accanto: {x}", file=sys.stderr)
    if problemi:
        return 1
    print(f"partizioni a posto: macOS 27 nella {p['apfs_n']}" + (f", EFI nuova nella {p['esp_n']}" if p["esp_nuova"] else "")
          + (f", cancellata la {p['cancella']}" if p["cancella"] else "") + "; le altre sono identiche a prima")
    return 0


def _shell(v) -> str:
    return "'" + str(v).replace("'", "'\\''") + "'"


def main(argv: list) -> int:
    try:
        if len(argv) == 2 and argv[0] == "tabella":
            print(json.dumps(leggi_tabella(argv[1]), indent=1))
            return 0
        if len(argv) == 4 and argv[0] == "piano":
            disco = argv[1]
            with open(argv[2], "rb") as f:
                testa = f.read()
            with open(argv[3], "rb") as f:
                sb = f.read()
            tab = leggi_tabella(disco)
            if tab["tipo"] != "gpt":
                raise Errore("il disco non ha una tabella GPT: si può solo cancellare tutto")
            vista = os.environ.get("HML_DOVE_TABELLA", "")
            if not vista or vista != impronta(tab):
                raise Errore("la tabella delle partizioni non è più quella vista nella guida: non è stato scritto "
                             "niente, torna alla guida e scegli di nuovo")
            byte = contenitore(sb)
            src = sorgente(testa)
            if byte > (src["fine"] - src["inizio"] + 1) * SETTORE:
                raise Errore("il contenitore è più grande della sua partizione nel disco costruito")
            dove = os.environ.get("HML_DOVE", "")
            parte = int(os.environ.get("HML_DOVE_PARTE") or 0)
            serve = int(os.environ.get("HML_ESP_SERVE") or 0) or esp_serve(os.environ.get("HML_ESP_CARTELLA", ""))
            esp, perche = scegli_esp(disco, tab, serve,
                                     os.environ.get("HML_M27_UUID", ""), parte if dove == "partizione" else 0)
            try:
                p = piano(tab, dove, byte, esp, int(os.environ.get("HML_DOVE_INIZIO") or 0),
                          int(os.environ.get("HML_DOVE_FINE") or 0), parte,
                          int(os.environ.get("HML_ESP_NUOVA_MIB") or ESP_NUOVA_MIB))
            except Errore as exc:
                raise Errore(f"{exc} ({perche})" if esp is None else str(exc)) from None
            valori = {f"ACC_{k.upper()}": v for k, v in p.items()}
            altre = [q for q in tab["parti"] if q["tipo"] == GPT_EFI]
            valori.update(ACC_FALLBACK=int(esp is None and not altre), ACC_ESP_SERVE=serve, ACC_CONTENITORE=byte, ACC_SORGENTE=src["inizio"] * SETTORE, ACC_ESP_PERCHE=perche,
                          ACC_SGDISK=" ".join(sgdisk_argomenti(p)), ACC_IMPRONTA=impronta(tab))
            if os.environ.get("HML_ACCANTO_JSON"):     # per «controlla», dopo sgdisk
                with open(os.environ["HML_ACCANTO_JSON"], "w", encoding="utf-8") as f:
                    json.dump({"tabella": tab, "piano": p}, f)
            for k, v in valori.items():
                print(f"{k}={_shell(v)}")
            return 0
        if len(argv) == 2 and argv[0] == "sorgente":
            with open(argv[1], "rb") as f:
                print(sorgente(f.read())["inizio"] * SETTORE)
            return 0
        if len(argv) == 3 and argv[0] == "applica":
            return applica(argv[1], argv[2])
        if len(argv) == 3 and argv[0] == "controlla":
            with open(argv[2], encoding="utf-8") as f:
                dati = json.load(f)
            problemi = confronta(dati["tabella"], leggi_tabella(argv[1]), dati["piano"])
            for r in problemi:
                print(r)
            return 1 if problemi else 0
    except Errore as exc:
        print(f"accanto: {exc}", file=sys.stderr)
        return 3
    except (OSError, ValueError, KeyError) as exc:
        print(f"accanto: {exc}", file=sys.stderr)
        return 4
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
