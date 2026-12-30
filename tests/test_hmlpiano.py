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


NOMI = {"processore": "Intel Core i5-8259U", "grafica": "Intel Iris Plus 655", "rete": "Intel I219-V",
        "wifi": "Intel Wireless-AC 9560", "audio": "Realtek ALC233"}
STICK_FULL = "OpenGL accelerato: qui non si può aggiungere, servono circa 22 GB liberi."


def dati(plan, doc=None, pronto=True, dischi=None, pronti=None, cpu=CPU_INTEL, room=STICK_FULL, nomi=None):
    return {"plan": plan, "cpu": cpu, "doc": doc if doc is not None else {"macos": TAHOE, "worst_level": "ok"},
            "pronto": pronto, "uefi": True, "dischi": dischi if dischi is not None else [disk("nvme0n1")],
            "pronti": pronti if pronti is not None else {"metal": True, "schermo": True}, "assistenza": True,
            "opengl_spazio": room, "nomi": nomi or {}}


def switches(p):
    return {s["id"]: (s["acceso"], s["modificabile"]) for s in p["impostazioni"]}


class Base(unittest.TestCase):
    def setUp(self):
        self._lang = hmli18n._current
        hmli18n._current = "it"

    def tearDown(self):
        hmli18n._current = self._lang


class TestProfili(Base):
    def test_nuc8_iris_tutto_acceso(self):
        p = hmlpiano.piano(dati(plan_nuc8("3ea5"), nomi=NOMI))
        self.assertTrue(p["adatto"])
        self.assertEqual((p["strada"], p["sistema"]), ("anathema", "macOS 27 Golden Gate (Anatema)"))
        self.assertEqual(p["driver"], dict(p["driver"], intel=True, metal=True, opengl=False, scelta="metal"))
        sw = switches(p)
        self.assertEqual(sw["metal"], (True, True))
        self.assertEqual(sw["opengl"], (False, False))      # sulla chiavetta completa non c'è posto: la guida non lo propone
        for key in ("driver_intel", "rete", "audio", "processori", "attesa", "assistenza", "disco_intero"):
            self.assertEqual(sw[key], (True, True), key)
        self.assertEqual(p["rete"]["tipo"], "anawifi")
        self.assertEqual(p["chiedi"], ["disco", "password", "wifi"])
        self.assertTrue(p["disco"]["deciso"])
        self.assertEqual(p["installa"], {"disco": "/dev/nvme0n1", "modo": "intero", "processori": "tutti",
                                         "driver": {"intel": True, "metal": True, "opengl": False}, "rete": True,
                                         "audio": True, "attesa": True, "assistenza": True, "lingua_mac": True})
        self.assertEqual(p["esperti"], ["macOS Tahoe 26"])

    def test_nuc8_uhd620(self):
        p = hmlpiano.piano(dati(plan_nuc8("3ea9")))
        self.assertEqual((p["strada"], p["driver"]["metal"]), ("anathema", True))

    def test_opengl_dove_la_guida_lo_propone(self):
        p = hmlpiano.piano(dati(plan_nuc8(), room=""))
        self.assertEqual(switches(p)["opengl"], (True, True))
        self.assertTrue(p["installa"]["driver"]["opengl"])
        self.assertIn("licenze", p["chiedi"])            # OpenGL si scarica da Apple: licenze con un clic
        p = hmlpiano.piano(dati(dict(plan_nuc8(), opengl=False), room=""))
        self.assertEqual(switches(p)["opengl"], (False, False))

    def test_fisso_uhd630_114(self):
        p = hmlpiano.piano(dati(plan_uhd630("3e92")))
        self.assertEqual(p["strada"], "anathema")
        self.assertTrue(p["driver"]["metal"])
        self.assertTrue(any("DisplayPort" in a for a in p["avvisi"]), p["avvisi"])
        self.assertEqual(p["esito"], "avvisi")
        self.assertEqual(p["rete"]["tipo"], "1")
        self.assertNotIn("wifi", p["chiedi"])
        p = hmlpiano.piano(dati(plan_uhd630("3e98")))
        self.assertEqual(switches(p)["metal"], (False, True))      # mai provato: spento, ma si può accendere
        self.assertTrue(any("mai stati provati" in a for a in p["avvisi"]))

    def test_fisso_uhd630_live_senza_driver(self):
        p = hmlpiano.piano(dati(PLAN_CLASH))
        self.assertEqual((p["strada"], p["sistema"]), ("hackmate", "macOS Tahoe 26"))
        self.assertEqual(p["chiedi"], ["chiavetta"])
        self.assertEqual(p["esperti"], [])
        self.assertEqual(p["impostazioni"], [])

    def test_hd530(self):
        p = hmlpiano.piano(dati(PLAN_HD530))
        self.assertEqual((p["driver"]["metal"], p["driver"]["scelta"]), (True, "metal"))
        self.assertFalse(hmlpiano.piano(dati(dict(PLAN_HD530, metal="no")))["driver"]["metal"])     # senza AVX2
        self.assertEqual(switches(hmlpiano.piano(dati(dict(PLAN_HD530, metal="no"))))["metal"], (False, False))

    def test_rx570(self):
        p = hmlpiano.piano(dati(PLAN_RX570))
        self.assertEqual(p["strada"], "hackmate")
        self.assertIn("non ha driver", p["strada_perche"])
        self.assertEqual(p["esperti"], ["macOS 27 Golden Gate (Anatema)"])

    def test_latitude(self):
        p = hmlpiano.piano(dati(PLAN_LATITUDE))
        self.assertEqual(p["strada"], "anathema")
        self.assertTrue(p["driver"]["metal"])
        self.assertEqual((p["rete"]["tipo"], p["rete"]["wifi_driver"]), ("wifi", "itlwm"))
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
        p = hmlpiano.piano(dati(plan_nuc8(), pronto=False))
        self.assertEqual(p["strada"], "hackmate")
        self.assertIn("non è pronto", p["strada_perche"])

    def test_memoria_bios(self):
        p = hmlpiano.piano(dati(dict(plan_nuc8(), needs_mb=58)))
        self.assertEqual(p["strada"], "hackmate")
        self.assertIn("BIOS", p["strada_perche"])

    def test_licenze_se_non_pronti(self):
        p = hmlpiano.piano(dati(plan_nuc8(), pronti={"metal": False, "schermo": False}))
        self.assertIn("licenze", p["chiedi"])
        self.assertFalse(p["driver"]["pronti"])

    def test_processori_uno(self):
        p = hmlpiano.piano(dati(plan_nuc8(), cpu=CPU_UNO))
        self.assertEqual(p["installa"]["processori"], "1")
        self.assertEqual(switches(p)["processori"], (False, True))
        self.assertIn("contatore", p["processori"]["perche"])

    def test_interruttori(self):
        p = hmlpiano.piano(dati(plan_nuc8()))
        q = hmlpiano.installa_da(p, {"metal": False, "audio": False, "attesa": False, "disco_intero": False,
                                     "opengl": True})                  # opengl qui non si può: resta spento
        self.assertEqual(q["installa"]["driver"], {"intel": True, "metal": False, "opengl": False})
        self.assertEqual((q["installa"]["audio"], q["installa"]["attesa"], q["installa"]["modo"]), (False, False, ""))
        self.assertIn("posto", q["chiedi"])
        q = hmlpiano.installa_da(p, {"driver_intel": False})
        self.assertEqual(q["installa"]["driver"], {"intel": False, "metal": False, "opengl": False})
        self.assertFalse(q["installa"]["rete"])
        self.assertNotIn("licenze", q["chiedi"])

    def test_nomi_semplici(self):
        for plan in (plan_nuc8(), PLAN_CLASH, PLAN_LATITUDE):
            p = hmlpiano.piano(dati(plan, nomi=NOMI))
            short = [p["sistema"], *p["esperti"]] + [s["titolo"] for s in p["impostazioni"]] + \
                [x["cosa"] + x["motivo"] + x["nome"] for x in p["pezzi"]]
            for text in short:
                for word in ("sperimental", "prova", "ricerca"):
                    self.assertNotIn(word, text)
                # «Anatema» solo dentro il nome scelto dal proprietario
                for word in ("Anathema", "Anatema"):
                    self.assertNotIn(word, text.replace("macOS 27 Golden Gate (Anatema)", ""))

    def test_pezzi_nuc8(self):
        p = hmlpiano.piano(dati(plan_nuc8(), nomi=NOMI, dischi=[disk("nvme0n1"), disk("sdz", ok=False, why="piccolo")]))
        by = {x["tipo"]: x for x in p["pezzi"] if x["tipo"] != "disco"}
        self.assertEqual((by["grafica"]["nome"], by["grafica"]["cosa"], by["grafica"]["stato"]),
                         ("Intel Iris Plus 655", "driver grafici con Metal", "si"))
        self.assertEqual((by["rete"]["cosa"], by["rete"]["interruttore"]), ("driver di rete", "rete"))
        self.assertEqual((by["wifi"]["nome"], by["wifi"]["cosa"]), ("Intel Wireless-AC 9560", "driver Wi-Fi"))
        self.assertEqual(by["audio"]["cosa"], "driver audio")
        self.assertEqual(by["processore"]["cosa"], "tutti i processori")
        disks = [x for x in p["pezzi"] if x["tipo"] == "disco"]
        self.assertEqual([d["stato"] for d in disks], ["si", "no"])
        self.assertEqual(disks[1]["motivo"], "piccolo")

    def test_pezzi_senza_driver(self):
        nomi = dict(NOMI, wifi="Realtek RTL8821CE")
        p = hmlpiano.piano(dati(dict(plan_uhd630(), audio="", audio_codec=""), nomi=nomi))
        by = {x["tipo"]: x for x in p["pezzi"]}
        self.assertEqual((by["wifi"]["stato"], by["wifi"]["interruttore"]), ("no", ""))
        self.assertIn("non ha un driver", by["wifi"]["motivo"])
        self.assertEqual(by["audio"]["stato"], "no")
        p = hmlpiano.piano(dati(PLAN_RX570, nomi=dict(NOMI, grafica="AMD Radeon RX 570")))
        self.assertTrue(all(x["stato"] == "si" and "HackMate" in x["cosa"] for x in p["pezzi"]))

    def test_inglese(self):
        hmli18n._current = "en"
        p = hmlpiano.piano(dati(plan_nuc8(), nomi=NOMI))
        self.assertEqual(switches(p)["metal"], (True, True))
        self.assertIn("only suitable disk", p["disco"]["perche"])
        self.assertEqual([s["titolo"] for s in p["impostazioni"]][0], "Intel graphics drivers")


class TestDisco(Base):
    def test_due_dischi_non_decide(self):
        d = hmlpiano.scegli_disco([disk("sda", usb=True), disk("nvme0n1"), disk("sdz", ok=False, why="live")])
        self.assertEqual(d["dev"], "/dev/nvme0n1")            # l'interno prima
        self.assertFalse(d["deciso"])
        self.assertIn("2 dischi", d["perche"])

    def test_altro_sistema_tutto_il_disco_proposto_non_deciso(self):
        free = [{"start": 100, "end": 900, "size": 200 * GB, "ok": True}, {"start": 1, "end": 2, "size": 1, "ok": False}]
        d = hmlpiano.scegli_disco([disk("nvme0n1", empty=False, windows=True, free=free)])
        self.assertFalse(d["deciso"])
        self.assertEqual(d["modo"], "intero")
        self.assertEqual(d["libero"], {"inizio": 100, "fine": 900, "misura": 200 * GB})
        self.assertIn("si cancella", d["perche"])

    def test_dati_senza_sistema(self):
        d = hmlpiano.scegli_disco([disk("sda", empty=False)])
        self.assertFalse(d["deciso"])
        self.assertIn("dati", d["perche"])

    def test_nessun_disco(self):
        p = hmlpiano.piano(dati(plan_nuc8(), dischi=[disk("sda", ok=False, why="piccolo")]))
        self.assertFalse(p["adatto"])
        self.assertIn("Nessun disco adatto", p["strada_perche"])


class TestRichiesteF36a(Base):
    def test_portatile(self):
        p = hmlpiano.piano(dati(PLAN_LATITUDE))
        self.assertEqual(switches(p)["portatile"], (True, True))
        self.assertTrue(p["installa"]["portatile"])
        self.assertIn("portatile", [x["tipo"] for x in p["pezzi"]])
        off = hmlpiano.installa_da(p, {"portatile": False})
        self.assertFalse(off["installa"]["portatile"])
        self.assertNotIn("portatile", switches(hmlpiano.piano(dati(plan_nuc8()))))

    def test_lingua(self):
        p = hmlpiano.piano(dati(plan_nuc8()))
        self.assertEqual(switches(p)["lingua_mac"], (True, True))
        d = dati(plan_nuc8())
        d["italiano"] = False                # guida in inglese: macOS com'esce dalla copia
        p = hmlpiano.piano(d)
        self.assertEqual(switches(p)["lingua_mac"], (False, True))
        self.assertFalse(p["installa"]["lingua_mac"])

    def test_wifi_della_live(self):
        d = dati(plan_nuc8())
        d["wifi_live"] = "Casa"
        self.assertEqual(hmlpiano.piano(d)["rete"]["wifi_live"], "Casa")
        d = dati(plan_uhd630())             # niente Wi-Fi in macOS: non si propone
        d["wifi_live"] = "Casa"
        self.assertEqual(hmlpiano.piano(d)["rete"]["wifi_live"], "")

    def test_live_ssid(self):
        class Hs:
            def __init__(self, live):
                self.live = live

            def live_wifi(self):
                return self.live
        self.assertEqual(hmlpiano.live_ssid(Hs({"ssid": "Casa", "security": "psk"})), "Casa")
        self.assertEqual(hmlpiano.live_ssid(Hs({"ssid": "Casa", "security": "open"})), "Casa")
        self.assertEqual(hmlpiano.live_ssid(Hs({"ssid": "Uni", "security": "eap"})), "")
        self.assertEqual(hmlpiano.live_ssid(Hs({})), "")
        self.assertEqual(hmlpiano.live_ssid(object()), "")

    def test_licenze_voci(self):
        p = hmlpiano.piano(dati(plan_nuc8(), pronti={"metal": False, "schermo": False}))
        self.assertIn("licenze", p["chiedi"])
        nomi = [v["nome"] for v in p["licenze_voci"]]
        self.assertTrue(any("KDK" in n for n in nomi) and any("Metal" in n for n in nomi))
        self.assertFalse(any("OpenGL" in n for n in nomi))        # chiavetta piena: OpenGL spento
        p = hmlpiano.piano(dati(plan_nuc8()))
        self.assertEqual((p["chiedi"].count("licenze"), p["licenze_voci"]), (0, []))


class TestNomeHackmateEOrdine(Base):
    """La strada HackMate si chiama con la versione che installa davvero; macOS 27 prima solo se si può installare."""
    VENTURA = {"status": "ok", "recommended": {"name": "macOS Ventura (13)"}, "reasons": []}
    SONOMA = {"status": "compromise", "recommended": {"name": "macOS Sonoma (14)"}, "reasons": []}

    def test_nome_vero(self):
        self.assertEqual(hmlpiano.nome_hackmate("macOS Ventura (13)"), "macOS Ventura 13")
        self.assertEqual(hmlpiano.nome_hackmate("macOS Tahoe (26)"), "macOS Tahoe 26")
        self.assertEqual(hmlpiano.nome_hackmate(""), "macOS Tahoe 26")

    def test_fisso_vecchio_ventura(self):
        # PC fisso di 4ª-6ª generazione senza driver per macOS 27: HackMate con Ventura, mai «Tahoe 26» nei testi
        p = hmlpiano.piano(dati(PLAN_RX570, doc={"macos": self.VENTURA, "worst_level": "ok"}, nomi=NOMI))
        self.assertEqual((p["strada"], p["sistema"], p["macos_tahoe"]), ("hackmate", "macOS Ventura 13", "macOS Ventura 13"))
        self.assertIn("macOS Ventura 13", p["strada_perche"])
        testo = str(p["strada_perche"]) + str(p["pezzi"]) + str(p["esperti"])
        self.assertNotIn("Tahoe", testo)
        self.assertTrue(all("macOS Ventura 13" in x["cosa"] for x in p["pezzi"]))

    def test_chiavetta_completa_prima_macos27(self):
        # macOS 27 pronto e grafica Intel con driver: macOS 27 per primo, tutti i driver accesi, HackMate come alternativa
        p = hmlpiano.piano(dati(plan_nuc8(), doc={"macos": self.SONOMA, "worst_level": "ok"}, room=""))
        self.assertEqual((p["strada"], p["sistema"]), ("anathema", hmlpiano.MACOS27))
        self.assertEqual(p["esperti"], ["macOS Sonoma 14"])
        sw = switches(p)
        for k in ("driver_intel", "metal", "opengl", "rete", "audio", "processori", "attesa", "assistenza"):
            self.assertTrue(sw[k][0], k)
        self.assertEqual(p["installa"]["driver"], {"intel": True, "metal": True, "opengl": True})

    def test_iso_semplice_niente_macos27(self):
        # ISO semplice: macOS 27 non è pronto, quindi non è la proposta e non compare fra le alternative
        p = hmlpiano.piano(dati(plan_nuc8(), pronto=False, doc={"macos": self.SONOMA, "worst_level": "ok"}))
        self.assertEqual((p["strada"], p["sistema"]), ("hackmate", "macOS Sonoma 14"))
        self.assertNotIn(hmlpiano.MACOS27, p["esperti"])
        self.assertEqual(p["impostazioni"], [])
        self.assertIn("non è pronto", p["strada_perche"])


if __name__ == "__main__":
    unittest.main()
