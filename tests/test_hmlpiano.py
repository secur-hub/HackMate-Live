"""Piano dell'installazione automatica (hmlpiano.piano): profili di computer → scelte consigliate.

I profili usano le stesse forme di intel_plan(), cpu_advice(), del rapporto di hwprobe e di GET /api/dischi.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
import hmli18n  # noqa: E402
import hmlpiano  # noqa: E402

GB = 10**9
TAHOE = {"status": "ok", "recommended": {"name": "macOS Tahoe 26"}, "reasons": []}
CPU_INTEL = {"sockets": 1, "cores": 4, "threads": 8, "default": "tutti", "try": True, "tried": True, "why": "intel"}
CPU_UNO = {"sockets": 1, "cores": 2, "threads": 2, "default": "1", "try": False, "tried": False, "why": "tsc"}


def disk(name, size=500 * GB, usb=False, ok=True, empty=True, windows=False, free=None, why=""):
    places = None
    if ok:
        places = {"gpt": True, "table": "t", "free": free or [], "parts": []}
    return {"dev": f"/dev/{name}", "name": name, "size": size, "usb": usb, "ok": ok, "why": why, "empty": empty,
            "windows": windows, "macos": False, "boots": ["Windows"] if windows else [], "unknown": False,
            "contents": ["NTFS Windows"] if windows else [], "places": places}


def plan_nuc8(dev="3ea5"):
    return {"model": "cfl", "platform": "", "hdmi": "no", "name": "Iris Plus 655" if dev == "3ea5" else "UHD 620",
            "laptop": False, "simulated": True, "metal": "desktop", "memory": "", "needs_mb": 0, "stolen_mb": 64,
            "network": "anawifi", "network_id": "8086:15be", "wifi": "9df0", "wifi_driver": "anathema",
            "audio": "ioaudiohda", "audio_codec": "Realtek ALC233", "opengl": True}


def plan_uhd630(dev="3e92"):
    """Come lo dà la live 1.14 (ramo prova/f30): piattaforma da fisso, prese HDMI spente."""
    return {"model": "cfl", "platform": "3e9b0007", "hdmi": "no", "name": "UHD 630", "laptop": False,
            "simulated": dev == "3e92", "metal": "desktop" if dev == "3e92" else "never", "hdmi_native": "BC",
            "memory": "", "needs_mb": 0, "stolen_mb": 64, "network": "1", "network_id": "8086:15bc", "wifi": "",
            "wifi_driver": "", "audio": "ioaudiohda", "audio_codec": "Realtek ALC235", "opengl": True}


PLAN_CLASH = {"model": "", "platform": "", "metal": "no", "without_intel": True, "clash": True, "intel_gpu": "3e92",
              "network": "", "audio": ""}
PLAN_HD530 = {"model": "skl", "platform": "59120000", "hdmi": "BCD", "name": "HD 530", "laptop": False, "simulated": True,
              "metal": "desktop", "memory": "", "needs_mb": 0, "stolen_mb": 64, "network": "re",
              "network_id": "10ec:8168", "wifi": "", "wifi_driver": "", "audio": "ioaudiohda",
              "audio_codec": "Realtek ALC887", "opengl": True}
PLAN_RX570 = {"model": "cfl", "platform": "", "hdmi": "no", "metal": "no", "opengl": False, "without_intel": True,
              "clash": False, "simulated": True, "intel_gpu": "", "network": "1", "network_id": "8086:15b8",
              "wifi": "", "wifi_driver": "", "audio": "ioaudiohda", "audio_codec": "Realtek ALC892"}
PLAN_LATITUDE = {"model": "skl", "platform": "59160000", "hdmi": "no", "name": "HD 620", "laptop": True, "simulated": True,
                 "metal": "desktop", "memory": "19,9", "needs_mb": 0, "stolen_mb": 32, "network": "wifi", "network_id": "",
                 "wifi": "24fd", "wifi_driver": "itlwm", "audio": "ioaudiohda", "audio_codec": "Realtek ALC3246",
                 "opengl": True}


def dati(plan, gpu="", doc=None, pronto=True, dischi=None, pronti=None, cpu=CPU_INTEL):
    return {"plan": plan, "gpu": gpu, "cpu": cpu, "doc": doc if doc is not None else {"macos": TAHOE, "worst_level": "ok"},
            "pronto": pronto, "uefi": True, "dischi": dischi if dischi is not None else [disk("nvme0n1")],
            "pronti": pronti if pronti is not None else {"metal": True, "schermo": True}, "assistenza": True}


class Base(unittest.TestCase):
    def setUp(self):
        self._lang = hmli18n._current
        hmli18n._current = "it"

    def tearDown(self):
        hmli18n._current = self._lang


class TestProfili(Base):
    def test_nuc8_iris(self):
        p = hmlpiano.piano(dati(plan_nuc8("3ea5"), gpu="3ea5"))
        self.assertTrue(p["adatto"])
        self.assertEqual(p["strada"], "anathema")
        self.assertEqual(p["driver"], dict(p["driver"], intel=True, metal=False, opengl=False, scelta="schermo"))
        self.assertIn("simulatore", p["driver"]["perche"])
        self.assertEqual(p["rete"]["tipo"], "anawifi")
        self.assertTrue(p["rete"]["wifi"])
        self.assertIn("9df0", p["rete"]["perche"])
        self.assertEqual(p["processori"]["valore"], "tutti")
        self.assertEqual(p["chiedi"], ["disco", "password", "wifi"])
        self.assertTrue(p["disco"]["deciso"])
        self.assertEqual(p["installa"]["disco"], "/dev/nvme0n1")
        self.assertEqual(p["installa"]["modo"], "intero")
        self.assertTrue(any("Metal" in e for e in p["esperti"]))
        self.assertTrue(any("OpenGL" in e for e in p["esperti"]))

    def test_nuc8_uhd620(self):
        p = hmlpiano.piano(dati(plan_nuc8("3ea9"), gpu="3ea9"))
        self.assertEqual((p["strada"], p["driver"]["metal"]), ("anathema", False))

    def test_fisso_uhd630_114(self):
        for dev in ("3e92", "3e98"):
            p = hmlpiano.piano(dati(plan_uhd630(dev), gpu=dev))
            self.assertEqual(p["strada"], "anathema")
            self.assertFalse(p["driver"]["metal"])
            self.assertTrue(any("DisplayPort" in a for a in p["avvisi"]), p["avvisi"])
            self.assertEqual(p["esito"], "avvisi")
            self.assertEqual(p["rete"]["tipo"], "1")
            self.assertFalse(p["rete"]["wifi"])
            self.assertNotIn("wifi", p["chiedi"])
        self.assertTrue(any("mai stati provati" in a for a in hmlpiano.piano(dati(plan_uhd630("3e98"), gpu="3e98"))["avvisi"]))

    def test_fisso_uhd630_live_senza_driver(self):
        # una live senza la variante per la UHD 630 (1.13): intel_plan dà il conflitto → Tahoe con OpenCore
        p = hmlpiano.piano(dati(PLAN_CLASH, gpu="3e92"))
        self.assertEqual(p["strada"], "hackmate")
        self.assertEqual(p["chiedi"], ["chiavetta"])
        self.assertIn("macOS Tahoe 26", p["strada_perche"])
        self.assertEqual(p["esperti"], [])          # nemmeno macOS 27 senza driver: con il conflitto lo schermo resta nero

    def test_hd530_metal_sicuro(self):
        p = hmlpiano.piano(dati(PLAN_HD530, gpu="1912"))
        self.assertEqual((p["driver"]["metal"], p["driver"]["scelta"]), (True, "metal"))
        self.assertEqual(p["installa"]["driver"], {"intel": True, "metal": True, "opengl": False})
        self.assertEqual(p["rete"]["tipo"], "re")
        # senza l'ID della scheda decide il nome
        self.assertTrue(hmlpiano.piano(dati(PLAN_HD530))["driver"]["metal"])
        # senza AVX2 niente Metal
        self.assertFalse(hmlpiano.piano(dati(dict(PLAN_HD530, metal="no"), gpu="1912"))["driver"]["metal"])

    def test_rx570(self):
        doc = {"macos": {"status": "ok", "recommended": {"name": "macOS Tahoe 26"}}, "worst_level": "ok"}
        p = hmlpiano.piano(dati(PLAN_RX570, doc=doc))
        self.assertEqual(p["strada"], "hackmate")
        self.assertIn("niente accelerazione", p["strada_perche"])
        self.assertTrue(any("senza driver" in e for e in p["esperti"]))

    def test_latitude(self):
        p = hmlpiano.piano(dati(PLAN_LATITUDE, gpu="5916"))
        self.assertEqual(p["strada"], "anathema")
        self.assertFalse(p["driver"]["metal"])
        self.assertEqual((p["rete"]["tipo"], p["rete"]["wifi_driver"]), ("wifi", "itlwm"))
        self.assertIn("itlwm", p["rete"]["perche"])
        self.assertTrue(any("32 MB" in a for a in p["avvisi"]))
        self.assertIn("wifi", p["chiedi"])

    def test_non_adatto(self):
        doc = {"macos": {"status": "blocked"}, "worst_level": "block",
               "checks": [{"level": "block", "title": "Processore senza SSE4.2"}]}
        p = hmlpiano.piano(dati({}, doc=doc, pronto=False))
        self.assertFalse(p["adatto"])
        self.assertEqual((p["esito"], p["strada"]), ("non_adatto", ""))
        self.assertIn("SSE4.2", p["strada_perche"])
        self.assertEqual(p["installa"], {})


class TestRegole(Base):
    def test_macos27_non_pronto(self):
        p = hmlpiano.piano(dati(plan_nuc8(), gpu="3ea5", pronto=False))
        self.assertEqual(p["strada"], "hackmate")
        self.assertIn("non è pronto", p["strada_perche"])
        self.assertEqual(p["esperti"], [])

    def test_memoria_bios(self):
        p = hmlpiano.piano(dati(dict(plan_nuc8(), needs_mb=58), gpu="3ea5"))
        self.assertEqual(p["strada"], "hackmate")
        self.assertIn("BIOS", p["strada_perche"])

    def test_licenze_se_non_pronti(self):
        p = hmlpiano.piano(dati(plan_nuc8(), gpu="3ea5", pronti={"metal": False, "schermo": False}))
        self.assertIn("licenze", p["chiedi"])
        self.assertFalse(p["driver"]["pronti"])

    def test_processori_uno(self):
        p = hmlpiano.piano(dati(plan_nuc8(), gpu="3ea5", cpu=CPU_UNO))
        self.assertEqual(p["processori"]["valore"], "1")
        self.assertEqual(p["installa"]["processori"], "1")
        self.assertIn("contatore", p["processori"]["perche"])

    def test_inglese(self):
        hmli18n._current = "en"
        p = hmlpiano.piano(dati(plan_nuc8(), gpu="3ea5"))
        self.assertIn("simulator", p["driver"]["perche"])
        self.assertIn("only suitable disk", p["disco"]["perche"])


class TestDisco(Base):
    def test_due_dischi_non_decide(self):
        d = hmlpiano.scegli_disco([disk("sda", usb=True), disk("nvme0n1"), disk("sdz", ok=False, why="live")])
        self.assertEqual(d["dev"], "/dev/nvme0n1")            # l'interno prima
        self.assertFalse(d["deciso"])
        self.assertIn("2 dischi", d["perche"])

    def test_altro_sistema_spazio_libero(self):
        free = [{"start": 100, "end": 900, "size": 200 * GB, "ok": True}, {"start": 1, "end": 2, "size": 1, "ok": False}]
        d = hmlpiano.scegli_disco([disk("nvme0n1", empty=False, windows=True, free=free)])
        self.assertFalse(d["deciso"])
        self.assertEqual((d["modo"], d["inizio"], d["fine"]), ("libero", 100, 900))
        self.assertIn("spazio libero", d["perche"])
        p = hmlpiano.piano(dati(plan_nuc8(), gpu="3ea5", dischi=[disk("nvme0n1", empty=False, windows=True, free=free)]))
        self.assertEqual(p["installa"], dict(p["installa"], modo="libero", inizio=100, fine=900))

    def test_altro_sistema_senza_spazio(self):
        d = hmlpiano.scegli_disco([disk("nvme0n1", empty=False, windows=True)])
        self.assertFalse(d["deciso"])
        self.assertIn("cancellando tutto", d["perche"])

    def test_dati_senza_sistema(self):
        d = hmlpiano.scegli_disco([disk("sda", empty=False)])
        self.assertFalse(d["deciso"])
        self.assertIn("dati", d["perche"])

    def test_nessun_disco(self):
        p = hmlpiano.piano(dati(plan_nuc8(), gpu="3ea5", dischi=[disk("sda", ok=False, why="piccolo")]))
        self.assertFalse(p["adatto"])
        self.assertIn("Nessun disco adatto", p["strada_perche"])


if __name__ == "__main__":
    unittest.main()
