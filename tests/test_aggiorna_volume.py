"""anathema/aggiorna_volume.py: il piano e gli scambi. Il lavoro su un volume vero lo prova tools/simulatore-aggiorna/volume-finto.py."""
import io
import contextlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rootfs-overlay/usr/local/lib/hackmate-live/anathema"))
import aggiorna_volume as av  # noqa: E402


def f(contenuto, resto=("0:0", "0", "1", "")):
    return ("f", "644", 1, contenuto, resto)


D = ("d", "755", 0, "", ("0:0", "0", "1", ""))


class Finto(av.Volume):
    """Un volume in memoria che capisce exchange, mv, mkdir, rm e put."""

    def __init__(self, nomi):
        super().__init__("/dev/finto@p2")
        self.nomi = dict(nomi)

    def libero(self):
        return 1 << 40

    def c_e(self, path):
        return path in self.nomi

    def leggi(self, path):
        return self.nomi.get(path)

    def fai(self, ops, *opzioni):
        n = dict(self.nomi)
        for o, *a in ops:
            if o == "exchange":
                assert not a[0].startswith(a[1] + "/") and a[0] in n and a[1] in n
                n[a[0]], n[a[1]] = n[a[1]], n[a[0]]
            elif o == "mv":
                assert a[0] in n and a[1] not in n and a[1].rpartition("/")[0] in ("", *n), a
                for p in [p for p in n if p == a[0] or p.startswith(a[0] + "/")]:
                    n[a[1] + p[len(a[0]):]] = n.pop(p)
            elif o == "mkdir":
                assert a[0] not in n
                n[a[0]] = D
            elif o == "rm":
                assert not any(p.startswith(a[0] + "/") for p in n), a
                del n[a[0]]
            elif o == "put":
                n[a[0]] = Path(a[2]).read_bytes()
        if "--dry-run" not in opzioni:
            self.nomi = n


class Piano(unittest.TestCase):
    def test_only_what_changed_and_never_the_rest(self):
        disco = {"/System": D, "/System/a": f("1"), "/System/b": f("1"), "/System/mio": f("x"), "/usr/lib/c": f("1", ("501:20", "0", "1", "x"))}
        nuovo = {"/System": D, "/System/a": f("1"), "/System/b": f("2"), "/System/n": D, "/System/n/z": f("3"), "/usr/lib/c": f("1")}
        self.assertEqual(av.piano(disco, nuovo), [("scambia", "/System/b"), ("aggiungi", "/System/n")])

    def test_removes_only_from_the_list_and_only_what_is_there(self):
        self.assertEqual(av.piano({"/System/v.off": f("1")}, {}, ("/System/v.off", "/System/w.off")), [("togli", "/System/v.off")])

    def test_a_file_that_became_a_folder_is_refused(self):
        with self.assertRaises(av.Rifiuto):
            av.piano({"/System/a": f("1")}, {"/System/a": D})

    def test_user_places_are_not_system_places(self):
        for p in ("/Users/x", "/Applications/x", "/Library/Preferences/x", "/usr/local/x", "/private/var/db/x", "/opt/x"):
            self.assertFalse(p.startswith(tuple(c + "/" for c in av.SISTEMA)), p)


class Scambi(unittest.TestCase):
    def setUp(self):
        n = av.NUOVI
        self.prima = {"/System": D, "/System/b": f("1"), "/System/L": D, "/System/L/v.off": f("v"), "/private/var/db": D, "/Users/io": f("mio")}
        self.fare = [("scambia", "/System/b"), ("aggiungi", "/System/n"), ("togli", "/System/L/v.off")]
        self.v = Finto({**self.prima, av.DEPOSITO: D, n: D, n + "/System": D, n + "/System/b": f("2"), n + "/System/n": D, n + "/System/n/z": f("3")})
        self.v.fai(av.scrivi_file(av.LISTA, [list(x) for x in self.fare]) + av.scrivi_file(av.STATO, {"fase": "pronto"}))

    def fuori(self):
        return {p: x for p, x in self.v.nomi.items() if not p.startswith(av.DEPOSITO)}

    def fa(self, do):
        with contextlib.redirect_stdout(io.StringIO()):
            do(self.v)

    def test_there_and_back(self):
        pronto = dict(self.v.nomi)
        self.fa(av.scambia)
        dopo = self.fuori()
        self.assertEqual((dopo["/System/b"], dopo["/System/n/z"], "/System/L/v.off" in dopo), (f("2"), f("3"), False))
        self.assertEqual((dopo["/Users/io"], self.v.stato()), (f("mio"), {"fase": "scambiato"}))
        self.fa(av.scambia)                         # due volte non fa niente
        self.assertEqual(self.fuori(), dopo)
        self.fa(av.torna)
        self.assertEqual(self.fuori(), self.prima)
        self.assertEqual(self.v.nomi, pronto)       # anche il deposito è com'era: si può rifare
        self.fa(av.torna)
        self.assertEqual(self.v.nomi, pronto)

    def test_not_without_preparing(self):
        self.v.fai(av.scrivi_file(av.STATO, {"fase": "preparo"}))
        with self.assertRaises(av.Rifiuto):
            self.fa(av.scambia)
        self.assertEqual(self.fuori(), self.prima)


class Elenco(unittest.TestCase):
    def test_reads_a_full_manifest(self):
        testo = "path\ttype\tmode\tsize\tsha256_or_target\n/a\td\t755\t0\t\t0:0\t0\t1\t\n/a/b\tf\t644\t3\tabc\t0:0\t80000\t2\tx:1:ff\n"
        e = av.leggi_elenco(testo)
        self.assertEqual(e["/a/b"], ("f", "644", 3, "abc", ("0:0", "80000", "2", "x:1:ff")))
        self.assertTrue(av.stesso(e["/a/b"], ("f", "644", 3, "abc", ("0:0", "80000", "1", "x:1:ff"))))
        self.assertFalse(av.stesso(e["/a/b"], ("f", "644", 3, "abc", ("501:20", "80000", "2", "x:1:ff"))))


if __name__ == "__main__":
    unittest.main()
