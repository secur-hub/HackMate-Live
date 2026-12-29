"""hackmate-installato.json: che cosa la live ha messo sul disco con macOS 27 (anathema/installato.py, scritto da «scrivi»)."""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
SCRIPT = LIB / "anathema/costruisci-in-alpine.sh"
spec = importlib.util.spec_from_file_location("installato", LIB / "anathema/installato.py")
ins = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ins)
REV = "070cf06ac279470e83da11e4fde85b65909a51d5"
UUID = "4D6E3B2A-1C0F-4E8D-9A7B-6C5D4E3F2A1B"
ARGS = f"-v rd=uuid boot-uuid={UUID} anxwifi_ssid=ReteDiCasa anxwifi_psk=segretissima"
RIGA = f"-v debug=0x14e dart=0 cpus=1 rd=uuid boot-uuid={UUID} serial=3 mai_vista=1"
SCRITTO = """disco=/dev/sdc
modello=skl
piattaforma=59120000
hdmi=CD
rete=anawifi
memoria=
metal=1
audio=ioaudiohda
portatile=0
senza_intel=0
opengl=0
aggiunte=assistenza
processori=tutti
"""


class Scheda(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-ins-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.m27 = self.tmp / "m27"
        self.m27.mkdir()
        self.metti("scritto.txt", SCRITTO)
        self.metti("target_uuid", UUID + "\n")
        self.metti("copia-rev", REV[:7] + "\n")
        self.metti("nel-volume.txt", "metal\tmesso\tab12\t/usr/lib/x y.dylib\nmetal\tcambiato\t\t/System/a.plist\n"
                                     "metal\tcambiato\t\t/System/a.plist\nassistenza\tmesso\tcd34\t/Applications/HackMate A.app/x\n")
        self.esp = {"EFI/BOOT/BOOTX64.EFI": b"MZ", "anathema/xkc.bin": b"collezione", "anathema/xargs.txt": ARGS.encode(),
                    "anathema/xargs-prima.txt": ARGS.encode()}

    def metti(self, nome: str, testo: str) -> None:
        (self.m27 / nome).parent.mkdir(exist_ok=True)
        (self.m27 / nome).write_bytes(testo.encode())

    def scheda(self, rev: str = REV) -> dict:
        nostri = [n for n in self.esp if n != "anathema/xargs-prima.txt"]
        return ins.scheda(self.m27, nostri, self.esp.get, rev, "1.13", "0123456789abcdef", RIGA)

    def test_versions_choices_and_files(self):
        d = self.scheda()
        self.assertEqual((d["formato"], d["hackmate_live"], d["macos"]), (1, "1.13", {"versione": "27.3", "build": "26C62"}))
        self.assertEqual(d["anathema"], {"commit": REV, "certo": True, "driver": "8ed6c7ab9131c6e7f10e00d8c0ada2c5ffdf5a9f",
                                         "correzioni": "0123456789abcdef"})
        self.assertEqual(d["attesa_grafica"], "sconosciuta", "not a real collection")
        self.metti("scritto.txt", SCRITTO + "caricatore=corretto\n")
        self.assertEqual(self.scheda()["caricatore"], "corretto")
        self.metti("scritto.txt", SCRITTO)
        saved, ins.attesa_grafica.stato = ins.attesa_grafica.stato, lambda xkc: "corretta" if xkc == b"collezione" else "?"
        try:
            self.assertEqual(self.scheda()["attesa_grafica"], "corretta", "read from the disk")
        finally:
            ins.attesa_grafica.stato = saved
        s = d["scelte"]
        self.assertEqual((s["modello"], s["piattaforma"], s["hdmi"], s["rete"], s["audio"], s["processori"]),
                         ("skl", "59120000", "CD", "anawifi", "ioaudiohda", "tutti"))
        self.assertEqual((s["metal"], s["opengl"], s["aggiunte"]), (True, False, ["assistenza"]))
        files = {f["file"]: f for f in d["efi"]}
        self.assertEqual(list(files), sorted(self.esp), "usbmap.txt is not there: not listed")
        self.assertEqual(files["anathema/xkc.bin"], {"file": "anathema/xkc.bin", "byte": 10,
                                                     "sha256": hashlib.sha256(b"collezione").hexdigest()})
        self.assertEqual([(v["pezzo"], v["come"], v["percorso"]) for v in d["volume"]],
                         [("metal", "messo", "/usr/lib/x y.dylib"), ("metal", "cambiato", "/System/a.plist"),
                          ("assistenza", "messo", "/Applications/HackMate A.app/x")])
        self.assertEqual([v.get("sha256") for v in d["volume"]], ["ab12", None, "cd34"])
        self.assertEqual(d["argomenti"], ["-v", "debug=0x14e", "dart=0", "rd=uuid", "serial=3"], "all the processors")
        self.metti("scritto.txt", SCRITTO.replace("processori=tutti", "processori=2"))
        self.assertEqual(self.scheda()["argomenti"][2:4], ["dart=0", "cpus=2"])

    def test_boot_arguments_never_carry_the_wifi_password(self):
        """Whatever the password looks like, also with spaces, "=" and the name of an argument of ours."""
        spec2 = importlib.util.spec_from_file_location("wifi_anathema", LIB / "anathema/wifi-anathema.py")
        wa = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(wa)
        chiave, base = "gatto=nero serial=8 debug=77 cpus=5 -v", ins.argomenti(RIGA, "1")
        self.assertEqual(base, ["-v", "debug=0x14e", "dart=0", "cpus=1", "rd=uuid", "serial=3"])
        for riga in (wa.con_rete(RIGA, "Casa rd=mia", chiave),                     # as the live writes it (%20)
                     f"{RIGA} anxwifi_ssid=Casa rd=mia anxwifi_psk={chiave}",        # written by hand, not encoded
                     f"anxwifi_psk={chiave} {RIGA}"):
            out = ins.argomenti(riga, "1")
            self.assertTrue(set(out) <= set(base), out)
            for pezzo in chiave.split()[:-1] + ["gatto", "nero", "Casa", "mia"]:
                self.assertNotIn(pezzo, " ".join(out))
        self.assertEqual(ins.argomenti("nuovo=1 boot-uuid=X debug=a/b debug=%20 io=0x7", "tutti"), ["io=0x7"])

    def test_nothing_private(self):
        for rete in ("anawifi", "wifi"):
            self.metti("scritto.txt", SCRITTO.replace("rete=anawifi", "rete=" + rete))
            d = self.scheda()
            text = json.dumps(d)
            for word in (UUID, "ReteDiCasa", "segretissima", "/dev/sdc", hashlib.sha256(ARGS.encode()).hexdigest()):
                self.assertNotIn(word, text)
            secret = {f["file"] for f in d["efi"] if f.get("personale")}
            self.assertEqual("anathema/xkc.bin" in secret, rete == "wifi", "itlwm: the password is in the collection")
            self.assertTrue({"anathema/xargs.txt", "anathema/xargs-prima.txt"} <= secret)
            self.assertTrue(all(set(f) == {"file", "personale"} for f in d["efi"] if f.get("personale")), "no size, no hash")

    def test_which_anathema_the_copy_is_of(self):
        (self.m27 / "copia-rev").unlink()
        self.assertEqual(self.scheda()["anathema"]["certo"], False, "a copy without a name: only supposed")
        old = "d7a1104" + "0" * 33
        self.metti("corredo/target_uuid", UUID + "\n")
        self.metti("corredo/anathema", old + " correzioni=0123456789abcdef")
        self.assertEqual(self.scheda()["anathema"], {"commit": old, "certo": True, "driver": "", "correzioni": "0123456789abcdef"}, "the drivers were inside")
        self.metti("corredo/target_uuid", "altro\n")
        self.assertFalse(self.scheda()["anathema"]["certo"], "loaders made for another copy")

    def test_what_the_loader_writes_by_itself_is_not_in_the_record(self):
        before = self.scheda()
        self.esp.update({"anathema/usbseen.txt": b"porte", "anathema/BOOT.LOG": b"x"})
        self.assertEqual(self.scheda(), before)

    def test_a_file_missing_from_the_disk_is_an_error(self):
        del self.esp["anathema/xkc.bin"]
        with self.assertRaises(SystemExit):
            ins.scheda(self.m27, ["anathema/xkc.bin"], self.esp.get, REV, "1.13")

    def test_the_submodule_is_the_one_of_the_pinned_version(self):
        text = (LIB / "hmlanathema.py").read_text(encoding="utf-8")
        rev = re.search(r'^ANATHEMA_REV = "([0-9a-f]{40})"', text, re.M).group(1)
        self.assertRegex(ins.versione_driver(rev), "^[0-9a-f]{40}$")

    @unittest.skipUnless(shutil.which("mcopy") and shutil.which("mkfs.vfat"), "mtools and dosfstools needed")
    def test_on_a_real_efi_partition(self):
        img, esp = self.tmp / "disco.raw", self.tmp / "esp"
        with open(img, "wb") as f:
            f.truncate(64 << 20)
        subprocess.run(["mkfs.vfat", "-F", "32", str(img)], check=True, capture_output=True)
        chiave = "gatto=nero serial=8 debug=77"            # on the disk; the folder is as it was before the Wi-Fi
        self.esp["anathema/xargs.txt"] = f"{RIGA} anxwifi_psk={chiave}".encode()
        for nome, dati in self.esp.items():
            (esp / nome).parent.mkdir(parents=True, exist_ok=True)
            (esp / nome).write_bytes(dati)
        env = dict(os.environ, HML_CORREZIONI="0123456789abcdef", MTOOLS_SKIP_CHECK="1", ANATHEMA_REV=REV, HML_VERSIONE="1.13", HML_ESP=str(esp))
        subprocess.run(["mcopy", "-s", "-i", str(img), str(esp / "EFI"), str(esp / "anathema"), "::/"], check=True, env=env)
        (esp / "anathema/xargs.txt").write_text(RIGA)
        cmd = [sys.executable, "-I", str(LIB / "anathema/installato.py"), "scrivi", str(img), str(self.m27)]
        for _again in range(2):
            out = subprocess.run(cmd, env=env, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
        back = subprocess.run(["mcopy", "-n", "-i", str(img), "::/" + ins.NOME, "-"], env=env, capture_output=True, check=True)
        d = json.loads(back.stdout)
        self.assertEqual({f["file"] for f in d["efi"]}, set(self.esp))
        self.assertEqual(d["argomenti"], ["-v", "debug=0x14e", "dart=0", "rd=uuid", "serial=3"])
        for pezzo in chiave.split():
            self.assertNotIn(pezzo, back.stdout.decode())
        subprocess.run(["mdel", "-i", str(img), "::/anathema/xkc.bin"], check=True, env=env)
        self.assertNotEqual(subprocess.run(cmd, env=env, capture_output=True).returncode, 0)


class NelloScript(unittest.TestCase):
    def setUp(self):
        self.text = SCRIPT.read_text(encoding="utf-8")
        self.write = self.text[self.text.index('if [ "$FASE" = scrivi ]'):self.text.index('log "fatto: disco scritto su $DEV"')]

    def test_last_of_all_and_never_stops_the_install(self):
        w = self.write
        for prima in ("passo usb-wifi", "passo usb-metal", "passo usb-opengl", "usb-disco-intero", "usb-aggiunta-",
                      'echo "processori=$cpu_scritto"'):
            self.assertLess(w.index(prima), w.index("passo usb-installato"), prima)
        self.assertIn("if passo usb-installato", w)
        self.assertIn('echo "installato=0"', w)
        self.assertIn('rm -f "$M/scritto.txt" "$M/nel-volume.txt"', w, "the list is of this disk only")

    def test_everything_put_in_the_volume_is_noted(self):
        self.assertIn('HML_CORREZIONI="$(patch_impronta)"', self.text)
        for pezzo in ('nel_volume metal messo "$W/metal/radice"', "nel_volume metal cambiato", "nel_volume disco-intero messo",
                      'nel_volume "$nome" messo', "nel_volume opengl messo"):
            self.assertIn(pezzo, self.text)

    @unittest.skipUnless(shutil.which("bash") and os.name == "posix", "needs bash")
    def test_the_list(self):
        with tempfile.TemporaryDirectory() as w:
            Path(w, "m27").mkdir()
            prog = (f'set -euo pipefail; W={w}; eval "$(sed -n \'/^nel_volume() {{/,/^}}/p\' {SCRIPT})"\n'
                    'mkdir "$W/r"; printf ciao >"$W/r/a b"; printf ciao >"$W/r/c"\n'
                    'printf "%s\\n" "/a b" "" /c | nel_volume metal messo "$W/r"; echo /d | nel_volume metal cambiato')
            sha = hashlib.sha256(b"ciao").hexdigest()
            subprocess.run(["bash", "-c", prog], check=True)
            self.assertEqual(Path(w, "m27/nel-volume.txt").read_text(),
                             f"metal\tmesso\t{sha}\t/a b\nmetal\tmesso\t{sha}\t/c\nmetal\tcambiato\t\t/d\n")


if __name__ == "__main__":
    unittest.main()
