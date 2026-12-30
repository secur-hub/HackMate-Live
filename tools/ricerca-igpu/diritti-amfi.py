#!/usr/bin/env python3
"""I diritti (entitlements) dei nostri pezzi firmati e che cosa ne farebbe AnathemaAMFI del `main` nuovo di Anathema.

Dal commit `b473d35b` (#415, nel `main` `d7a1104`, non nella 0.1.x) AnathemaAMFI rifiuta all'avvio ogni programma che
non è nella lista di fiducia della collezione (trust cache, `084301ec`) e che dichiara un diritto riservato ad Apple:
`com.apple.private.*` (tranne `com.apple.private.signing-identifier`), `com.apple.rootless.*`,
`com.apple.system-task-ports*`, `task_for_pid-allow`, `com.apple.keystore.*`, `com.apple.applekeystore.*`
(devid.c, `ent_class`). Vale per ogni firma fuori lista: ad hoc, del linker, nostra o di Apple (per esempio un pezzo di
Tahoe copiato con la sua firma). Un blocco di diritti che non si legge è rifiutato anche lui. Conta solo il CDHash: niente
eccezioni per percorso, identità o tipo di firma. `anx_ent_refuse=0` lo scrive soltanto (solo per la diagnosi).

    diritti-amfi.py [--giudice BIN] [--lista XKC|LISTA] [--scrivi-lista NUOVA [--tutti]] [--voci VOCI] [--severo]
                    FILE_O_CARTELLA...

Per ogni Mach-O (le parti x86_64) dice: tipo di firma, identità, CDHash, i nomi dei diritti con la loro classe e
l'esito: «nessun diritto», «diritti ammessi», «in lista» oppure «RIFIUTATO ALL'AVVIO». Scrive solo nomi e numeri, mai
il contenuto dei file (che possono essere di Apple).

--giudice BIN   il programma giudice.c (diritti-amfi/), compilato con devid.c e trustcache.c della versione di Anathema
                che si usa: allora l'esito è quello del codice vero di AnathemaAMFI, e se non coincide con il nostro
                riassunto si dice (ed è un errore).
--lista F       la lista di fiducia: un xkc.bin, un AnathemaAMFI con la lista dentro, oppure il file della lista (ANTC).
                Un pezzo il cui CDHash vi compare con un segno «piattaforma» non viene controllato.
--scrivi-lista NUOVA  scrive la lista di --lista più i CDHash dei pezzi che sarebbero rifiutati (con --tutti: di tutti i
                pezzi firmati), segno 8 («programma di Apple cambiato e rifirmato»), stessa UUID. Poi:
                    anathema-media trust-cache-embed xkc.bin NUOVA
                ATTENZIONE: un pezzo in lista diventa un programma di piattaforma per il kernel e passa `anchor apple`.
                È un rilassamento: da usare solo per un pezzo che ha davvero bisogno di quel diritto.
--voci VOCI     scrive in VOCI una riga per ogni CDHash di ogni pezzo firmato: «CDHash in esadecimale, tipo di hash,
                nome del pezzo», separati da tabulazioni. Non serve la lista: la usa chiavetta-intel.sh
                (HML_LISTA_VOCI, collezione-anathema.py aggiungi) per mettere nella lista della chiavetta i pezzi
                che cambiamo nel disco (prove con la lista accesa, metal in prova-igpu-macos). Stesso rilassamento di
                --scrivi-lista.
--severo        esce con 3 se qualche pezzo sarebbe rifiutato.
"""
import argparse
import hashlib
import os
import plistlib
import struct
import subprocess
import sys
import tempfile

CPU_X86_64 = 0x01000007
LC_CODE_SIGNATURE = 0x1D
SB_MAGIC, CD_MAGIC, ENT_MAGIC, DER_MAGIC, CMS_MAGIC = 0xFADE0CC0, 0xFADE0C02, 0xFADE7171, 0xFADE7172, 0xFADE0B01
SLOT_CD, SLOT_ENT, SLOT_DER, SLOT_CMS = 0, 5, 7, 0x10000
HASH = {1: "sha1", 2: "sha256", 3: "sha256", 4: "sha384", 5: "sha512"}
# OID 1.2.840.113635.100.6.22: certificato «Mac platform» di Apple (la firma dei programmi di sistema)
OID_PIATTAFORMA = bytes.fromhex("06092a864886f763640616")
SLOT_MARK = b"AnathemaTCSlot1\0"
FLAG_PIATTAFORMA = 1 | 2 | 8          # m27aot, Apple invariato, Apple cambiato: i segni che fanno «piattaforma»
FLAG_NO_PLATFORM = 4
FLAG_NOSTRO = 8


def classe(k):
    """La classe di un diritto come in AnathemaAMFI (devid.c, ent_class, `main` d7a1104)."""
    if k == "com.apple.private.signing-identifier":
        return "libero"
    if (k.startswith(("com.apple.private.", "com.apple.rootless.", "com.apple.system-task-ports",
                      "com.apple.keystore.", "com.apple.applekeystore.")) or k == "task_for_pid-allow"):
        return "solo-piattaforma"
    if k == "com.apple.application-identifier" or k.startswith("com.apple.security.application-groups"):
        return "morbido"
    if k in ("com.apple.security.app-sandbox", "com.apple.security.app-protection"):
        return "sandbox"
    if (k.startswith("com.apple.security.") or k == "com.apple.developer.hardened-process"
            or k.startswith("com.apple.developer.hardened-process.")):
        return "libero"
    if (k.startswith("com.apple.developer.") or k in ("keychain-access-groups", "com.apple.tcc.delegated-services",
                                                       "beta-reports-active")):
        return "esente"
    return "riservato"


# --- Mach-O e firma ---------------------------------------------------------------------------------------------------

def parti_x86_64(d):
    """(numero, byte) di ogni parte x86_64 di un Mach-O singolo o universale; [] se non è un Mach-O."""
    if len(d) < 32:
        return []
    m = d[:4]
    if m == b"\xcf\xfa\xed\xfe":
        return [(0, d)] if struct.unpack_from("<I", d, 4)[0] == CPU_X86_64 else []
    if m in (b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"):
        n = struct.unpack_from(">I", d, 4)[0]
        if n > 64:
            return []        # 0xcafebabe è anche la classe Java: non un Mach-O
        largo = m == b"\xca\xfe\xba\xbf"
        out = []
        for i in range(n):
            if largo:
                t, _, off, size = struct.unpack_from(">iiQQ", d, 8 + 32 * i)
            else:
                t, _, off, size = struct.unpack_from(">iiII", d, 8 + 20 * i)
            if t == CPU_X86_64 and off + size <= len(d):
                out.append((i, d[off:off + size]))
        return out
    return []


def superblob(s):
    """I byte della firma (superblob) di una parte, o None."""
    ncmds = struct.unpack_from("<I", s, 16)[0]
    p = 32
    for _ in range(ncmds):
        if p + 8 > len(s):
            return None
        cmd, size = struct.unpack_from("<II", s, p)
        if cmd == LC_CODE_SIGNATURE:
            off, n = struct.unpack_from("<II", s, p + 8)
            return s[off:off + n] if off + n <= len(s) else None
        if size < 8:
            return None
        p += size
    return None


def blobs(sb):
    """[(slot, magic, byte del blob)] di un superblob valido, [] altrimenti."""
    if len(sb) < 12 or struct.unpack_from(">I", sb, 0)[0] != SB_MAGIC:
        return []
    lung, n = struct.unpack_from(">II", sb, 4)
    lung = min(lung, len(sb))
    out = []
    for i in range(n):
        if 12 + 8 * i + 8 > lung:
            break
        t, off = struct.unpack_from(">II", sb, 12 + 8 * i)
        if off + 8 > lung:
            continue
        m, bl = struct.unpack_from(">II", sb, off)
        out.append((t, m, sb[off:off + min(bl, lung - off)]))
    return out


def der_chiavi(d):
    """Le chiavi dei diritti in forma DER: [APPLICATION 16] { INTEGER, [CONTEXT 16] { SEQUENCE { UTF8String, valore } } }."""
    def tlv(b, p):
        if p + 2 > len(b):
            raise ValueError("DER tagliato")
        tag, ln = b[p], b[p + 1]
        p += 2
        if tag & 0x1F == 0x1F:          # tag lungo (APPLICATION 16 e CONTEXT 16 stanno in un byte: 0x70, 0xb0)
            raise ValueError("tag DER lungo")
        if ln & 0x80:
            k = ln & 0x7F
            if not 0 < k <= 4 or p + k > len(b):
                raise ValueError("lunghezza DER")
            ln = int.from_bytes(b[p:p + k], "big")
            p += k
        if p + ln > len(b):
            raise ValueError("DER oltre la fine")
        return tag, b[p:p + ln], p + ln
    tag, app, _ = tlv(d, 0)
    if tag != 0x70:
        raise ValueError("non è un blocco di diritti DER")
    tag, _, p = tlv(app, 0)
    if tag != 0x02:
        raise ValueError("manca la versione")
    tag, diz, _ = tlv(app, p)
    if tag != 0xB0:
        raise ValueError("manca il dizionario")
    chiavi, p = [], 0
    while p < len(diz):
        tag, coppia, p = tlv(diz, p)
        if tag != 0x30:
            raise ValueError("coppia non SEQUENCE")
        tag, k, _ = tlv(coppia, 0)
        if tag != 0x0C:
            raise ValueError("chiave non UTF8String")
        chiavi.append(k.decode("utf-8", "replace"))
    return chiavi


def firma(s):
    """Quello che serve della firma di una parte: dizionario, o None se non è firmata."""
    sb = superblob(s)
    if not sb:
        return None
    f = {"sb": sb, "cdhash": [], "ident": None, "adhoc": False, "cms": False, "piattaforma_apple": False,
         "chiavi": [], "errore": None, "blocchi": 0}
    for t, m, b in blobs(sb):
        if m == CD_MAGIC and (t == SLOT_CD or 0x1000 <= t < 0x1005) and len(b) >= 44:
            flags, _, ident_off = struct.unpack_from(">III", b, 12)
            tipo = b[37]
            if tipo in HASH:
                f["cdhash"].append((hashlib.new(HASH[tipo], b).digest()[:20], tipo))
            if f["ident"] is None and ident_off < len(b):
                f["ident"] = b[ident_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            f["adhoc"] |= bool(flags & 2)
        elif t == SLOT_CMS and m == CMS_MAGIC and len(b) > 8:
            f["cms"] = True
            f["piattaforma_apple"] = OID_PIATTAFORMA in b
        elif (t, m) in ((SLOT_ENT, ENT_MAGIC), (SLOT_DER, DER_MAGIC)) and len(b) > 8:
            f["blocchi"] += 1
            try:
                if m == ENT_MAGIC:
                    v = plistlib.loads(b[8:])
                    if not isinstance(v, dict):
                        raise ValueError("non è un dizionario")
                    f["chiavi"] += [str(k) for k in v]
                else:
                    f["chiavi"] += der_chiavi(b[8:])
            except Exception as e:      # AnathemaAMFI rifiuta un blocco che non si legge
                f["errore"] = f"blocco di diritti illeggibile ({type(e).__name__})"
    f["chiavi"] = sorted(set(f["chiavi"]))
    return f


# --- la lista di fiducia ----------------------------------------------------------------------------------------------

def leggi_lista(d):
    """(uuid, {cdhash: (tipo, segni)}) dalla lista ANTC, da sola o nel posto per lei di un AnathemaAMFI/xkc.bin."""
    i = d.find(SLOT_MARK)
    if i >= 0:
        if d.find(SLOT_MARK, i + 1) >= 0:
            sys.exit("lista: più di un posto per la lista di fiducia")
        stanza, lung = struct.unpack_from("<II", d, i + 16)
        if lung == 0:
            sys.exit("lista: il posto c'è ma è vuoto (collezione senza lista)")
        d = d[i + 24:i + 24 + min(lung, stanza)]
    if d[:4] != b"ANTC" or struct.unpack_from("<I", d, 4)[0] != 1:
        sys.exit("lista: non è una lista ANTC versione 1")
    n = struct.unpack_from("<I", d, 24)[0]
    if len(d) != 32 + 22 * n + 32 or hashlib.sha256(d[:-32]).digest() != d[-32:]:
        sys.exit("lista: grandezza o somma di controllo sbagliate (AnathemaAMFI non la userebbe)")
    voci = {}
    for k in range(n):
        e = d[32 + 22 * k:32 + 22 * k + 22]
        voci[e[:20]] = (e[20], e[21])
    return d[8:24], voci


def scrivi_lista(uuid, voci):
    """La lista ANTC (trustcache.rs, encode): ordinata per CDHash, segni uniti, SHA-256 in fondo."""
    out = b"ANTC" + struct.pack("<I", 1) + uuid + struct.pack("<II", len(voci), 0)
    for h in sorted(voci):
        out += h + bytes(voci[h])
    return out + hashlib.sha256(out).digest()


def segnato(voci, cdhash):
    """Come anx_tc_platform_mark: in lista con un segno di piattaforma e senza «non segnare»."""
    for h, _ in cdhash:
        v = voci.get(h)
        if v and not v[1] & FLAG_NO_PLATFORM and v[1] & FLAG_PIATTAFORMA:
            return True
    return False


# --- giudizio ---------------------------------------------------------------------------------------------------------

def esito_nostro(f, voci, rifiutate=("solo-piattaforma",)):
    if segnato(voci, f["cdhash"]):
        return "in lista", ""
    if not f["blocchi"]:
        return "nessun diritto", ""
    if f["errore"]:
        return "RIFIUTATO ALL'AVVIO", f["errore"]
    sp = [k for c in rifiutate for k in f["chiavi"] if classe(k) == c]
    if sp:
        return "RIFIUTATO ALL'AVVIO", sp[0]
    return "diritti ammessi", ""


def esito_giudice(giudice, f, lista_file):
    with tempfile.NamedTemporaryFile(suffix=".firma") as t:
        t.write(f["sb"])
        t.flush()
        r = subprocess.run([giudice, t.name, lista_file or "-"] + [h.hex() for h, _ in f["cdhash"]],
                           capture_output=True, text=True)
    if r.returncode not in (0, 1):
        sys.exit(f"giudice: {r.stderr.strip() or r.returncode}")
    esito, _, chiave = r.stdout.strip().partition("\t")
    return {"lista": "in lista", "nessuno": "nessun diritto", "ammessi": "diritti ammessi",
            "rifiutato": "RIFIUTATO ALL'AVVIO"}.get(esito, esito), chiave


def file_macho(percorsi):
    for p in percorsi:
        if os.path.isfile(p) and not os.path.islink(p):
            yield p, os.path.basename(p)
        elif os.path.isdir(p):
            for d, cartelle, nomi in os.walk(p):
                cartelle.sort()
                for n in sorted(nomi):
                    q = os.path.join(d, n)
                    if os.path.isfile(q) and not os.path.islink(q):
                        yield q, os.path.relpath(q, p)
        else:
            sys.exit(f"{p}: non c'è")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("percorsi", nargs="+")
    ap.add_argument("--giudice")
    ap.add_argument("--lista")
    ap.add_argument("--scrivi-lista")
    ap.add_argument("--tutti", action="store_true")
    ap.add_argument("--voci")
    ap.add_argument("--severo", action="store_true")
    ap.add_argument("--riservati", action="store_true", help="la regola di Anathema da installer-v0.1.3 in poi")
    A = ap.parse_args()
    # da installer-v0.1.3 AnathemaAMFI rifiuta fuori lista ogni diritto riservato, non solo quelli della piattaforma
    rifiutate = ("solo-piattaforma", "riservato", "esente") if A.riservati else ("solo-piattaforma",)
    if A.giudice:
        A.giudice = os.path.abspath(A.giudice)
    uuid, voci = None, {}
    if A.lista:
        with open(A.lista, "rb") as fh:
            uuid, voci = leggi_lista(fh.read())
    if A.scrivi_lista and not A.lista:
        sys.exit("--scrivi-lista vuole --lista (la lista del sistema installato, a cui si aggiunge)")
    lista_antc = None
    if A.giudice and A.lista:
        lista_antc = tempfile.NamedTemporaryFile(suffix=".antc", delete=False)
        lista_antc.write(scrivi_lista(uuid, voci))
        lista_antc.close()
    if A.lista:
        print(f"lista di fiducia: {len(voci)} voci, UUID {uuid.hex().upper()}")
    print(f"regola: AnathemaAMFI {'0.1.3 o più nuova (diritti riservati' if A.riservati else 'b473d35b (diritti solo per la piattaforma'} "
          f"fuori lista = avvio rifiutato); "
          f"giudice: {'codice vero di AnathemaAMFI' if A.giudice else 'riassunto in Python'}")
    rifiutati, nuovi, discordi, conta, righe_voci = [], {}, [], 0, []
    for p, nome in file_macho(A.percorsi):
        try:
            with open(p, "rb") as fh:
                d = fh.read()
        except OSError as e:
            print(f"{nome}: non leggibile ({e.strerror})")
            continue
        for i, s in parti_x86_64(d):
            conta += 1
            etichetta = nome if i == 0 else f"{nome} (parte {i})"
            f = firma(s)
            if f is None:
                print(f"{etichetta}: x86_64, NON firmato (il kernel lo tratta come codice senza firma)")
                continue
            tipo = ("CMS di Apple, piattaforma" if f["piattaforma_apple"] else "CMS") if f["cms"] else \
                ("ad hoc" if f["adhoc"] else "senza CMS")
            esito, chiave = esito_nostro(f, voci, rifiutate)
            if A.giudice:
                e2, k2 = esito_giudice(A.giudice, f, lista_antc.name if lista_antc else None)
                # con più diritti riservati il giudice nomina il primo nell'ordine del blocco, il riassunto il primo
                # in ordine alfabetico: basta che sia uno di quelli
                sp = {k for k in f["chiavi"] if classe(k) in rifiutate}
                if e2 != esito or (esito.startswith("RIFIUTATO") and not f["errore"] and k2 not in sp):
                    discordi.append(f"{etichetta}: giudice «{e2} {k2}», riassunto «{esito} {chiave}»")
                esito, chiave = e2, k2 or chiave
            hashes = ", ".join(f"{h.hex()}/{HASH[t]}" for h, t in f["cdhash"]) or "nessuno"
            print(f"{etichetta}: firma {tipo}, identità {f['ident'] or '?'}, CDHash {hashes}")
            if f["chiavi"]:
                print("    diritti: " + ", ".join(f"{k} [{classe(k)}]" for k in f["chiavi"]))
            print(f"    esito: {esito}{(' (' + chiave + ')') if chiave else ''}")
            if esito.startswith("RIFIUTATO"):
                rifiutati.append(etichetta)
            for h, t in f["cdhash"]:
                righe_voci.append(f"{h.hex()}\t{t}\t{etichetta}\n")
            if A.scrivi_lista and f["cdhash"] and (A.tutti or esito.startswith("RIFIUTATO")):
                for h, t in f["cdhash"]:
                    nuovi[h] = t
    print(f"\n{conta} parti x86_64 guardate; rifiutate all'avvio: {len(rifiutati)}"
          + (" (" + ", ".join(rifiutati) + ")" if rifiutati else ""))
    if lista_antc:
        os.unlink(lista_antc.name)
    if discordi:
        print("GIUDICE E RIASSUNTO NON COINCIDONO (va corretta classe() qui):\n  " + "\n  ".join(discordi))
        sys.exit(4)
    if A.scrivi_lista:
        for h, t in nuovi.items():
            vt, vf = voci.get(h, (t, 0))
            voci[h] = (vt, vf | FLAG_NOSTRO)
        with open(A.scrivi_lista, "wb") as o:
            o.write(scrivi_lista(uuid, voci))
        print(f"lista nuova {A.scrivi_lista}: {len(voci)} voci ({len(nuovi)} CDHash nostri, segno {FLAG_NOSTRO}); "
              f"poi: anathema-media trust-cache-embed xkc.bin {A.scrivi_lista}")
    if A.voci:
        with open(A.voci, "w", encoding="utf-8") as o:
            o.writelines(righe_voci)
        print(f"voci per la lista {A.voci}: {len(righe_voci)} CDHash")
    if A.severo and rifiutati:
        sys.exit(3)


if __name__ == "__main__":
    main()
