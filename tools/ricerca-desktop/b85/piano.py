"""La scelta della guida per il PC B85 finto (tests/pc_b85.py), come variabili per costruisci-in-alpine.sh, e il controllo che
il caricatore sia già nella chiavetta completa.   piano.py RADICE_ALPINE > variabili"""
import sys
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(TOP / "tests"), str(TOP / "rootfs-overlay/usr/local/lib/hackmate-live")]
import hmlanathema as h  # noqa: E402
from hwprobe_fixtures import ProbeCase  # noqa: E402
from test_pc_b85 import plan_for  # noqa: E402


class Piano(ProbeCase):
    def runTest(self):
        Piano.piano = plan_for(self)


r = unittest.TextTestRunner(stream=sys.stderr).run(Piano())
if not r.wasSuccessful():
    sys.exit(1)
p = Piano.piano
print("piano:", {k: v for k, v in p.items() if v not in ("", None)}, file=sys.stderr)
h.chroot_dir = lambda: Path(sys.argv[1])
h.script_dir = lambda: Path(sys.argv[1]) / "hml"        # con la cartella intel, come nella live: entra nell'impronta
if h.kit_outdated():
    # Solo nella prova: i caricatori di questa chiavetta sono fatti con le correzioni di prima. La guida li deve rifiutare;
    # per non scaricare da Apple qui se ne riscrive il segno, e il caricatore resta quello vecchio.
    assert not h.intel_ready(p, p["network"], False, p["audio"]), "un caricatore vecchio non è stato rifiutato"
    print("caricatori fatti con le correzioni di prima: rifiutati. SOLO PER LA PROVA si accettano lo stesso", file=sys.stderr)
    (h.work_dir() / "m27/corredo/anathema").write_text(h.kit_mark())
assert h.intel_ready(p, p["network"], False, p["audio"]), "il caricatore non è sulla chiavetta"
print("caricatore già sulla chiavetta: sì, non serve Internet", file=sys.stderr)
print(f"HML_MODELLO={p['model']}\nHML_IGPU={p['platform']}\nHML_HDMI={p['hdmi']}\nHML_RETE={p['network']}\n"
      f"HML_MEMORIA={p['memory']}\nHML_METAL=0\nHML_AUDIO={p['audio']}\nHML_SENZA_INTEL={int(p['without_intel'])}")
