"""F27b: la prova macOS con la Wi-Fi 9560 finta (rete=wifi9560 di prova-igpu-macos.yml), spenta di base.

Solo il testo del workflow: la 9560 finta è iwl-9560 del QEMU di Anthem (lo stesso commit di tools/ricerca-desktop/a39),
la rete WPA2 «anathema» va sul disco come la scrive la live e i registri restano solo testo.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
WF = TOP / ".github/workflows/prova-igpu-macos.yml"


class Wifi9560(unittest.TestCase):
    def setUp(self):
        self.wf = WF.read_text(encoding="utf-8")

    def test_option_is_off_by_default(self):
        block = self.wf[self.wf.index("      rete:"):]
        block = block[:block.index("      chipset:")]
        self.assertIn("wifi9560", re.search(r"options: \[(.*)\]", block).group(1))
        self.assertIn('default: "false"', block)

    def test_same_stick_as_the_nuc8(self):
        self.assertIn("github.event.inputs.rete == 'wifi9560') && 'wifi'", self.wf, "HML_RETE=wifi, like the live")
        self.assertIn("WIFI_SCHEDA: ${{ github.event.inputs.rete == 'wifi9560' && '9560' || '' }}", self.wf)
        self.assertIn('[ "$RETE" = wifi ] || [ "$CHIPSET" = a2f0 ]; then', self.wf, "the Anthem QEMU, which has iwl-9560")

    def test_fake_card_and_network(self):
        line = next(ln for ln in self.wf.splitlines() if '[ "$WIFI_SCHEDA" = 9560 ] && NET=' in ln)
        self.assertIn("-device iwl-9560,netdev=wan,addr=04.0", line)
        self.assertIn(",lar=on", line, "LAR like the real cards: itlwm needs a full MCC answer")
        self.assertIn("-device e1000e,netdev=n0,addr=03.0", line, "the I219-V stand-in: wifi keeps M27_NET=1")
        self.assertIn("file=/work/wifi.pcap", line)
        self.assertIn("-d guest_errors", line)
        self.assertIn('WIFI_ENV="-e HML_WIFI_SSID=anathema -e HML_WIFI_CHIAVE=anathema"', self.wf)

    def test_only_text_in_the_logs(self):
        self.assertIn('grep -a "iwl-9000: BAD" igd.log', self.wf)
        self.assertIn("conta-rete.py\" wifi.pcap", self.wf)
        self.assertNotIn("wifi.pcap /work/rapporto", self.wf)

    def test_the_pinned_qemu_is_the_one_with_the_9000_model(self):
        """iwl-9560 came with anthem-qemu's pull request #4 (4b625fb); the pinned commit is the later merge caafa7f."""
        docker = (TOP / "tools/ricerca-desktop/a39/Dockerfile").read_text(encoding="utf-8")
        self.assertIn("ARG QEMU_COMMIT=caafa7ff3c629266111725aa2bc30bacce69ab1c", docker)


class ModelloPerItlwm(unittest.TestCase):
    def test_patch_is_off_by_default_and_only_for_wifi9560(self):
        docker = (TOP / "tools/ricerca-desktop/a39/Dockerfile").read_text(encoding="utf-8")
        self.assertIn("ARG HML_IWL_ITLWM=0", docker)
        self.assertIn('RUN if [ "$HML_IWL_ITLWM" = 1 ]; then sh /igd/iwl-9000-itlwm.sh /qemu; fi', docker)
        self.assertIn('$([ -z "$WIFI_SCHEDA" ] || echo --build-arg HML_IWL_ITLWM=1)', WF.read_text(encoding="utf-8"))

    def test_patch_touches_only_the_model(self):
        patch = (TOP / "tools/simulatore-igpu/iwl-9000-itlwm.patch").read_text(encoding="utf-8")
        files = re.findall(r"^\+\+\+ b/(\S+)", patch, re.M)
        self.assertEqual(files, ["hw/net/iwl-9000.c"])
        self.assertEqual(patch.count("c->group ? c->group : LONG_GROUP"), 2, "group 0 is LONG_GROUP")
        self.assertIn("timer_mod(s->calib_timer, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + 30);", patch)
        self.assertIn("timer_del(s->calib_timer);", patch, "a reset drops pending results")


if __name__ == "__main__":
    unittest.main()
