"""hmlcorrezioni: ciò che la guida corregge da sola sulla chiavetta di HackMate.

Nessuna rete e nessun disco veri: la chiavetta è una cartella. Con HML_EFI_VERA (la cartella EFI/OC di una chiavetta
fatta davvero da HackMate per il Latitude 5285) le correzioni si provano anche su quella.
"""
import base64
import hashlib
import io
import os
import plistlib
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
os.environ.setdefault("HML_RUN", tempfile.mkdtemp(prefix="hml-corr-"))

import hmlaudio  # noqa: E402
import hmlcorrezioni as C  # noqa: E402
import hmlsys as hs  # noqa: E402

DELL = {"vendor": "Dell Inc.", "prodotto": "Latitude 5285", "gpu": "5916", "pannello": "SHP1479"}
ALTRO = {"vendor": "LENOVO", "prodotto": "20L5", "gpu": "5917", "pannello": ""}
SEQUOIA = (15,)
EDID = base64.b64decode("AP///////wBNEHkUAAAAADEaAQSlGhF4DgcwpFRMmiYOUFQAAAABAQEBAQEBAQEBAQEBAQEB")


def voce(nome, enabled=True):
    return {"Arch": "x86_64", "BundlePath": f"{nome}.kext", "Comment": "", "Enabled": enabled,
            "ExecutablePath": f"Contents/MacOS/{nome}", "MaxKernel": "", "MinKernel": "", "PlistPath": "Contents/Info.plist"}


def kext(cartella, nome, ident=None, exe=None, **altro):
    c = cartella / f"{nome}.kext/Contents"
    (c / "MacOS").mkdir(parents=True)
    exe = exe or nome
    (c / "MacOS" / exe).write_bytes(b"x" * 32)
    (c / "Info.plist").write_bytes(plistlib.dumps(dict({"CFBundleIdentifier": ident or f"prova.{nome}",
                                                        "CFBundleExecutable": exe, "CFBundleVersion": "1"}, **altro)))
    return cartella / f"{nome}.kext"


RETI = {"WiFi_1": {"ssid": "ssdt", "password": "zxyssdt112233"}}
PERS = {"itlwm": {"IOClass": "itlwm", "WiFiConfig": RETI}}


def zip_itlwm():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("itlwm.kext/Contents/MacOS/itlwm", b"vero" * 8)
        z.writestr("itlwm.kext/Contents/Info.plist", plistlib.dumps(
            {"CFBundleIdentifier": C.ITLWM_ID, "CFBundleExecutable": "itlwm", "IOKitPersonalities": PERS}))
    return buf.getvalue()


def impronte(oc):
    return {str(p.relative_to(oc)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in oc.rglob("*") if p.is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-corr-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        run, scorta, sha, comando = hs.RUN, C.SCORTA, C.ITLWM_SHA256, hs.run
        self.addCleanup(lambda: (setattr(hs, "RUN", run), setattr(C, "SCORTA", scorta),
                                 setattr(C, "ITLWM_SHA256", sha), setattr(hs, "run", comando)))
        hs.RUN = self.tmp / "run"
        C.SCORTA = self.tmp / "scorta"
        C.SCORTA.mkdir()
        dati = zip_itlwm()
        (C.SCORTA / C.ITLWM_FILE).write_bytes(dati)
        C.ITLWM_SHA256 = hashlib.sha256(dati).hexdigest()
        self.comandi = []
        hs.run = lambda cmd, timeout=15, input_text=None: (self.comandi.append(cmd), (127, ""))[1]
        self.oc = self.tmp / "EFI/OC"
        self.chiavetta()

    def chiavetta(self):
        """Come la lascia HackMate sul Latitude 5285: i difetti sono quelli visti davvero."""
        k = self.oc / "Kexts"
        k.mkdir(parents=True)
        for n in ("Lilu", "VoodooInput", "VoodooI2CHID", "USBToolBox"):
            kext(k, n)
        kext(k, "itlwm", "com.zxystd.AirportItlwm", "AirportItlwm")
        ps2 = kext(k, "VoodooPS2Controller")
        for n in ("VoodooInput", "VoodooPS2Keyboard", "VoodooPS2Mouse", "VoodooPS2Trackpad"):
            kext(ps2 / "Contents/PlugIns", n)
        i2c = kext(k, "VoodooI2C")
        for n in ("VoodooGPIO", "VoodooI2CServices", "VoodooInput"):
            kext(i2c / "Contents/PlugIns", n)
        wifi = voce("itlwm")
        wifi["ExecutablePath"] = "Contents/MacOS/AirportItlwm"
        utb = voce("UTBMap", False)
        utb["ExecutablePath"] = ""
        self.cfg = {
            "DeviceProperties": {"Add": {C.IGPU: {"AAPL,ig-platform-id": bytes.fromhex("00001659")}}},
            "Kernel": {"Add": [voce("Lilu"), wifi, voce("VoodooInput"), voce("VoodooPS2Controller"), voce("VoodooI2C"),
                               voce("VoodooI2CHID"), voce("USBToolBox"), utb]},
            "Misc": {"Boot": {"PickerMode": "External", "Timeout": 5}},
            "NVRAM": {"Add": {C.BOOT_GUID: {"boot-args": "-v keepsyms=1"}}},
            "UEFI": {"Drivers": [{"Path": "OpenRuntime.efi", "Enabled": True}, {"Path": "OpenCanopy.efi", "Enabled": True}]},
        }
        self.scrivi()

    def scrivi(self):
        (self.oc / "config.plist").write_bytes(hmlaudio.dumps(self.cfg))

    def leggi(self):
        return plistlib.loads((self.oc / "config.plist").read_bytes())

    def nomi(self, cfg=None):
        return [e["BundlePath"].split("/")[-1] for e in (cfg or self.leggi())["Kernel"]["Add"] if e["Enabled"]]


class Riconoscimento(Base):
    def test_pannello(self):
        self.assertEqual(C.pannello(EDID), "SHP1479")
        self.assertEqual(C.pannello(b""), "")
        self.assertEqual(C.pannello(bytes(128)), "")

    def test_scheda(self):
        self.assertEqual(C.scheda_di(DELL)["id"], "latitude-5285")
        self.assertIsNone(C.scheda_di(ALTRO))
        self.assertIsNone(C.scheda_di(dict(DELL, gpu="5917")))
        self.assertIsNone(C.scheda_di(dict(DELL, prodotto="Latitude 5290")))
        self.assertIsNone(C.scheda_di({}))

    def test_rete_aperta(self):
        stato = {"wpa_state": "COMPLETED", "key_mgmt": "NONE", "pairwise_cipher": "NONE", "ssid": "Casa"}
        vecchio = hs.interfaces
        self.addCleanup(setattr, hs, "interfaces", vecchio)
        hs.interfaces = lambda: [{"name": "eth0", "wifi": False}, {"name": "wlan0", "wifi": True}]
        for cambio, atteso in (({}, "Casa"), ({"key_mgmt": "WPA2-PSK"}, ""), ({"pairwise_cipher": "WEP-104"}, ""),
                               ({"wpa_state": "SCANNING"}, "")):
            hs.run = lambda cmd, timeout=15, input_text=None, s=dict(stato, **cambio): (
                0, "\n".join(f"{k}={v}" for k, v in s.items()))
            self.assertEqual(C.rete_aperta(), atteso, cambio)


class Correzioni(Base):
    def test_dell_con_sequoia(self):
        prima = impronte(self.oc)
        res = C.correggi_cartella(self.oc, DELL, SEQUOIA)
        self.assertEqual(res["errore"], "")
        self.assertEqual(res["fatte"], ["itlwm", "tastiera", "touch", "menu", "modello", "usb", "grafica"])
        self.assertEqual(res["scheda"], "Dell Latitude 5285")
        self.assertTrue(res["annullabile"])
        cfg = self.leggi()
        n = self.nomi(cfg)
        self.assertLess(n.index("VoodooPS2Controller.kext"), n.index("VoodooPS2Keyboard.kext"))
        self.assertLess(n.index("VoodooGPIO.kext"), n.index("VoodooI2C.kext"))
        self.assertLess(n.index("VoodooI2CServices.kext"), n.index("VoodooI2C.kext"))
        self.assertLess(n.index("VoodooI2C.kext"), n.index("VoodooI2CHID.kext"))
        self.assertEqual(n.count("VoodooInput.kext"), 1)
        self.assertIn("UTBMap.kext", n)
        for e in cfg["Kernel"]["Add"]:                          # ogni file nominato esiste
            base = self.oc / "Kexts" / e["BundlePath"]
            self.assertTrue((base / e["PlistPath"]).is_file(), e["BundlePath"])
            self.assertTrue(not e["ExecutablePath"] or (base / e["ExecutablePath"]).is_file(), e["BundlePath"])
        self.assertEqual(cfg["Misc"]["Boot"], {"PickerMode": "Builtin", "Timeout": 0})
        self.assertEqual(cfg["NVRAM"]["Add"][C.BOOT_GUID]["boot-args"], "-v keepsyms=1 revpatch=sbvmm igfxonln=1")
        self.assertIs(cfg["UEFI"]["Drivers"][0]["HideVerbose"], False)
        self.assertEqual([d["Enabled"] for d in cfg["UEFI"]["Drivers"]], [True, False])
        porte = C._info(self.oc / "Kexts/UTBMap.kext")["IOKitPersonalities"]["XHC"]["IOProviderMergeProperties"]["ports"]
        self.assertEqual(len(porte), 12)
        self.assertEqual(porte["SS03"], {"port": b"\x0f\0\0\0", "UsbConnector": 3})
        self.assertEqual(cfg["DeviceProperties"]["Add"][C.IGPU]["AAPL,ig-platform-id"].hex(), "02002659")
        # una seconda volta non cambia nulla e l'elenco resta
        dopo = impronte(self.oc)
        self.assertEqual(C.correggi_cartella(self.oc, DELL, SEQUOIA)["fatte"], res["fatte"])
        self.assertEqual(impronte(self.oc), dopo)
        # e si torna esattamente a prima, senza che la guida le rifaccia
        self.assertTrue(C.ripristina_cartella(self.oc)[0])
        torna = impronte(self.oc)
        torna.pop(C.STATO)
        self.assertEqual(torna, prima)
        res = C.correggi_cartella(self.oc, DELL, SEQUOIA)
        self.assertTrue(res["annullate"])
        self.assertEqual(res["fatte"], [])
        # se HackMate rifà la configurazione si corregge di nuovo
        self.cfg["Misc"]["Boot"]["Timeout"] = 6
        self.scrivi()
        self.assertIn("itlwm", C.correggi_cartella(self.oc, DELL, SEQUOIA)["fatte"])

    def test_altro_computer_solo_i_difetti_generali(self):
        res = C.correggi_cartella(self.oc, ALTRO, SEQUOIA)
        self.assertEqual(res["fatte"], ["itlwm", "tastiera", "touch", "menu"])
        self.assertEqual(res["scheda"], "")
        cfg = self.leggi()
        self.assertEqual(cfg["Misc"]["Boot"]["Timeout"], 5)
        self.assertNotIn("revpatch", cfg["NVRAM"]["Add"][C.BOOT_GUID]["boot-args"])
        self.assertNotIn("UTBMap.kext", self.nomi(cfg))

    def test_chiavetta_gia_giusta_non_si_tocca(self):
        C.correggi_cartella(self.oc, ALTRO, SEQUOIA)
        for f in (C.STATO, C.BACKUP):
            (self.oc / f).unlink()
        shutil.rmtree(self.oc / C.KEXT_PRIMA)
        prima = impronte(self.oc)
        res = C.correggi_cartella(self.oc, ALTRO, SEQUOIA)
        self.assertEqual((res["fatte"], res["annullabile"], res["errore"]), ([], False, ""))
        self.assertEqual(impronte(self.oc), prima)

    def test_mappa_di_hackmate_e_ventura_si_lasciano(self):
        kext(self.oc / "Kexts", "UTBMap", IOKitPersonalities={"XHC": {"a": 1}})
        self.cfg["Kernel"]["Add"][-1]["Enabled"] = True
        self.scrivi()
        res = C.correggi_cartella(self.oc, DELL, (13,))
        self.assertNotIn("usb", res["fatte"])
        self.assertNotIn("modello", res["fatte"])

    def test_rete_aperta_in_itlwm(self):
        res = C.correggi_cartella(self.oc, ALTRO, SEQUOIA, "Casa")
        self.assertIn("rete", res["fatte"])
        conf = C._info(self.oc / "Kexts/itlwm.kext")["IOKitPersonalities"]["itlwm"]["WiFiConfig"]
        self.assertEqual(conf, {"WiFi_1": {"ssid": "Casa", "password": ""}})
        self.assertTrue(C.ripristina_cartella(self.oc)[0])
        self.assertEqual(C._info(self.oc / "Kexts/itlwm.kext")["CFBundleIdentifier"], "com.zxystd.AirportItlwm")

    def test_itlwm_non_disponibile(self):
        (C.SCORTA / C.ITLWM_FILE).write_bytes(b"rotto")
        res = C.correggi_cartella(self.oc, ALTRO, SEQUOIA, "Casa")
        self.assertEqual(res["mancate"], ["itlwm"])
        self.assertEqual(res["fatte"], ["tastiera", "touch", "menu"])
        self.assertTrue(any(c[0] == "curl" for c in self.comandi))
        self.assertEqual(self.leggi()["Kernel"]["Add"][1]["ExecutablePath"], "Contents/MacOS/AirportItlwm")

    def test_su_fat32_permessi_e_date_non_si_toccano(self):
        """Sulla chiavetta FAT32 il kernel rifiuta di cambiare permessi e date dei file: con shutil.copytree la copia
        dei kext falliva e annullava tutte le correzioni. Ora si copiano solo cartelle e contenuti."""
        def no(*a, **kw):
            raise PermissionError(1, "Operation not permitted")
        with mock.patch.object(os, "chmod", no), mock.patch.object(os, "utime", no), \
                mock.patch.object(os, "chflags", no, create=True):
            res = C.correggi_cartella(self.oc, DELL, SEQUOIA, "Casa")
        self.assertEqual(res["errore"], "")
        self.assertEqual(res["fatte"], ["itlwm", "rete", "tastiera", "touch", "menu", "modello", "usb", "grafica"])
        conf = C._info(self.oc / "Kexts/itlwm.kext")["IOKitPersonalities"]["itlwm"]["WiFiConfig"]
        self.assertEqual(conf, {"WiFi_1": {"ssid": "Casa", "password": ""}})
        self.assertFalse(list((self.oc / "Kexts").glob("*.nuovo")), "no half-copied kext left behind")

    def test_copia_dei_kext_completa(self):
        sorgente = self.oc / "Kexts/VoodooI2C.kext"
        (sorgente / "Contents/Resources").mkdir()
        (sorgente / "Contents/Resources/vuota").mkdir()
        dest = self.tmp / "copia/VoodooI2C.kext"
        C._copia_albero(sorgente, dest)
        self.assertEqual(impronte(dest), impronte(sorgente))
        self.assertTrue((dest / "Contents/Resources/vuota").is_dir(), "empty folders too")

    def test_scrittura_non_riuscita_rimette_tutto(self):
        prima = impronte(self.oc)
        vero = hmlaudio.dumps
        self.addCleanup(setattr, hmlaudio, "dumps", vero)
        hmlaudio.dumps = lambda cfg: b"non un plist"
        res = C.correggi_cartella(self.oc, DELL, SEQUOIA)
        self.assertTrue(res["errore"])
        self.assertEqual(res["fatte"], [])
        dopo = impronte(self.oc)
        dopo.pop(C.BACKUP, None)
        self.assertEqual(dopo, prima)

    def test_con_l_audio_di_tahoe(self):
        C.correggi_cartella(self.oc, ALTRO, (26,))
        backup = (self.oc / C.BACKUP).read_bytes()
        shutil.copy(self.oc / "config.plist", self.oc / hmlaudio.BACKUP)
        cfg = self.leggi()
        hmlaudio.patch_config(cfg)
        (self.oc / "config.plist").write_bytes(hmlaudio.dumps(cfg))
        res = C.correggi_cartella(self.oc, ALTRO, (26,))
        self.assertIn("itlwm", res["fatte"])
        self.assertEqual((self.oc / C.BACKUP).read_bytes(), backup)
        self.assertFalse(C.ripristina_cartella(self.oc)[0])      # prima si toglie l'audio

    def test_config_illeggibile(self):
        (self.oc / "config.plist").write_bytes(b"boh")
        self.assertTrue(C.correggi_cartella(self.oc, DELL, SEQUOIA)["errore"])

    def test_grafica_spenta_finche_non_e_provata(self):
        s = C.SCHEDE[0]["grafica"]
        self.addCleanup(s.__setitem__, "provata", s["provata"])
        s["provata"] = False
        self.assertNotIn("grafica", C.prepara(self.oc, self.leggi(), DELL, SEQUOIA, "", self.tmp)[2])
        s["provata"] = True
        res = C.correggi_cartella(self.oc, dict(DELL, pannello="AUO1234"), SEQUOIA)
        self.assertNotIn("grafica", res["fatte"])                # stesso modello, schermo diverso
        res = C.correggi_cartella(self.oc, DELL, SEQUOIA)
        self.assertIn("grafica", res["fatte"])
        cfg = self.leggi()
        dev = cfg["DeviceProperties"]["Add"][C.IGPU]
        self.assertEqual(len(dev), 14)
        self.assertEqual(dev["AAPL,ig-platform-id"].hex(), "02002659")
        self.assertEqual(dev["framebuffer-stolenmem"].hex(), "00003001")
        self.assertTrue(cfg["NVRAM"]["Add"][C.BOOT_GUID]["boot-args"].endswith("igfxonln=1"))


class Chiavetta(Base):
    def test_partizione_che_non_si_apre(self):
        self.assertTrue(C.correggi("/dev/sdb1", "macOS Sequoia (15)")["errore"])
        self.assertTrue(C.correggi("sdb1")["errore"])
        self.assertFalse(C.ripristina("/dev/sdb1")[0])


@unittest.skipUnless(os.environ.get("HML_EFI_VERA"), "nessuna chiavetta vera di HackMate (HML_EFI_VERA)")
class EfiVera(unittest.TestCase):
    """Con la scorta vera di itlwm e la EFI vera: lascia la cartella corretta, per ocvalidate."""

    def test_efi_di_hackmate(self):
        oc = Path(os.environ["HML_EFI_VERA"])
        C.SCORTA = Path(os.environ["HML_SCORTA"])
        prima = impronte(oc)
        res = C.correggi_cartella(oc, DELL, SEQUOIA, "Rete di prova")
        print("CORREZIONI", res)
        self.assertEqual((res["errore"], res["mancate"]), ("", []))
        self.assertEqual(res["fatte"], ["itlwm", "rete", "tastiera", "touch", "menu", "modello", "usb", "grafica"])
        self.assertTrue(C.ripristina_cartella(oc)[0])
        torna = impronte(oc)
        torna.pop(C.STATO)
        self.assertEqual(torna, prima)
        (oc / C.STATO).unlink()
        self.assertEqual(C.correggi_cartella(oc, DELL, SEQUOIA, "Rete di prova")["fatte"], res["fatte"])
        cfg = plistlib.loads((oc / "config.plist").read_bytes())
        for e in cfg["Kernel"]["Add"]:
            base = oc / "Kexts" / e["BundlePath"]
            self.assertTrue((base / e["PlistPath"]).is_file(), e["BundlePath"])
            self.assertTrue(not e["ExecutablePath"] or (base / e["ExecutablePath"]).is_file(), e["BundlePath"])
        print("KEXT", [e["BundlePath"].split("/")[-1] for e in cfg["Kernel"]["Add"]])


if __name__ == "__main__":
    unittest.main()
