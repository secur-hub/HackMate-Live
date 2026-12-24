#!/usr/bin/env python3
"""Prova di diritti-amfi.py su Mach-O finti (firme scritte qui, diritti inventati) e su un programma vero compilato con
clang e lld come i nostri pezzi (-adhoc_codesign). Nessun file di Apple.

    python3 prova.py                 solo il riassunto in Python
    GIUDICE=BIN python3 prova.py     anche con il codice vero di AnathemaAMFI (diritti-amfi/giudice.c compilato)
"""
import hashlib
import importlib.util
import io
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

QUI = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("diritti_amfi", QUI.parent / "diritti-amfi.py")
da = importlib.util.module_from_spec(spec)
spec.loader.exec_module(da)
GIUDICE = os.environ.get("GIUDICE")


def blob(magic, corpo):
    return struct.pack(">II", magic, 8 + len(corpo)) + corpo


def cd(ident):
    """Una code directory minima (versione 0x20400), hash SHA-256, nessuna pagina."""
    nome = ident.encode() + b"\0"
    testa = struct.pack(">IIIIIIIBBBBI", 0x20400, 2, 88 + len(nome), 88, 0, 0, 0, 32, 2, 0, 12, 0)
    corpo = testa + b"\0" * (88 - 8 - len(testa)) + nome
    return blob(da.CD_MAGIC, corpo)


def der(chiavi):
    def tlv(tag, b):
        n = len(b)
        ln = bytes([n]) if n < 128 else bytes([0x82]) + n.to_bytes(2, "big")
        return bytes([tag]) + ln + b
    coppie = b"".join(tlv(0x30, tlv(0x0C, k.encode()) + tlv(0x01, b"\xff")) for k in chiavi)
    return tlv(0x70, tlv(0x02, b"\x01") + tlv(0xB0, coppie))


def macho(ident, xml=None, der_chiavi=None, xml_grezzo=None):
    """Un Mach-O x86_64 con solo LC_CODE_SIGNATURE e una firma: code directory più i diritti dati."""
    pezzi = [(da.SLOT_CD, cd(ident))]
    if xml is not None or xml_grezzo is not None:
        x = xml_grezzo if xml_grezzo is not None else plistlib.dumps({k: True for k in xml})
        pezzi.append((da.SLOT_ENT, blob(da.ENT_MAGIC, x)))
    if der_chiavi is not None:
        pezzi.append((da.SLOT_DER, blob(da.DER_MAGIC, der(der_chiavi))))
    off = 12 + 8 * len(pezzi)
    indice, dati = b"", b""
    for t, b in pezzi:
        indice += struct.pack(">II", t, off + len(dati))
        dati += b
    sb = struct.pack(">III", da.SB_MAGIC, off + len(dati), len(pezzi)) + indice + dati
    inizio = 0x1000
    testa = struct.pack("<IiiIIIII", 0xFEEDFACF, da.CPU_X86_64, 3, 6, 1, 16, 0, 0)
    lc = struct.pack("<IIII", da.LC_CODE_SIGNATURE, 16, inizio, len(sb))
    d = testa + lc
    return d + b"\0" * (inizio - len(d)) + sb, hashlib.sha256(pezzi[0][1]).digest()[:20]


def lancia(*args):
    out = io.StringIO()
    vecchio = sys.argv
    sys.argv = ["diritti-amfi.py", *args]
    codice = 0
    try:
        with redirect_stdout(out):
            da.main()
    except SystemExit as e:
        codice = e.code if isinstance(e.code, int) else 9
    finally:
        sys.argv = vecchio
    return codice, out.getvalue()


class Diritti(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def scrivi(self, nome, d):
        p = self.dir / nome
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(d)
        return p

    def giudica(self, *args):
        """Con il giudice se c'è (deve coincidere), altrimenti solo il riassunto."""
        c, t = lancia(*args)
        if GIUDICE:
            c2, t2 = lancia("--giudice", GIUDICE, *args)
            self.assertNotIn("NON COINCIDONO", t2, t2)
            self.assertEqual(c, c2, t2)
        return c, t

    def test_classi(self):
        self.assertEqual(da.classe("com.apple.private.signing-identifier"), "libero")
        for k in ("com.apple.private.tcc.allow", "com.apple.rootless.install", "com.apple.system-task-ports.read",
                  "task_for_pid-allow", "com.apple.keystore.device", "com.apple.applekeystore.can-do"):
            self.assertEqual(da.classe(k), "solo-piattaforma", k)
        self.assertEqual(da.classe("com.apple.security.cs.allow-jit"), "libero")
        self.assertEqual(da.classe("com.apple.security.app-sandbox"), "sandbox")
        self.assertEqual(da.classe("com.apple.developer.driverkit"), "esente")
        self.assertEqual(da.classe("com.apple.QuartzCore.displayable-context"), "riservato")

    def test_esiti(self):
        d, _ = macho("org.hackmate.nulla")
        self.scrivi("radice/a/nulla", d)
        d, _ = macho("org.hackmate.ammesso", xml=["com.apple.private.signing-identifier", "com.apple.security.cs.allow-jit",
                                                  "com.apple.QuartzCore.displayable-context"])
        self.scrivi("radice/b/ammesso", d)
        d, self.h_priv = macho("com.apple.finto", xml=["com.apple.security.cs.allow-jit", "com.apple.private.finto"])
        self.scrivi("radice/c/privato", d)
        d, _ = macho("com.apple.finto-der", der_chiavi=["com.apple.rootless.install"])
        self.scrivi("radice/d/der", d)
        d, _ = macho("com.apple.rotto", xml_grezzo=b"<plist><dict><key>x</key>")
        self.scrivi("radice/e/rotto", d)
        self.scrivi("radice/f/testo", b"non sono un Mach-O\n")
        c, t = self.giudica(str(self.dir / "radice"))
        self.assertEqual(c, 0, t)
        righe = {r.split(":")[0]: i for i, r in enumerate(t.splitlines())}
        def esito(nome):
            return t.splitlines()[righe[nome] + (2 if "    diritti" in t.splitlines()[righe[nome] + 1] else 1)]
        self.assertIn("nessun diritto", esito("a/nulla"))
        self.assertIn("a/nulla: firma ad hoc, identità org.hackmate.nulla, CDHash", t)
        self.assertIn("diritti ammessi", esito("b/ammesso"))
        self.assertIn("RIFIUTATO ALL'AVVIO (com.apple.private.finto)", esito("c/privato"))
        self.assertIn("RIFIUTATO ALL'AVVIO (com.apple.rootless.install)", esito("d/der"))
        self.assertIn("RIFIUTATO ALL'AVVIO", esito("e/rotto"))
        self.assertIn("5 parti x86_64 guardate; rifiutate all'avvio: 3", t)
        self.assertEqual(lancia("--severo", str(self.dir / "radice"))[0], 3)

    def lista(self, voci, uuid=bytes(range(16)), dentro=False):
        l = da.scrivi_lista(uuid, voci)
        if dentro:   # come nel posto di AnathemaAMFI dentro xkc.bin (build.sh): segno, stanza, lunghezza, lista
            stanza = len(l) + 100
            l = b"xkc" * 50 + da.SLOT_MARK + struct.pack("<II", stanza, len(l)) + l + b"\0" * 100 + b"fine"
        return self.scrivi("xkc.bin" if dentro else "lista.antc", l)

    def test_lista(self):
        d, h = macho("com.apple.finto", xml=["com.apple.private.finto"])
        p = self.scrivi("radice/privato", d)
        altro = {bytes([9] * 20): (2, 2)}
        # in lista con il segno 8: segnato piattaforma, non controllato
        c, t = self.giudica("--lista", str(self.lista({**altro, h: (2, 8)}, dentro=True)), str(p))
        self.assertIn("esito: in lista", t)
        # in lista ma «non segnare» (4): il controllo resta
        c, t = self.giudica("--lista", str(self.lista({**altro, h: (2, 4 | 2)})), str(p))
        self.assertIn("RIFIUTATO", t)
        # lista nuova: la vecchia più il nostro CDHash, stessa UUID, e poi in lista
        vecchia = self.lista(altro, dentro=True)
        nuova = self.dir / "nuova.antc"
        c, t = lancia("--lista", str(vecchia), "--scrivi-lista", str(nuova), str(p))
        self.assertEqual(c, 0, t)
        uuid, voci = da.leggi_lista(nuova.read_bytes())
        self.assertEqual(uuid, bytes(range(16)))
        self.assertEqual(voci, {**altro, h: (2, 8)})
        c, t = self.giudica("--lista", str(nuova), str(p))
        self.assertIn("esito: in lista", t)
        # una lista rovinata non si usa
        r = bytearray(nuova.read_bytes())
        r[40] ^= 1
        self.assertNotEqual(lancia("--lista", str(self.scrivi("rotta.antc", bytes(r))), str(p))[0], 0)

    def test_voci_e_aggiungi(self):
        """--voci e poi collezione-anathema.py aggiungi (chiavetta-intel.sh, HML_LISTA_VOCI): i pezzi finiscono in lista."""
        d, h1 = macho("com.apple.finto", xml=["com.apple.private.finto"])
        self.scrivi("radice/System/privato", d)
        d, h2 = macho("org.hackmate.nulla")
        self.scrivi("radice/usr/lib/nulla", d)
        self.scrivi("radice/testo", b"non sono un Mach-O\n")
        voci = self.dir / "voci.tsv"
        c, t = lancia("--voci", str(voci), str(self.dir / "radice"))
        self.assertEqual(c, 0, t)
        self.assertEqual(sorted(voci.read_text().splitlines()),
                         sorted([f"{h1.hex()}\t2\tSystem/privato", f"{h2.hex()}\t2\tusr/lib/nulla"]))
        altro = {bytes([9] * 20): (2, 2)}
        vecchia, nuova = self.lista(altro), self.dir / "nuova.antc"
        r = subprocess.run([sys.executable, "-I", str(QUI.parent / "collezione-anathema.py"), "aggiungi", str(vecchia),
                            str(voci), str(nuova)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(da.leggi_lista(nuova.read_bytes())[1], {**altro, h1: (2, 8), h2: (2, 8)})
        c, t = self.giudica("--lista", str(nuova), "--severo", str(self.dir / "radice"))
        self.assertEqual(c, 0, t)
        self.assertEqual(t.count("esito: in lista"), 2, t)

    @unittest.skipUnless(shutil.which("clang") and (shutil.which("ld64.lld") or shutil.which("lld")), "servono clang e lld")
    def test_lld_come_i_nostri_pezzi(self):
        c = self.scrivi("p.c", b"int main(void) { return 0; }\n")
        stub = self.scrivi("libSystem.B.tbd", b"--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-macos ]\n"
                           b"install-name: '/usr/lib/libSystem.B.dylib'\nexports:\n  - targets: [ x86_64-macos ]\n"
                           b"    symbols: [ dyld_stub_binder ]\n...\n")
        subprocess.run(["clang", "-target", "x86_64-apple-macos13", "-O2", "-ffreestanding", "-c", str(c), "-o",
                        str(self.dir / "p.o")], check=True)
        lld = shutil.which("ld64.lld") or shutil.which("lld")
        fl = [] if lld.endswith("ld64.lld") else ["-flavor", "darwin"]
        subprocess.run([lld, *fl, "-arch", "x86_64", "-execute", "-e", "_main", "-platform_version", "macos", "13.0",
                        "13.0", "-adhoc_codesign", "-o", str(self.dir / "prog"), str(self.dir / "p.o"), str(stub)],
                       check=True)
        c, t = self.giudica(str(self.dir / "prog"))
        self.assertIn("firma ad hoc, identità prog", t)
        self.assertIn("esito: nessun diritto", t)

    @unittest.skipUnless(shutil.which("clang") and (shutil.which("ld64.lld") or shutil.which("lld")), "servono clang e lld")
    def test_aggiungi_dylib(self):
        """aggiungi-dylib.py: il comando entra nello spazio dopo gli altri, una volta sola; senza spazio si ferma."""
        spec = importlib.util.spec_from_file_location("aggiungi_dylib", QUI.parent / "aggiungi-dylib.py")
        ad = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ad)
        c = self.scrivi("l.c", b"static const int t[64] = {1, 2, 3, 4, 5};\n"
                        b"int f(int i) { return t[i & 63]; }\nconst char *g(void) { return \"una stringa\"; }\n")
        subprocess.run(["clang", "-target", "x86_64-apple-macos13", "-O2", "-ffreestanding", "-c", str(c), "-o",
                        str(self.dir / "l.o")], check=True)
        lld = shutil.which("ld64.lld") or shutil.which("lld")
        fl = [] if lld.endswith("ld64.lld") else ["-flavor", "darwin"]
        for nome, pad in (("largo.dylib", ["-headerpad", "0x200"]), ("stretto.dylib", [])):
            subprocess.run([lld, *fl, "-arch", "x86_64", "-dylib", "-platform_version", "macos", "13.0", "13.0", *pad,
                            "-adhoc_codesign", "-o", str(self.dir / nome), str(self.dir / "l.o")], check=True)
        lib = "/usr/lib/HMLMetalAdattatore.dylib"
        largo = str(self.dir / "largo.dylib")
        for _ in range(2):
            r = subprocess.run([sys.executable, str(QUI.parent / "aggiungi-dylib.py"), largo, lib], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        _, _, n, nomi = ad.spazio(Path(largo).read_bytes())
        self.assertEqual(nomi.count(lib), 1)
        r = subprocess.run([sys.executable, str(QUI.parent / "aggiungi-dylib.py"), str(self.dir / "stretto.dylib"), lib],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("non c'è posto", r.stdout + r.stderr)
        # liberando le intestazioni di __TEXT,__const e __TEXT,__cstring (i byte restano) il posto c'è
        stretto = str(self.dir / "stretto.dylib")
        prima = Path(stretto).read_bytes()
        r = subprocess.run([sys.executable, str(QUI.parent / "aggiungi-dylib.py"), stretto, lib, "--libera-sezioni"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("tolte le intestazioni di __TEXT,__const", r.stdout)
        dopo = Path(stretto).read_bytes()
        fine, _, _, nomi = ad.spazio(dopo)
        self.assertIn(lib, nomi)
        self.assertEqual(len(prima), len(dopo))
        self.assertEqual(prima[0x1000:], dopo[0x1000:], "dopo l'intestazione non cambia niente")


if __name__ == "__main__":
    unittest.main(verbosity=2)
