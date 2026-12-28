"""hwprobe.anathema: the hardware report in anathema-hwdb's format.

The first class repeats, against the shipped copy of compat.json, the checks of
anathema-hwdb's own test suite (crates/anathema-hwdb/tests/check.rs): the port
must give the verdicts the Rust library gives.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import tempfile
import unittest

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase

import hwprobe
from hwprobe import __main__ as cli
from hwprobe import anathema as an

PLAIN_LINE = re.compile(r"^[0-9a-f]{4}:[0-9a-f]{4}(?: class=[0-9a-f]{4,6})?$")   # hwdb's parse.rs, plain lists


def compat():
    return an.load_compat()[0]


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class SameAsHwdb(unittest.TestCase):
    """crates/anathema-hwdb/tests/check.rs, on the shipped compat.json."""

    def pci(self, v, d, klass=None):
        return an.verdict_pci(compat(), v, d, None, klass)

    def test_pci_lookup(self):
        v = self.pci(0x8086, 0x15b8, "020000")                       # I219-V, AnathemaGbE
        self.assertEqual(v["verdict"], "untested")
        self.assertEqual(v["kext"], "net.summyt.anathema.gbe")
        self.assertEqual(self.pci(0x1af4, 0x1000, "020000")["verdict"], "partial")      # virtio-net
        self.assertEqual(self.pci(0x15ad, 0x07b0, "020000")["verdict"], "unsupported")  # vmxnet3
        v = self.pci(0x10ec, 0x8168, "020000")                        # RTL8168: third-party driver only
        self.assertEqual(v["verdict"], "untested")
        self.assertIn("RealtekRTL8111", v["detail"])
        self.assertIn("switched off", v["note"])
        self.assertEqual(self.pci(0x8086, 0x15f3)["verdict"], "unsupported")
        v = self.pci(0x1234, 0xABCD)
        self.assertEqual(v["verdict"], "unsupported")
        self.assertIsNone(v["kext"])

    def test_class_rules(self):
        v = self.pci(0x1022, 0x149C, "0c0330")                        # xHCI no id lists
        self.assertEqual(v["verdict"], "partial")
        self.assertTrue("not widely tested" in v["note"] or "worked on a PC like yours" in v["note"], v["note"])
        self.assertIn("one machine", v["detail"])
        self.assertEqual(v["kext"], "com.apple.driver.usb.AppleUSBXHCIPCI")
        v = self.pci(0x8086, 0x0412, "030000")                        # display: framebuffer only
        self.assertEqual(v["kext"], "net.summyt.anathema.fb")
        self.assertIn("no graphics acceleration", v["note"])
        v = self.pci(0x1022, 0x149C, "0c03")                          # class only partly known
        self.assertIn("partly known", v["detail"])
        self.assertEqual(self.pci(0x8086, 0x8C20, "040300")["kext"], "net.summyt.anathema.hda")

    def test_cpu_and_usb(self):
        c = compat()
        v = an.verdict_cpu(c, "GenuineIntel", 6, 0x3C)
        self.assertEqual(v["verdict"], "supported")                   # the OptiPlex 9020 reached the desktop
        self.assertIn("processor is supported", v["note"])
        self.assertIn("Haswell", v["detail"])
        self.assertIn("AMD", an.verdict_cpu(c, "AuthenticAMD", 25, 0x21)["note"])
        self.assertIn("not in the database", an.verdict_cpu(c, "GenuineIntel", 15, 1)["detail"])
        v = an.verdict_usb(c, 0x1234, 0x5678)
        self.assertEqual(v["verdict"], "untested")
        self.assertIn("class drivers", v["detail"])

    def test_issue_url_fills_the_template(self):
        c = compat()
        parts = [an.verdict_cpu(c, "GenuineIntel", 6, 0x3C, "Intel Core i5-4590"),
                 an.verdict_pci(c, 0x8086, 0x15B8, None, "020000")]
        _title, _body, url = an.issue({"machine": "Dell OptiPlex 9020", "board": ""}, parts)
        self.assertTrue(url.startswith(
            "https://github.com/summythq/anathema-hwdb/issues/new?template=hardware-report.md"
            "&labels=hardware-report&title=%5Bhw%5D%208086%3A15b8"), url)
        self.assertIn("Dell%20OptiPlex%209020", url)
        self.assertIn("Intel%20Core%20i5-4590", url)
        self.assertIn("pci%208086%3A15b8", url)
        self.assertNotIn(" ", url)
        self.assertNotIn("\n", url)
        self.assertEqual(an.url_encode("a b/c\n~"), "a%20b%2Fc%0A~")

    def test_issue_url_stays_short(self):
        c = compat()
        parts = [an.verdict_pci(c, 0x8086, 0x1000 + i) for i in range(400)]
        _title, body, url = an.issue({}, parts)
        self.assertLessEqual(len(url), an.MAX_URL)
        self.assertIn("more not listed", body)

    def test_url_encode_keeps_utf8(self):
        self.assertEqual(an.url_encode("è"), "%C3%A8")


class Compat(unittest.TestCase):
    def test_shipped_copy(self):
        doc, source = an.load_compat()
        self.assertTrue(an.valid_compat(doc))
        self.assertEqual(source["kind"], "snapshot")
        self.assertEqual(source["kdk"], "26C5056a")
        self.assertEqual(source["commit"], an.SNAPSHOT["commit"])
        self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(an.SNAPSHOT_PATH), "anathema-hwdb-LICENSE")))

    def test_newer_file_is_used_and_a_bad_one_is_not(self):
        with tempfile.TemporaryDirectory() as d:
            good = os.path.join(d, "good.json")
            doc = compat()
            doc["pci"]["1234:abcd"] = {"kext": "x", "note": "n", "detail": "d", "v": "supported"}
            with open(good, "w", encoding="utf-8") as fh:
                json.dump(doc, fh)
            loaded, source = an.load_compat(good)
            self.assertEqual(source["kind"], "online")
            self.assertEqual(an.verdict_pci(loaded, 0x1234, 0xABCD)["verdict"], "supported")
            for content in ("not json", "[]", json.dumps({"meta": {"schema": 2}, "pci": {}, "usb": {},
                                                          "classes": [], "cpu": []})):
                bad = os.path.join(d, "bad.json")
                with open(bad, "w", encoding="utf-8") as fh:
                    fh.write(content)
                self.assertEqual(an.load_compat(bad)[1]["kind"], "snapshot")
            self.assertEqual(an.load_compat(os.path.join(d, "missing.json"))[1]["kind"], "snapshot")

    def test_subsystem_entry_wins(self):
        doc = compat()
        doc["pci"]["8086:15b8:1028:0123"] = {"kext": "y", "note": "board-specific", "detail": "d", "v": "partial"}
        v = an.verdict_pci(doc, 0x8086, 0x15B8, (0x0123 << 16) | 0x1028, "020000")
        self.assertEqual(v["note"], "board-specific")
        self.assertEqual(an.verdict_pci(doc, 0x8086, 0x15B8, (0x9999 << 16) | 0x1028, "020000")["kext"],
                         "net.summyt.anathema.gbe")


class Report(ProbeCase):
    def make(self, build, tweak=None, **kwargs):
        m = build(self.root(), **kwargs)
        if tweak:
            tweak(m)
        facts = hwprobe.collect(self.root())
        return an.report(facts, version="9.9"), facts

    def test_laptop(self):
        rep, _facts = self.make(fx.build_thinkpad_t480s)
        parts = rep["parts"]
        self.assertEqual(parts[0]["kind"], "cpu")
        self.assertEqual(parts[0]["id"], "intel:6:0x8e")
        ids = {p["id"]: p for p in parts}
        self.assertEqual(ids["8086:24fd"]["verdict"], "unsupported")          # Intel 8265 Wi-Fi
        self.assertEqual(ids["8086:15d8"]["kext"], "net.summyt.anathema.gbe")   # I219-V
        self.assertIn("8087:0a2b", ids)                                         # USB Bluetooth
        self.assertEqual(ids["8086:15d8"]["area"], "network")
        self.assertEqual(sum(rep["counts"].values()), len(parts) - 1)
        self.assertEqual(rep["machine"]["machine"], "LENOVO 20L7CTO1WW")
        self.assertIn("BIOS/UEFI", rep["machine"]["board"])
        self.assertTrue(rep["title"].startswith("[hw] 8086:5917"))
        self.assertIn("HackMate-Live 9.9", rep["body"])
        self.assertIn("anathema-hwdb " + an.SNAPSHOT["commit"], rep["body"])
        self.assertFalse(rep["virtual"])

    def test_only_the_classes_anathema_checks(self):
        rep, facts = self.make(fx.build_desktop_z390)
        kinds = {p["kind"] for p in rep["parts"]}
        self.assertEqual(kinds, {"cpu", "pci"})
        bridges = [d for d in facts["pci"] if d["class_code"] in (0x0600, 0x0604, 0x0601)]
        self.assertTrue(bridges)
        reported = {p["id"] for p in rep["parts"]}
        self.assertFalse(any(f"{d['vendor_id']}:{d['device_id']}" in reported for d in bridges
                             if d["class_code"] == 0x0604))
        # ... but the device list for `hwdb check` has every PCI device
        lines = rep["devices"].splitlines()
        self.assertEqual(len(lines), len(facts["pci"]))
        self.assertTrue(all(PLAIN_LINE.match(line) for line in lines), lines)

    def test_placeholder_names_are_left_out(self):
        rep, _ = self.make(fx.build_desktop_z390)              # "System Product Name" from ASUS
        self.assertEqual(rep["machine"]["machine"], "")
        self.assertIn("ROG STRIX Z390-E GAMING", rep["machine"]["board"])

    def test_no_serials_uuids_or_mac_addresses(self):
        def private(m):
            m.dmi(product_serial="PF1ABCDE", board_serial="L1HF95X0123", product_uuid="4c4c4544-0042-3510-8048-b4c04f4d3132",
                  chassis_serial="CHS-7788")
            m.file("/sys/class/net/eth0/address", "8c:16:45:aa:bb:cc")
        rep, _ = self.make(fx.build_thinkpad_t480s, private)
        out = os.path.join(self.tmp, "out")
        files = an.write_files(rep, out)
        everything = json.dumps(rep) + "".join(read(f) for f in files)
        for secret in ("PF1ABCDE", "L1HF95X0123", "4c4c4544", "CHS-7788", "8c:16:45:aa:bb:cc"):
            self.assertNotIn(secret, everything)

    def test_virtual_machine_is_flagged(self):
        def vm(m):
            m.cpu("GenuineIntel", 6, 0x9E, 10, "QEMU Virtual CPU", cores=2, threads=2, hypervisor=True)
        rep, _ = self.make(fx.build_desktop_z390, vm)
        self.assertTrue(rep["virtual"])
        self.assertIn("virtuale", an.render_text(rep))

    def test_files_and_html_escaping(self):
        def odd(m):
            m.dmi(product_name='<script>alert("x")</script>', sys_vendor="Acme & Co")
        rep, _ = self.make(fx.build_thinkpad_t480s, odd)
        files = an.write_files(rep, os.path.join(self.tmp, "out"))
        self.assertEqual([os.path.basename(f) for f in files], list(an.file_names()))
        page = read(files[1])
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
        href = re.search(r'<a href="([^"]+)">', page).group(1)
        self.assertTrue(href.startswith(an.REPO_URL + "/issues/new?"))
        self.assertNotIn("<", href)
        text = read(files[0])
        self.assertIn(rep["url"], text)
        self.assertIn("**What you tested**", text)
        self.assertEqual(read(files[2]), rep["devices"])

    def test_odd_facts_never_raise(self):
        for facts in (None, {}, [], "x", {"cpu": None, "pci": "nonsense"}, {"pci": [1, {"class_code": 0x0200}]},
                      {"cpu": {"family": 6}}, {"usb": {"network": [{"ids": "zz:yy"}]}}):
            rep = an.report(facts, version="")
            self.assertIn(rep["url"].split("?")[0], (an.REPO_URL + "/issues/new",))
            self.assertIsInstance(an.render_text(rep), str)

    def test_english(self):
        previous = hwprobe.get_language()
        self.addCleanup(hwprobe.set_language, previous)
        hwprobe.set_language("en")
        rep, _ = self.make(fx.build_thinkpad_t480s)
        text = an.render_text(rep) + an.instructions()
        self.assertIn("HARDWARE REPORT FOR ANATHEMA", text)
        self.assertIn("anathema-report.html", text)
        for word in (" non ", " per ", " che ", "Scheda", "Dispositivi", "segnalazione"):
            self.assertNotIn(word, text)
        self.assertEqual(an.file_names(), ("anathema-report.txt", "anathema-report.html", "anathema-devices.txt"))


class Processors(Report):
    """One line on processors, cores and threads for macOS 27, and whether the all-processor test is advised."""

    def cpu(self, *args, extra=" constant_tsc nonstop_tsc", **kwargs):
        def tweak(m):
            flags = kwargs.pop("flags", None)
            flags = (fx.INTEL_FLAGS if "Intel" in args[0] else fx.AMD_FLAGS) if flags is None else flags
            m.cpu(*args, flags=flags + extra, **kwargs)
        return self.make(fx.build_desktop_z390, tweak)[0]

    def test_skylake_desktop_of_a_friend(self):
        rep = self.cpu("GenuineIntel", 6, 0x5E, 3, "Intel(R) Core(TM) i5-6600 CPU @ 3.30GHz", cores=4, threads=4)
        self.assertEqual(rep["cpus"], {"sockets": 1, "cores": 4, "threads": 4, "default": "tutti", "try": True,
                                       "why": "intel"})
        line = [l for l in an.render_text(rep).splitlines() if l.startswith("Processori per macOS 27")]
        self.assertEqual(line, ["Processori per macOS 27: 1 processore, 4 core, 4 thread; "
                                "all'installazione si propone: tutti (Intel Haswell o più recente con TSC "
                                "invariante: come i PC su cui gli autori di Anathema arrivano alla scrivania con "
                                "tutti i core)."])
        self.assertNotIn("cpus=1", rep["body"], "the issue for Anathema's authors is unchanged")

    def test_hyper_threading_and_ryzen(self):
        rep = self.cpu("GenuineIntel", 6, 0x5E, 3, "Intel(R) Core(TM) i7-6700K CPU @ 4.00GHz", cores=4, threads=8)
        self.assertEqual((rep["cpus"]["cores"], rep["cpus"]["threads"], rep["cpus"]["try"]), (4, 8, True))
        rep = self.cpu("AuthenticAMD", 0x19, 0x50, 0, "AMD Ryzen 5 5500", cores=6, threads=12)
        self.assertEqual((rep["cpus"]["try"], rep["cpus"]["why"]), (True, "amd"))

    def test_all_of_them_where_nothing_speaks_against(self):
        """Never tried is not a reason for one: all of them, with the warning and the way back from the stick."""
        cases = {
            "virtual": self.cpu("GenuineIntel", 6, 0x5E, 3, "QEMU Virtual CPU", cores=4, threads=4, hypervisor=True),
            "old": self.cpu("GenuineIntel", 6, 0x3A, 9, "Intel(R) Core(TM) i5-3570", cores=4, threads=4),
        }
        for why, rep in cases.items():
            with self.subTest(why=why):
                self.assertEqual((rep["cpus"]["try"], rep["cpus"]["why"], rep["cpus"]["default"]), (True, why, "tutti"))
                self.assertIn("all'installazione si propone: tutti", an.render_text(rep))

    def test_when_one_processor_stays(self):
        cases = {
            "one": self.cpu("GenuineIntel", 6, 0x5E, 3, "Intel(R) Celeron(R) G3900", cores=1, threads=1),
            "tsc": self.cpu("GenuineIntel", 6, 0x5E, 3, "Intel(R) Core(TM) i5-6600", cores=4, threads=4,
                            extra=" constant_tsc"),
            "hybrid": self.cpu("GenuineIntel", 6, 0x97, 2, "12th Gen Intel(R) Core(TM) i5-12600K", cores=10,
                               threads=16, extra=" constant_tsc nonstop_tsc hybrid"),
        }
        for why, rep in cases.items():
            with self.subTest(why=why):
                self.assertEqual((rep["cpus"]["try"], rep["cpus"]["why"], rep["cpus"]["default"]), (False, why, "1"))
                self.assertIn("si propone: uno solo (cpus=1)", an.render_text(rep))

    def test_unknown_flags_do_not_block_and_english(self):
        from hwprobe import cpu as hcpu
        facts = {"vendor": "intel", "class": "client", "candidates": [{"generation": 6}], "cores": 4, "threads": 4,
                 "sockets": 1, "flags": {}}
        self.assertTrue(hcpu.macos27_cpus(facts)["try"], "no flags line: unknown, not «absent»")
        self.assertEqual(hcpu.macos27_cpus(facts, virtual=True)["why"], "virtual")
        self.assertEqual(hcpu.macos27_cpus(None)["default"], "tutti")
        previous = hwprobe.get_language()
        self.addCleanup(hwprobe.set_language, previous)
        hwprobe.set_language("en")
        self.assertEqual(hcpu.macos27_cpus_line(hcpu.macos27_cpus(facts)),
                         "Processors for macOS 27: 1 processor, 4 cores, 4 threads; proposed when installing: "
                         "all of them (Intel Haswell or newer with an invariant TSC: like the PCs "
                         "where Anathema's authors reach the desktop with all the cores).")


class Cli(ProbeCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(list(args))
        return rc, out.getvalue(), err.getvalue()

    def test_json_and_files(self):
        fx.build_desktop_ryzen(self.root())
        out = os.path.join(self.tmp, "files")
        rc, text, _ = self.run_cli("--root", self.root(), "--anathema", "--json", "--anathema-out", out)
        self.assertEqual(rc, 0)
        doc = json.loads(text)
        for key in ("source", "virtual", "machine", "parts", "counts", "title", "body", "url", "devices", "files",
                    "text", "instructions"):
            self.assertIn(key, doc)
        self.assertEqual(sorted(os.listdir(out)), sorted(an.file_names()))
        self.assertNotIn("HackMate-Live 1", doc["body"], "a test tree has no release file")

    def test_text_in_english_with_a_newer_database(self):
        fx.build_desktop_ryzen(self.root())
        newer = os.path.join(self.tmp, "compat.json")
        with open(newer, "w", encoding="utf-8") as fh:
            json.dump(compat(), fh)
        rc, text, _ = self.run_cli("--root", self.root(), "--anathema", "--lang", "en", "--anathema-compat", newer)
        self.assertEqual(rc, 0)
        self.assertIn("HARDWARE REPORT FOR ANATHEMA", text)
        self.assertIn("downloaded just now", text)
        self.assertIn("https://github.com/summythq/anathema-hwdb/issues/new?", text)

    def test_the_normal_run_is_unchanged(self):
        fx.build_desktop_ryzen(self.root())
        rc, text, _ = self.run_cli("--root", self.root(), "--json", "--checks")
        self.assertEqual(rc, 0)
        self.assertNotIn("anathema", json.loads(text))


if __name__ == "__main__":
    unittest.main()
