#!/usr/bin/env python3
"""Prova di metal-iop.py su una cache dyld finta (due file, un CoreDisplay di pochi byte) e su un disco GPT finto.

    python3 prova.py

Nessun file di Apple: solo le strutture (intestazione, mappe, simboli, firma) con numeri inventati. La firma attesa la
rifà da zero `firma()` qui sotto, che non usa niente di metal-iop.py.
"""
import contextlib
import hashlib
import importlib.util
import io
import plistlib
import re
import struct
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path

QUI = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("metal_iop", QUI.parent / "metal-iop.py")
mi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mi)

VA = 0x7FF800000000
CODICE, DATI, LINK = 0x0, 0x40000000, 0x50000000      # distanze da VA; LINK sta nel secondo file (.01)
F_TESTO, F_DATI, LIMITE = 0x4000, 0xC000, 0x10000     # distanze nel primo file; LIMITE = inizio della firma
FUNZ = 0x3F60                                         # la funzione, dentro __TEXT (come nella vera: vicino a fine pagina)
SITO = F_TESTO + FUNZ
PRIMA, DOPO = bytes.fromhex("31c0c3"), bytes.fromhex("803d16")
FORN = F_TESTO + 0x2100                               # il byte del fornitore (un'altra pagina)
FORN_VICINO = F_TESTO + 0x3E00                        # nella stessa pagina della funzione


def firma(d, limite, impronte_di=None):
    """La firma ad hoc a pagine da 4 KiB del file `d` (bytearray), scritta a `limite`."""
    testa, pagine = 88, -(-limite // 4096)
    ident = b"cache.finta\0"
    fine_ident = testa + len(ident)
    lunga = fine_ident + 32 * pagine
    req = struct.pack(">III", 0xFADE0C01, 12, 0)
    totale = 28 + lunga + len(req)
    struct.pack_into("<QQ", d, 0x28, limite, (totale + 16383) // 16384 * 16384)
    fonte = impronte_di or d
    cd = struct.pack(">IIIIIIIIIBBBB", 0xFADE0C02, lunga, 0x20400, 2, fine_ident, testa, 0, pagine, limite, 32, 2, 0, 12)
    cd = cd.ljust(testa, b"\0") + ident
    cd += b"".join(hashlib.sha256(fonte[i:min(i + 4096, limite)]).digest() for i in range(0, limite, 4096))
    sb = struct.pack(">IIIIIII", 0xFADE0CC0, totale, 2, 0, 28, 2, 28 + lunga) + cd + req
    return bytes(d[:limite]) + sb.ljust((totale + 16383) // 16384 * 16384, b"\0")


def cache(tre=PRIMA, con_simbolo=True, uid=None, forn=1, dove_forn=FORN, doppio=False):
    """{nome: byte} dei due file; `tre` = i primi tre byte della funzione, `forn` = il byte del fornitore (None: i byte
    intorno non ci sono), `doppio`: i byte intorno due volte."""
    d = bytearray((i * 7 + (i >> 8)) & 0xFF for i in range(LIMITE))
    d[:0x1000] = bytes(0x1000)
    d[:16] = b"dyld_v1  x86_64\0"
    struct.pack_into("<II", d, 0x10, 0x200, 2)
    d[0x58:0x68] = uuid.UUID(uid or "11111111-2222-3333-4444-555555555555").bytes
    struct.pack_into("<QQQ", d, 0x200, VA + CODICE, 0x8000, F_TESTO)
    struct.pack_into("<QQQ", d, 0x220, VA + DATI, 0x4000, F_DATI)
    struct.pack_into("<II", d, 0x1C0, 0x300, 1)
    struct.pack_into("<QQQI", d, 0x300, VA, 0, 0, 0x400)
    d[0x400:0x400 + len(mi.CD) + 1] = mi.CD.encode() + b"\0"

    # il secondo file: simboli e nomi
    nomi, voci = b"\0", b""
    for nome, valore in [("__ZN11CoreDisplay10EnableWSAAEv", VA + 0x3000), (mi.FUNZIONE if con_simbolo else "_altro", VA + FUNZ)]:
        voci += struct.pack("<IBBHQ", len(nomi), 0x0F, 1, 0, valore)
        nomi += nome.encode() + b"\0"
    e = bytearray(0x8000)
    e[:16] = b"dyld_v1  x86_64\0"
    struct.pack_into("<II", e, 0x10, 0x200, 1)
    struct.pack_into("<QQQ", e, 0x200, VA + LINK, 0x4000, 0x4000)
    e[0x4100:0x4100 + len(voci)] = voci
    e[0x4800:0x4800 + len(nomi)] = nomi

    def seg(nome, va, grande, da):
        return struct.pack("<II16sQQQQIIII", 0x19, 72, nome, va, grande, da, grande, 7, 5, 0, 0)
    # le distanze del LINKEDIT sono quelle del file originale, non della cache: si usa solo la differenza
    lc = seg(b"__TEXT", VA, 0x8000, 0) + seg(b"__DATA_DIRTY", VA + DATI, 0x4000, 0) + seg(b"__LINKEDIT", VA + LINK, 0x4000, 0x9000)
    lc += struct.pack("<IIIIII", 2, 24, 0x9100, 2, 0x9800, len(nomi))
    d[F_TESTO:F_TESTO + 32 + len(lc)] = struct.pack("<IIIIIIII", 0xFEEDFACF, 0x01000007, 3, 6, 4, len(lc), 0, 0) + lc
    # la funzione: confronto di un byte dei dati (distanza che finisce per 0x16, come nella vera), salto, il seguito
    dato = VA + DATI + 0x1000
    dato += (0x16 - (dato - (VA + FUNZ + 7))) & 0xFF
    corpo = b"\x80\x3d" + struct.pack("<i", dato - (VA + FUNZ + 7)) + b"\x01\x75\x51\x48\x83\x3d" + bytes(4) + b"\xff"
    assert corpo[:3] == DOPO
    d[SITO:SITO + len(corpo)] = tre + corpo[3:]
    for a in ([dove_forn, F_TESTO + 0x1800] if doppio else [dove_forn]) if forn is not None else []:
        d[a - 8:a + 14] = mi.FORN_PRIMA + bytes([forn]) + mi.FORN_DOPO
    return {mi.BASE: firma(d, LIMITE), mi.BASE + ".01": bytes(e)}


def esegui(funz):
    """(uscita, testo): il testo di sys.exit conta come uscita 1."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            r = funz()
        except SystemExit as e:
            return 1, out.getvalue() + str(e.code)
    return r, out.getvalue()


PL = "com.apple.CoreDisplay.plist"


def pref(**k):
    return plistlib.dumps(k, fmt=plistlib.FMT_BINARY)


def cartella(file_, verifica=False, *opz):
    """Lancia metal-iop su una cartella: (uscita, testo, file dopo)."""
    with tempfile.TemporaryDirectory() as t:
        for n, b in file_.items():
            (Path(t) / n).write_bytes(b)
        r = subprocess.run([mi.sys.executable, "-I", "-X", "utf8", str(QUI.parent / "metal-iop.py"), "--cartella", t,
                            *(["--verifica"] if verifica else []), *opz], capture_output=True, text=True,
                           encoding="utf-8")
        return r.returncode, r.stdout + r.stderr, {n: (Path(t) / n).read_bytes() for n in file_}


class ProvaIop(unittest.TestCase):
    def test_toglie_e_rifirma(self):
        prima, attesa = cache(), cache(DOPO)
        uscita, testo, dopo = cartella(prima)
        self.assertEqual(uscita, 0, testo)
        self.assertIn("trovata per simbolo", testo)
        self.assertEqual(dopo, attesa)                  # identica alla cache mai corretta, firmata da zero
        a, b = prima[mi.BASE], dopo[mi.BASE]
        diversi = [i for i in range(len(a)) if a[i] != b[i]]
        self.assertEqual(diversi[:3], [SITO, SITO + 1, SITO + 2])
        self.assertLess(diversi[3], len(a))
        self.assertLessEqual(diversi[-1] - diversi[3], 31)     # il resto è una sola impronta
        # una seconda volta non cambia niente
        uscita, testo, ancora = cartella(dopo)
        self.assertEqual((uscita, ancora), (0, dopo), testo)
        self.assertNotIn("SCRITTO", testo)

    def test_verifica_non_scrive(self):
        for tre, attesa in ((PRIMA, 3), (DOPO, 0)):
            f = cache(tre)
            uscita, testo, dopo = cartella(f, verifica=True)
            self.assertEqual(uscita, attesa, testo)
            self.assertEqual(dopo, f)
            self.assertIn("tutte le pagine corrispondono (16)", testo)

    def test_senza_simbolo(self):
        uscita, testo, dopo = cartella(cache(con_simbolo=False))
        self.assertEqual(uscita, 0, testo)
        self.assertIn("byte vicini", testo)
        self.assertEqual(dopo, cache(DOPO, con_simbolo=False))

    def resta(self, f, messaggio):
        uscita, testo, dopo = cartella(f)
        self.assertEqual(uscita, 1, testo)
        self.assertIn(messaggio, testo)
        self.assertEqual(dopo, f)

    def test_byte_diversi(self):
        self.resta(cache(bytes.fromhex("554889")), "i primi tre byte sono 554889")

    def test_cache_nota_altro_posto(self):
        self.resta(cache(uid=mi.UUID_NOTA), "in questa cache la funzione deve essere a")

    def test_impronta_gia_sbagliata(self):
        f = cache()
        d = bytearray(f[mi.BASE])
        d[SITO + 40] ^= 1                               # stessa pagina, lontano dalla funzione
        self.resta({**f, mi.BASE: bytes(d)}, "non corrisponde alla sua impronta")

    def test_altra_pagina_rovinata(self):
        f = cache()
        d = bytearray(f[mi.BASE])
        d[0x2000] ^= 1
        uscita, testo, _ = cartella({**f, mi.BASE: bytes(d)}, verifica=True)
        self.assertEqual(uscita, 1, testo)
        self.assertIn("1 pagine non corrispondono alla firma (la prima: 2)", testo)

    def test_interrotta_a_meta(self):
        f = cache()
        d = bytearray(f[mi.BASE])
        d[SITO:SITO + 3] = DOPO                         # byte già scritti, impronta ancora vecchia
        uscita, testo, dopo = cartella({**f, mi.BASE: bytes(d)})
        self.assertEqual(uscita, 0, testo)
        self.assertEqual(dopo, cache(DOPO))

    # --- come `build --gpu` (Anathema c87e5d82): byte del fornitore e fix39 ---

    def test_fornitore_spento_di_base(self):
        uscita, testo, dopo = cartella(cache())
        self.assertEqual((uscita, dopo), (0, cache(DOPO)), testo)
        self.assertIn("byte del fornitore: dyld_shared_cache_x86_64+%d = 1 (sconosciuto" % FORN, testo)

    def test_fornitore(self):
        for dove in (FORN, FORN_VICINO):            # in un'altra pagina e nella stessa della funzione
            uscita, testo, dopo = cartella(cache(dove_forn=dove), False, "--fornitore")
            self.assertEqual(uscita, 0, testo)
            self.assertEqual(dopo, cache(DOPO, forn=2, dove_forn=dove))
            self.assertIn("SCRITTO: fornitore 01 -> 02", testo)
            uscita, testo, ancora = cartella(dopo, False, "--fornitore")
            self.assertEqual((uscita, ancora), (0, dopo), testo)
            self.assertNotIn("SCRITTO", testo)

    def test_fornitore_verifica(self):
        f = cache(DOPO)
        uscita, testo, dopo = cartella(f, True, "--fornitore")
        self.assertEqual((uscita, dopo), (3, f), testo)
        self.assertIn("ancora da fare: fornitore", testo)
        self.assertEqual(cartella(f, True)[0], 0)       # senza --fornitore: fix40 già tolta basta

    def test_copia_gpu(self):
        """Una copia di `build --gpu`: fix40 fuori, byte 2, nessuna preferenza di fix39. Niente da fare."""
        f = cache(DOPO, forn=2)
        uscita, testo, dopo = cartella(f, False, "--come-gpu")
        self.assertEqual((uscita, dopo), (0, f), testo)
        self.assertIn("copia costruita con `--gpu`", testo)
        self.assertNotIn("SCRITTO", testo)

    def test_fornitore_mancante_o_doppio(self):
        self.assertIn("i byte intorno non ci sono", cartella(cache(forn=None))[1])     # senza --fornitore va
        for f, msg in ((cache(forn=None), "non si trova"), (cache(doppio=True), "2 punti con i byte intorno")):
            uscita, testo, dopo = cartella(f, False, "--fornitore")
            self.assertEqual((uscita, dopo), (1, f), testo)
            self.assertIn(msg, testo)
        uscita, testo, dopo = cartella(cache(forn=7), False, "--fornitore")       # byte né 1 né 2: non riconosciuto
        self.assertEqual(uscita, 1, testo)

    def test_interrotta_due_punti_stessa_pagina(self):
        f = cache(dove_forn=FORN_VICINO)
        d = bytearray(f[mi.BASE])
        d[SITO:SITO + 3] = DOPO                         # fix40 già scritta, byte del fornitore no, impronta vecchia
        uscita, testo, dopo = cartella({**f, mi.BASE: bytes(d)}, False, "--fornitore")
        self.assertEqual(uscita, 0, testo)
        self.assertEqual(dopo, cache(DOPO, forn=2, dove_forn=FORN_VICINO))

    def test_fix39(self):
        f = {**cache(), PL: pref(useIOP=False, useIOP_onIG=False, altra=3)}
        uscita, testo, dopo = cartella(f)                         # spento di base
        self.assertEqual((uscita, dopo[PL]), (0, f[PL]), testo)
        self.assertIn("fix39: presente (useIOP=NO, useIOP_onIG=NO)", testo)
        uscita, testo, dopo = cartella(f, True, "--fix39")
        self.assertEqual((uscita, dopo), (3, f), testo)
        uscita, testo, dopo = cartella(f, False, "--fix39")
        self.assertEqual(uscita, 0, testo)
        self.assertEqual(plistlib.loads(dopo[PL]), {"altra": 3})
        self.assertEqual(dopo[mi.BASE], cache(DOPO)[mi.BASE])
        self.assertEqual(cartella(dopo, True, "--fix39")[0], 0)

    def test_fix39_si_resta(self):
        f = {**cache(DOPO), PL: pref(useIOP=True, useIOP_onIG=False)}
        uscita, testo, dopo = cartella(f, False, "--fix39")
        self.assertEqual(uscita, 0, testo)
        self.assertEqual(plistlib.loads(dopo[PL]), {"useIOP": True})

    def test_come_gpu(self):
        f = {**cache(), PL: pref(useIOP=False, useIOP_onIG=False)}
        uscita, testo, dopo = cartella(f, False, "--come-gpu")
        self.assertEqual(uscita, 0, testo)
        self.assertEqual({k: v for k, v in dopo.items() if k != PL}, cache(DOPO, forn=2))
        self.assertEqual(plistlib.loads(dopo[PL]), {})
        uscita, testo, _ = cartella(dopo, True, "--come-gpu")
        self.assertEqual(uscita, 0, testo)
        self.assertIn("copia costruita con `--gpu`", testo)
        self.assertIn("e senza fix39", testo)

    def test_disco(self):
        """Un disco GPT con la cache a pezzi sparsi; apfs-edit finto con le stesse righe di Anathema v0.1.0-beta1."""
        f, base, bs = cache(), 0x100000, 4096
        disco = bytearray(0x200000)
        disco[512:520] = b"EFI PART"
        struct.pack_into("<QII", disco, 512 + 72, 2, 128, 128)
        struct.pack_into("<QQ", disco, 1024 + 128 + 32, base // 512, 0x1FFFFF // 512)       # partizione 2
        disco[base + 32:base + 36] = b"NXSB"
        struct.pack_into("<I", disco, base + 36, bs)
        libero, stat, prefs, scritte = 200, {}, {"dati": pref(useIOP=False, useIOP_onIG=False)}, []
        for nome, b in f.items():
            righe, da = [f"{nome}: inode 42 parent 2 private 42 mode 100755", f"  dstream size {len(b)} alloced {len(b)} crypto 0"], 0
            for n in (3, 5, 1000):                      # pezzi in ordine inverso nel disco; la funzione sta nel secondo
                pezzo = b[da:da + n * bs]
                if not pezzo:
                    break
                libero -= -(-len(pezzo) // bs) + 1
                disco[base + libero * bs:base + libero * bs + len(pezzo)] = pezzo
                righe.append(f"  extent @{da} len {len(pezzo)} block {libero}")
                da += len(pezzo)
            stat[mi.NEL_DISCO + nome] = "\n".join(righe)

        def finto(_am, dove, *a):
            if not dove.endswith("@p2"):
                return subprocess.CompletedProcess(a, 1, "", "error: no APFS container superblock (NXSB) at the start")
            if not a:
                t = ('container: transaction 2, 256 blocks of 4096 bytes, 9 free\n  cleanly unmounted\n'
                     '  volume "M27" role none editable\n  volume "Preboot" role preboot editable')
            elif a[2] == "ls":
                t = "".join(f"- {i:>10} {n}\n" for i, n in enumerate([*f, mi.BASE + ".map", "dyld_shared_cache_arm64e"]))
            elif a[2] == "get":
                self.assertEqual(a[3:], (mi.PREF, "--out", a[5]))
                Path(a[5]).write_bytes(prefs["dati"])
                t = ""
            elif a[2] == "put":                         # solo le preferenze, solo con --fix39
                self.assertEqual((a[3], a[6:]), (mi.PREF, ("--mode", "644", "--owner", "0:0")))
                prefs["dati"] = Path(a[5]).read_bytes()
                scritte.append(a[3])
                t = ""
            else:
                self.assertEqual(a[2], "stat")
                t = stat[a[3]]
            return subprocess.CompletedProcess(a, 0, t, "")

        def rileggi(d):
            return {n: b"".join(d[base + int(k) * bs:base + int(k) * bs + int(lungo)] for lungo, k in
                                re.findall(r"extent @\d+ len (\d+) block (\d+)", stat[mi.NEL_DISCO + n])) for n in f}
        vero, mi.ae = mi.ae, finto
        try:
            with tempfile.TemporaryDirectory() as t:
                img = Path(t) / "disco.raw"
                img.write_bytes(disco)
                self.assertEqual(rileggi(disco), f)

                def lancia(*opz):
                    mi.sys.argv = ["metal-iop.py", "--am", "finto", "--img", str(img), *opz]
                    return esegui(mi.main)
                uscita, testo = lancia("--verifica")
                self.assertEqual((uscita, img.read_bytes()), (3, bytes(disco)), testo)
                uscita, testo = lancia()
                self.assertEqual(uscita, 0, testo)
                dopo = img.read_bytes()
                self.assertEqual(rileggi(dopo), cache(DOPO))
                self.assertLessEqual(sum(a != b for a, b in zip(disco, dopo)), 35)
                self.assertEqual(lancia("--verifica")[0], 0)
                self.assertEqual(scritte, [])           # senza --fix39 le preferenze non si toccano
                self.assertEqual(lancia("--verifica", "--come-gpu")[0], 3)
                uscita, testo = lancia("--come-gpu")
                self.assertEqual(uscita, 0, testo)
                self.assertEqual((rileggi(img.read_bytes()), plistlib.loads(prefs["dati"]), scritte),
                                 (cache(DOPO, forn=2), {}, [mi.PREF]))
                self.assertEqual(lancia("--verifica", "--come-gpu")[0], 0)
        finally:
            mi.ae = vero


if __name__ == "__main__":
    unittest.main(verbosity=2)
