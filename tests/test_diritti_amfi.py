"""Controllo dei diritti dei nostri pezzi (tools/ricerca-igpu/diritti-amfi): la regola di Anathema fino a d7a1104 e quella
nuova di installer-v0.1.3, con un devid.c finto che ha la stessa interfaccia di quello vero."""
import importlib.util
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RIC = Path(__file__).resolve().parent.parent / "tools/ricerca-igpu"
spec = importlib.util.spec_from_file_location("diritti_amfi", RIC / "diritti-amfi.py")
da = importlib.util.module_from_spec(spec)
spec.loader.exec_module(da)

DEVID_H = """#pragma once
#include <stddef.h>
#include <stdint.h>
enum { ANX_DV_OK, ANX_DV_ENT_PLATFORM, ANX_DV_ENT_PROFILE };
int anx_devid_has_ents(const uint8_t *sb, size_t n);
size_t anx_devid_work_size(void);
const char *anx_devid_reason(int s);
int FUNZIONE(const uint8_t *sb, size_t n, void *work, char key[64]);
"""
# il primo byte della firma finta è la risposta: 0 ammesso, 1 solo piattaforma, 2 riservato
DEVID_C = """#include <string.h>
#include "devid.h"
int anx_devid_has_ents(const uint8_t *sb, size_t n) { return n > 0; }
size_t anx_devid_work_size(void) { return 16; }
const char *anx_devid_reason(int s) { return "motivo"; }
int FUNZIONE(const uint8_t *sb, size_t n, void *work, char key[64])
{ strcpy(key, "com.apple.prova"); return sb[0]; }
"""
TRUST_H = """#pragma once
#include <stddef.h>
#include <stdint.h>
enum { ANX_TC_OK }; enum { ANX_CPU_TYPE_X86_64 = 0x01000007 };
struct anx_tc { int status; unsigned count; };
int anx_tc_load(struct anx_tc *t, const uint8_t *b, size_t n);
const char *anx_tc_reason(int s);
int anx_tc_platform_mark(const struct anx_tc *t, int cpu, const uint8_t h[20], uint32_t *f);
"""
TRUST_C = """#include "trustcache.h"
int anx_tc_load(struct anx_tc *t, const uint8_t *b, size_t n) { return 0; }
const char *anx_tc_reason(int s) { return ""; }
int anx_tc_platform_mark(const struct anx_tc *t, int cpu, const uint8_t h[20], uint32_t *f) { return 0; }
"""


class Regola(unittest.TestCase):
    def test_which_entitlements_stop_a_program_outside_the_list(self):
        def esito(chiave, *rifiutate):
            f = {"cdhash": [], "blocchi": 1, "errore": "", "chiavi": [chiave]}
            return da.esito_nostro(f, {}, *rifiutate)[0]
        nuova = ("solo-piattaforma", "riservato", "esente")
        self.assertEqual(esito("com.apple.vm.networking"), "diritti ammessi", "up to d7a1104")
        self.assertEqual(esito("com.apple.vm.networking", nuova), "RIFIUTATO ALL'AVVIO", "from installer-v0.1.3")
        self.assertEqual(esito("com.apple.security.cs.allow-jit", nuova), "diritti ammessi")
        for args in ((), (nuova,)):
            self.assertEqual(esito("com.apple.private.x", *args), "RIFIUTATO ALL'AVVIO")

    def test_the_scripts_that_fetch_anathema_fetch_the_drivers_too(self):
        for nome in ("chiavetta-intel.sh", "ioaudiohda-compila.sh", "opengl-intel.sh", "metal-pezzi.sh"):
            text = (RIC / nome).read_text(encoding="utf-8")
            self.assertLess(text.index("checkout -q"), text.index("/sottomodulo.sh"), nome)
            if "git -C \"$W/src\" apply" in text:
                self.assertLess(text.index("/sottomodulo.sh"), text.index("git -C \"$W/src\" apply"), nome)


@unittest.skipUnless(shutil.which("cc") and shutil.which("bash"), "needs a C compiler")
class Giudice(unittest.TestCase):
    def anathema(self, funzione: str) -> Path:
        tmp = Path(tempfile.mkdtemp(prefix="hml-dir-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        k = tmp / "a/tools/m27/kext/AnathemaAMFI"
        k.mkdir(parents=True)
        for nome, testo in (("devid.h", DEVID_H), ("devid.c", DEVID_C), ("trustcache.h", TRUST_H), ("trustcache.c", TRUST_C)):
            (k / nome).write_text(testo.replace("FUNZIONE", funzione))
        (tmp / "pezzi").mkdir()
        return tmp

    def test_both_interfaces(self):
        for funzione, opz, attesi in (("anx_ents_platform_check", [], {0: "ammessi", 1: "rifiutato"}),
                                      ("anx_ents_check", ["-DHML_ENTS_CHECK"], {0: "ammessi", 1: "rifiutato", 2: "rifiutato"})):
            tmp = self.anathema(funzione)
            k = tmp / "a/tools/m27/kext/AnathemaAMFI"
            subprocess.run(["cc", *opz, f"-I{k}", "-o", str(tmp / "g"), str(RIC / "diritti-amfi/giudice.c"),
                            str(k / "devid.c"), str(k / "trustcache.c")], check=True)
            for byte, atteso in attesi.items():
                (tmp / "firma").write_bytes(bytes([byte]))
                out = subprocess.run([str(tmp / "g"), str(tmp / "firma"), "-"], capture_output=True, text=True)
                self.assertEqual(out.stdout, f"{atteso}\t{'com.apple.prova' if atteso == 'rifiutato' else ''}\n")
                self.assertEqual(out.returncode, int(atteso == "rifiutato"))

    def controlla(self, tmp: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(RIC / "diritti-amfi/controlla.sh"), str(tmp / "a"), str(tmp / "pezzi")],
                              capture_output=True, text=True)

    def test_controlla_picks_the_rule_and_never_skips_in_silence(self):
        for funzione, regola in (("anx_ents_platform_check", "b473d35b"), ("anx_ents_check", "0.1.3 o più nuova"),
                                 ("altro", "nessun controllo")):
            out = self.controlla(self.anathema(funzione))
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn(regola, out.stdout)
        senza = self.anathema("altro")
        shutil.rmtree(senza / "a/tools/m27/kext")
        out = self.controlla(senza)
        self.assertNotEqual(out.returncode, 0, "the drivers are a submodule: without them the check was not done")
        self.assertIn("NON fatto", out.stdout)


if __name__ == "__main__":
    unittest.main()
