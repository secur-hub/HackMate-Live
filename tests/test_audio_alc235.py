"""F22: l'audio del NUC8 (Realtek ALC235) nella chiavetta e nella live: le correzioni di AnathemaHDA e IOAudioHDA.

Controlli sui file, senza macOS: le correzioni toccano solo l'ALC235 (gli altri codec restano come prima), si applicano
nell'ordine giusto e la ISO le copia. Le prove nel simulatore sono in test_simulatore_alc235.py.
"""
import re
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
RIC = TOP / "tools/ricerca-igpu"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def hunks_ok(patch: str) -> list[str]:
    """Le intestazioni @@ -a,b +c,d @@ contano davvero le righe che seguono? Ritorna gli errori."""
    errors, lines = [], patch.split("\n")
    i = 0
    while i < len(lines):
        m = re.match(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@", lines[i])
        if not m:
            i += 1
            continue
        want_old, want_new = int(m.group(1) or 1), int(m.group(2) or 1)
        old = new = 0
        i += 1
        while i < len(lines) and (old < want_old or new < want_new):
            line = lines[i]
            if line.startswith("\\"):
                i += 1
                continue
            tag = line[:1]
            if tag == " " or line == "":
                old += 1
                new += 1
            elif tag == "-":
                old += 1
            elif tag == "+":
                new += 1
            else:
                break
            i += 1
        if (old, new) != (want_old, want_new):
            errors.append(f"{m.group(0)}: {old} righe vecchie e {new} nuove")
    return errors


class DriverFixes(unittest.TestCase):
    def test_anathemahda_table(self):
        patch = read(RIC / "anathemahda-realtek-fisso.patch")
        self.assertEqual(hunks_ok(patch), [])
        self.assertIn('{ 0x10ec0235, 0x10, 0x0200, -1, "EAPD given back to the pins" },', patch)
        rows = re.findall(r"^\+\t\t\{ (0x10ec[0-9a-f]{4}), ", patch, re.M)
        self.assertEqual(rows.count("0x10ec0235"), 1)
        self.assertEqual(len(rows), 21, "le venti righe di H più l'ALC235")

    def test_ioaudiohda_only_alc235(self):
        patch = read(RIC / "ioaudiohda-realtek-coef.patch")
        self.assertEqual(hunks_ok(patch), [])
        added = "\n".join(x[1:] for x in patch.split("\n") if x.startswith("+") and not x.startswith("+++"))
        self.assertEqual(re.findall(r"\{ (0x10ec[0-9a-f]{4}), ", added), ["0x10ec0235"])
        self.assertIn("{ 0x10ec0235, 0x10, 0x0200, \"ALC235\" }", added)
        self.assertIn("sendVerb16(codec->address, 0x20, 0x5, k.index)", added, "indice del coefficiente")
        self.assertIn("sendVerb(codec->address, 0x20, 0xC00, 0, &v)", added, "lettura del coefficiente")
        self.assertIn("EAPD given back to the pins", added)
        self.assertIn("GPL-3.0", patch.split("diff --git")[0])

    def test_ioaudiohda_patch_order_and_iso(self):
        compila = read(RIC / "ioaudiohda-compila.sh")
        a = compila.index("ioaudiohda-hdmi-prima.patch\" ]")
        b = compila.index("ioaudiohda-realtek-coef.patch\" ]")
        self.assertLess(a, b, "si applica dopo le due correzioni di A25 e H3")
        self.assertIn('[ -f "$RICERCA/ioaudiohda-realtek-coef.patch" ]', compila, "facoltativa, come hdmi-prima")
        copied = read(TOP / "scripts/03-configure-autostart.sh")
        self.assertIn('tools/ricerca-igpu/ioaudiohda-realtek-coef.patch"', copied)


if __name__ == "__main__":
    unittest.main()
