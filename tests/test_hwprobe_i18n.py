"""hwprobe in Italian and English: catalogue, language switch, reference machines, command line.

Italian is the source language and what every other hwprobe test asserts on;
this file checks that English is complete, that it is selected when the text
is produced, and that nothing but the text depends on the language.
"""

from __future__ import annotations

import ast
import contextlib
import glob
import importlib
import io
import json
import os
import re
import string
import subprocess
import sys
import unittest

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase

import hwprobe
from hwprobe import __main__ as cli
from hwprobe import i18n, i18n_en

PKG = os.path.join(fx.LIB, "hwprobe")
MARKERS = ("_", "N_", "F_")
WORD_RE = re.compile(r"[A-Za-zÀ-ÿ]+")
PLACEHOLDER_RE = re.compile(r"\{\w*\}")

# Words of the Italian catalogue that are also English words, or that turn up
# in hardware names: they prove nothing about the language of a text.
NOT_TELLING = frozenset({
    "media", "forum", "panic", "patch", "prime", "quirk", "tablet", "pronto", "prima", "primo", "catena",
    "piccolo", "grande", "madre", "serie", "firma", "campo", "norma", "sistema", "errore",
})
# Short words and stems that are unmistakably Italian (the automatic list
# below only takes words of five letters or more).
ITALIAN_SHORT_WORDS = frozenset({"non", "che", "nel", "più", "già", "può", "sono", "alla", "sul", "dei", "gli"})
ITALIAN_STEMS = ("rilevat", "disattiv", "chiavett", "portatil", "generazion", "modalit", "nessun", "impostazion",
                 "scheda", "schede")


def words(text: str) -> set[str]:
    return {w.lower() for w in WORD_RE.findall(PLACEHOLDER_RE.sub(" ", text))}


def italian_only_words(min_len: int = 5) -> set[str]:
    """Words used in the Italian catalogue keys and in no English translation."""
    italian, english = set(), set()
    for catalogue in (i18n_en.EN, i18n_en.EN_FACTS):
        for source, target in catalogue.items():
            italian |= words(source)
            english |= words(target)
    return {w for w in italian - english if len(w) >= min_len} - NOT_TELLING


ITALIAN_WORDS = italian_only_words()


def italian_in(text: str) -> list[str]:
    """The unmistakably Italian words found in ``text`` (empty for English text)."""
    found = words(text) & (ITALIAN_WORDS | ITALIAN_SHORT_WORDS)
    low = text.lower()
    found |= {stem for stem in ITALIAN_STEMS if stem in low}
    return sorted(found)


def source_trees() -> dict[str, ast.Module]:
    trees = {}
    for path in sorted(glob.glob(os.path.join(PKG, "*.py"))):
        with open(path, encoding="utf-8") as fh:
            trees[os.path.basename(path)] = ast.parse(fh.read(), filename=path)
    return trees


def marker_calls(trees: dict[str, ast.Module]):
    """(file, line, marker, first argument node, call node) of every _() / N_() / F_() call."""
    for name, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in MARKERS:
                yield name, node.lineno, node.func.id, (node.args[0] if node.args else None), node


def literals(trees: dict[str, ast.Module]) -> tuple[dict[str, str], dict[str, str]]:
    """Translatable literals found in the sources: ({text: where} for _/N_, the same for F_)."""
    messages, facts = {}, {}
    for name, line, marker, arg, _call in marker_calls(trees):
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            (facts if marker == "F_" else messages).setdefault(arg.value, f"{name}:{line}")
    return messages, facts


class LanguageCase(ProbeCase):
    """ProbeCase that leaves the process in the language it found."""

    def setUp(self):
        super().setUp()
        self.addCleanup(hwprobe.set_language, hwprobe.get_language())
        hwprobe.set_language("it")


# ---------------------------------------------------------------------------
# The catalogue against the sources
# ---------------------------------------------------------------------------
class Catalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trees = source_trees()
        cls.messages, cls.facts = literals(cls.trees)

    def test_the_sources_are_marked_at_all(self):
        self.assertGreater(len(self.messages), 250)
        self.assertGreater(len(self.facts), 60)
        for module in ("checks.py", "report.py", "reconcile.py", "__main__.py"):
            self.assertTrue(any(where.startswith(module) for where in self.messages.values()), module)

    def test_every_literal_has_an_english_entry(self):
        missing = [f"{where}: {text!r}" for text, where in self.messages.items() if text not in i18n_en.EN]
        self.assertEqual(missing, [], "texts wrapped in _()/N_() without an entry in i18n_en.EN")
        missing = [f"{where}: {text!r}" for text, where in self.facts.items() if text not in i18n_en.EN_FACTS]
        self.assertEqual(missing, [], "facts strings marked F_() without an entry in i18n_en.EN_FACTS")

    def test_no_entry_is_unused(self):
        self.assertEqual([k for k in i18n_en.EN if k not in self.messages], [])
        stale = [k for k in i18n_en.EN_FACTS if k not in self.facts and k not in i18n_en.FACT_TOKENS]
        self.assertEqual(stale, [])
        for token in i18n_en.FACT_TOKENS:
            self.assertIn(token, i18n_en.EN_FACTS)

    def test_placeholders_match(self):
        for name, catalogue in (("EN", i18n_en.EN), ("EN_FACTS", i18n_en.EN_FACTS)):
            for source, target in catalogue.items():
                with self.subTest(catalogue=name, source=source):
                    self.assertEqual(sorted(i18n.template_fields(source)), sorted(i18n.template_fields(target)))
                    self.assertNotIn("", i18n.template_fields(source), "placeholders are named")
                    # both sides survive str.format() with the same arguments
                    args = {field: "x" for field in i18n.template_fields(source)}
                    source.format(**args)
                    target.format(**args)

    def test_translations_are_real(self):
        same = {"OK", "[OK]", "Audio"}
        for name, catalogue in (("EN", i18n_en.EN), ("EN_FACTS", i18n_en.EN_FACTS)):
            for source, target in catalogue.items():
                with self.subTest(catalogue=name, source=source):
                    self.assertTrue(target.strip())
                    self.assertEqual(target, target.strip() if source == source.strip() else target)
                    if source not in same:
                        self.assertNotEqual(source, target)
                    self.assertEqual(italian_in(target), [], target)
                    self.assertNotIn("«", target)
                    # same closing punctuation, so sentences can be joined in either language
                    self.assertEqual(source.endswith("."), target.endswith("."), target)
                    self.assertEqual(source.endswith(":"), target.endswith(":"), target)

    def test_markers_take_literals(self):
        """An f-string or a concatenation inside _() could never be found in the catalogue."""
        for name, line, marker, arg, call in marker_calls(self.trees):
            with self.subTest(where=f"{name}:{line}"):
                self.assertEqual((len(call.args), call.keywords), (1, []))
                if isinstance(arg, ast.Constant):
                    self.assertIsInstance(arg.value, str)
                else:
                    # the only other form: _(variable) for a text marked N_() where it was written
                    self.assertEqual(marker, "_")
                    self.assertIsInstance(arg, ast.Name)

    def test_tables_translated_later_are_marked(self):
        """Texts kept in module-level tables go through N_() there and _() at the point of use."""
        checks, reconcile, report = (importlib.import_module(f"hwprobe.{name}")
                                     for name in ("checks", "reconcile", "report"))
        for _needle, _level, title, detail, fix in checks._UPSTREAM.values():
            for text in (title, detail, fix):
                self.assertIn(text, i18n_en.EN)
        for table in (report._LEVEL_LABEL, cli._LEVEL_MARK):
            self.assertEqual(sorted(table), sorted(hwprobe.LEVELS))
            for text in table.values():
                self.assertIn(text, i18n_en.EN)
        self.assertIn(reconcile._OFF_ROOT_REASON, i18n_en.EN)

    def test_underscore_is_never_rebound(self):
        """`for label, _ in rows` in a function would shadow the translator there."""
        for name, tree in self.trees.items():
            imports = any(isinstance(n, ast.ImportFrom) and any(a.name == "_" for a in n.names)
                          for n in ast.walk(tree))
            if not imports and name != "i18n.py":
                continue
            for node in ast.walk(tree):
                rebound = (isinstance(node, ast.Name) and node.id == "_" and isinstance(node.ctx, ast.Store)) \
                    or (isinstance(node, ast.arg) and node.arg == "_")
                self.assertFalse(rebound, f"{name}:{getattr(node, 'lineno', '?')} assigns to _")

    def test_no_italian_sentence_is_left_unmarked(self):
        """A string with spaces and Italian words outside _()/N_()/F_() is a text somebody forgot to wrap."""
        telling = italian_only_words(min_len=4)
        offenders = []
        for name, tree in self.trees.items():
            if name == "i18n_en.py":
                continue
            skip = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body and \
                        isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                    skip.add(id(node.body[0].value))                      # docstring
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in MARKERS:
                    skip.update(id(sub) for sub in ast.walk(node))
            for node in ast.walk(tree):
                unmarked = isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip
                if unmarked and re.search(r"\s", node.value) and words(node.value) & telling:
                    offenders.append(f"{name}:{node.lineno}: {node.value!r}")
        self.assertEqual(offenders, [])

    def test_hwprobe_stays_self_contained(self):
        """Standard library and its own modules only: nothing from the parent directory."""
        own = {os.path.splitext(name)[0] for name in self.trees}
        self.assertLessEqual({"i18n", "i18n_en"}, own)
        for name, tree in self.trees.items():
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level:
                    self.assertEqual(node.level, 1, f"{name}:{node.lineno}")
                    self.assertIn((node.module or "").split(".")[0] or name[:-3], own | {name[:-3]},
                                  f"{name}:{node.lineno}")
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    modules = [node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
                    for module in modules:
                        self.assertIn(module.split(".")[0], sys.stdlib_module_names, f"{name}:{node.lineno}")


# ---------------------------------------------------------------------------
# set_language / get_language and the helpers
# ---------------------------------------------------------------------------
class Switch(LanguageCase):
    def test_public_interface(self):
        for name in ("set_language", "get_language"):
            self.assertIn(name, hwprobe.__all__)
            self.assertTrue(callable(getattr(hwprobe, name)))
        self.assertEqual(i18n.LANGUAGES, ("it", "en"))

    def test_set_and_get(self):
        self.assertEqual(hwprobe.set_language("en"), "en")
        self.assertEqual(hwprobe.get_language(), "en")
        self.assertEqual(hwprobe.set_language("it"), "it")
        self.assertEqual(hwprobe.get_language(), "it")
        self.assertEqual(hwprobe.set_language(" EN "), "en")

    def test_anything_else_is_italian(self):
        for code in ("xx", "", None, "english", "en_US", "de", 7, ["en"]):
            hwprobe.set_language("en")
            with self.subTest(code=code):
                self.assertEqual(hwprobe.set_language(code), "it")
                self.assertEqual(hwprobe.get_language(), "it")

    def test_missing_entry_falls_back_to_italian(self):
        hwprobe.set_language("en")
        self.assertEqual(i18n._("testo che non esiste nel catalogo {x}"), "testo che non esiste nel catalogo {x}")
        self.assertEqual(i18n.localize("stringa mai vista"), "stringa mai vista")
        self.assertEqual(i18n._("Processore"), "Processor")
        hwprobe.set_language("it")
        self.assertEqual(i18n._("Processore"), "Processore")

    def test_markers_do_nothing(self):
        hwprobe.set_language("en")
        self.assertEqual(i18n.N_("Processore"), "Processore")
        self.assertEqual(i18n.F_("produttore non gestito"), "produttore non gestito")

    def test_ordinal(self):
        self.assertEqual([i18n.ordinal(n) for n in (1, 2, 8, 11)], ["1ª", "2ª", "8ª", "11ª"])
        hwprobe.set_language("en")
        self.assertEqual([i18n.ordinal(n) for n in (1, 2, 3, 4, 8, 10, 11, 12, 13, 14, 21, 22, 23, 101, 111)],
                         ["1st", "2nd", "3rd", "4th", "8th", "10th", "11th", "12th", "13th", "14th", "21st",
                          "22nd", "23rd", "101st", "111th"])
        self.assertEqual(i18n.ordinal("x"), "xth")

    def test_localize_recognises_every_facts_template(self):
        """Fill each Italian template, as the probe does, and get the English one with the same values back."""
        samples = ("Notebook", "ELAN0672", r"\_SB_.PCI0.I2C1.TPD0", "8086", "0x55", "0000:00:0d.2")
        for source, target in i18n_en.EN_FACTS.items():
            fields = i18n.template_fields(source)
            args = {field: samples[i % len(samples)] for i, field in enumerate(fields)}
            with self.subTest(source=source):
                self.assertEqual(len(fields), len(set(fields)), "a placeholder appears once")
                parts = list(string.Formatter().parse(source))
                if fields:
                    self.assertTrue(any(literal.strip() for literal, _name, _spec, _conv in parts))
                    self.assertTrue(all(literal for literal, name, _spec, _conv in parts[1:] if name),
                                    "two placeholders need text between them")
                hwprobe.set_language("it")
                self.assertEqual(i18n.localize(source.format(**args)), source.format(**args))
                hwprobe.set_language("en")
                self.assertEqual(i18n.localize(source.format(**args)), target.format(**args))

    def test_localize_leaves_other_things_alone(self):
        hwprobe.set_language("en")
        for value in ("", None, 3, "Kaby Lake-R / Coffee Lake-U", "/proc/cpuinfo", "MSR 0xE2 bit 15", "I2C-HID (X)"):
            self.assertEqual(i18n.localize(value), value)
        # a placeholder value that is itself a facts string is translated too
        self.assertEqual(i18n.localize("tipo di chassis SMBIOS: sconosciuto, nessuna batteria di sistema"),
                         "SMBIOS chassis type: unknown, no system battery")
        self.assertEqual(i18n.localize("alta"), "high")

    def test_language_is_read_when_the_text_is_produced(self):
        fx.build_thinkpad_t480s(self.root())
        facts = hwprobe.collect(self.root())
        seen = []
        for code in ("it", "en", "it", "en"):
            hwprobe.set_language(code)
            by_id = self.by_id(hwprobe.run_checks(facts))
            rows = dict(hwprobe.summary(facts))
            seen.append((by_id["cpu"]["title"], by_id["cpu"]["detail"], sorted(rows)[:3]))
        self.assertEqual(seen[0], seen[2])
        self.assertEqual(seen[1], seen[3])
        self.assertEqual(seen[0][0], "Processore riconosciuto")
        self.assertIn("8ª generazione", seen[0][1])
        self.assertEqual(seen[1][0], "Processor recognized")
        self.assertIn("8th-generation Intel (Kaby Lake-R)", seen[1][1])


# ---------------------------------------------------------------------------
# The reference machines in both languages
# ---------------------------------------------------------------------------
MACHINES = [
    ("t480s", fx.build_thinkpad_t480s, {}, fx.hackmate_profile_t480s, {}),
    ("t480s-no-battery", fx.build_thinkpad_t480s, {"battery": False, "secure_boot": True},
     fx.hackmate_profile_t480s, {"battery": False}),
    ("z390", fx.build_desktop_z390, {}, fx.hackmate_profile_z390, {}),
    ("z390-raid", fx.build_desktop_z390, {"sata_raid": True, "hdmi_first": False},
     fx.hackmate_profile_z390, {"hdmi_first": False}),
    ("ryzen", fx.build_desktop_ryzen, {}, fx.hackmate_profile_ryzen, {}),
    ("ryzen-ups", fx.build_desktop_ryzen, {"ups": True}, fx.hackmate_profile_ryzen, {"battery_seen": True}),
    ("tigerlake", fx.build_laptop_tigerlake, {}, fx.hackmate_profile_tigerlake, {}),
    ("tigerlake-no-vmd-driver", fx.build_laptop_tigerlake, {"vmd_driver": False, "wifi": (0x10EC, 0x8852)},
     fx.hackmate_profile_tigerlake, {}),
    ("tigerlake-broadcom", fx.build_laptop_tigerlake, {"wifi": (0x14E4, 0x43A0)}, fx.hackmate_profile_tigerlake, {}),
    ("tigerlake-mediatek", fx.build_laptop_tigerlake, {"wifi": (0x14C3, 0x7961)}, fx.hackmate_profile_tigerlake, {}),
    ("pentium", fx.build_desktop_pentium, {}, fx.hackmate_profile_pentium, {}),
    ("pentium-notebook-chassis", fx.build_desktop_pentium, {"chassis_type": 10}, fx.hackmate_profile_pentium, {}),
]


def produce(facts: dict, upstream_profile: dict | None) -> dict:
    """Everything hwprobe says about one machine, in the current language."""
    result = {"profile": None, "corrections": None, "notes": []}
    if upstream_profile is not None:
        result = hwprobe.reconcile_full(upstream_profile, facts)
    profile, corrections = result["profile"], result["corrections"]
    return {
        "profile": profile,
        "corrections": corrections or [],
        "notes": result["notes"],
        "checks": hwprobe.run_checks(facts, profile),
        "summary": hwprobe.summary(facts, profile),
        "text": hwprobe.render_text(facts, profile, corrections),
    }


def user_texts(out: dict) -> list[str]:
    texts = [out["text"]]
    for label, value in out["summary"]:
        texts += [label, value]
    for check in out["checks"]:
        texts += [check["title"], check["detail"], check["fix"]]
    texts += [item["reason"] for item in out["corrections"] + out["notes"]]
    return texts


class MachinesInEnglish(LanguageCase):
    def both_languages(self, facts, upstream_profile):
        hwprobe.set_language("it")
        italian = produce(facts, upstream_profile)
        hwprobe.set_language("en")
        english = produce(facts, upstream_profile)
        hwprobe.set_language("it")
        again = produce(facts, upstream_profile)
        return italian, english, again

    def assert_same_but_for_the_words(self, italian, english):
        self.assertEqual(italian["profile"], english["profile"])
        self.assertEqual([(c["id"], c["level"]) for c in italian["checks"]],
                         [(c["id"], c["level"]) for c in english["checks"]])
        for key, fields in (("corrections", ("field", "old", "new")), ("notes", ("field", "current", "suggested"))):
            self.assertEqual([tuple(item[f] for f in fields) for item in italian[key]],
                             [tuple(item[f] for f in fields) for item in english[key]])
        self.assertEqual(len(italian["summary"]), len(english["summary"]))
        self.assertEqual(len(italian["text"].splitlines()), len(english["text"].splitlines()))

    def assert_english(self, english):
        for check in english["checks"]:
            self.assertTrue(check["title"].strip(), check["id"])
            self.assertTrue(check["detail"].strip(), check["id"])
            if check["level"] in ("warn", "block"):
                self.assertTrue(check["fix"].strip(), check["id"])
        for label, value in english["summary"]:
            self.assertTrue(label.strip() and value.strip())
        for item in english["corrections"] + english["notes"]:
            self.assertTrue(item["reason"].strip(), item["field"])
        for text in user_texts(english):
            for line in text.splitlines():
                self.assertEqual(italian_in(line), [], line)

    def run_machine(self, name, build, kwargs, profile_fn, profile_kwargs):
        root = self.root(name)
        build(root, **kwargs)
        hwprobe.set_language("en")
        facts_en = hwprobe.collect(root)
        hwprobe.set_language("it")
        facts = hwprobe.collect(root)
        facts_en["collected_at"] = facts["collected_at"]
        self.assertEqual(json.dumps(facts, sort_keys=True, default=str),
                         json.dumps(facts_en, sort_keys=True, default=str), "facts do not depend on the language")
        for with_profile in (True, False):
            with self.subTest(machine=name, hackmate_profile=with_profile):
                upstream_profile = profile_fn(**profile_kwargs) if with_profile else None
                italian, english, again = self.both_languages(facts, upstream_profile)
                self.assertEqual(italian, again, "back to Italian gives the Italian result again")
                self.assert_same_but_for_the_words(italian, english)
                self.assert_english(english)
                self.assertNotEqual(italian["text"], english["text"])
                self.assertNotEqual([c["title"] for c in italian["checks"]], [c["title"] for c in english["checks"]])
                self.assertIn("RIEPILOGO", italian["text"])
                self.assertIn("SUMMARY", english["text"])
                self.assertIn("CHECKS BEFORE YOU START", english["text"])

    def test_without_hackmate(self):
        for machine in MACHINES:
            self.run_machine(*machine)

    def test_with_stub_hackmate(self):
        self.use_stub_hackmate()
        for machine in MACHINES:
            self.run_machine(*machine)

    def test_with_real_hackmate(self):
        self.use_real_hackmate()
        for machine in MACHINES:
            self.run_machine(*machine)

    def test_spot_checks(self):
        fx.build_laptop_tigerlake(self.root())
        facts = hwprobe.collect(self.root())
        hwprobe.set_language("en")
        out = produce(facts, fx.hackmate_profile_tigerlake())
        rows = dict(out["summary"])
        self.assertEqual(rows["Model"], "Dell Inc. XPS 13 9310")
        self.assertIn("11th generation (Tiger Lake)", rows["Processor"])
        self.assertIn("4-core / 8-thread", rows["Processor"])
        self.assertEqual(rows["Type"], "laptop (chassis: Notebook)")
        self.assertIn("Secure Boot enabled", rows["Firmware"])
        self.assertEqual(rows["Wired network"], "not present")
        by_id = self.by_id(out["checks"])
        self.assertEqual(by_id["secure-boot"]["title"], "Secure Boot enabled")
        self.assertIn('set "Secure Boot" to Disabled', by_id["secure-boot"]["fix"])
        self.assertIn('"VMD Controller"', by_id["vmd"]["fix"])
        self.assertIn("AHCI", by_id["vmd"]["fix"])
        self.assertIn("Safe Mode", by_id["vmd"]["fix"])
        self.assertIn("SOF/AVS", by_id["audio"]["detail"])                 # a facts note, translated on display
        self.assertIn("not enumerated", by_id["audio"]["detail"])
        reasons = {c["field"]: c["reason"] for c in out["corrections"]}
        self.assertIn("compares against 'intel'", reasons["cpu_vendor"])
        self.assertIn("[WARNING] Secure Boot enabled", out["text"])
        self.assertIn("    What to do: ", out["text"])
        self.assertIn("(confidence: high)", out["text"])
        self.assertIn("PRIVACY NOTE\n------------\n", out["text"])
        self.assertIn("HARDWARE REPORT — HackMate-Live\n" + "=" * 32 + "\n", out["text"])
        hwprobe.set_language("it")
        self.assertIn("RAPPORTO HARDWARE — HackMate-Live\n" + "=" * 34 + "\n", hwprobe.render_text(facts))

    def test_facts_strings_stay_italian_in_the_facts(self):
        """facts (and facts.json) are data: collecting in English stores the very same strings."""
        fx.build_thinkpad_t480s(self.root())
        hwprobe.set_language("en")
        facts = hwprobe.collect(self.root())
        self.assertEqual(facts["platform"]["reason"], "tipo di chassis SMBIOS: Notebook, batteria presente")
        self.assertEqual(facts["platform"]["confidence"], "alta")
        self.assertEqual(facts["input"]["touchpad"]["detail"], "Synaptics RMI su SMBus (per macOS: touchpad PS/2/SMBus)")
        self.assertEqual(facts["firmware"]["vt_d"]["source"], "tabella ACPI DMAR presente")
        profile, corrections = hwprobe.reconcile(fx.hackmate_profile_t480s(), facts)
        self.assertEqual(profile["touchpad_type"], "ps2")                   # the rules still read the tokens
        self.assertEqual(self.by_field(corrections)["touchpad_type"]["reason"],
                         "touchpad: Synaptics RMI over SMBus (for macOS: a PS/2/SMBus touchpad)")

    def test_report_bundle_has_the_same_files(self):
        fx.build_thinkpad_t480s(self.root())
        facts = hwprobe.collect(self.root())
        listing, texts, data = {}, {}, {}
        for code in ("it", "en"):
            hwprobe.set_language(code)
            profile, corrections = hwprobe.reconcile(fx.hackmate_profile_t480s(), facts)
            out = os.path.join(self.tmp, f"report-{code}")
            written = hwprobe.write_report(facts, out, profile, corrections)
            listing[code] = sorted(os.path.relpath(p, out) for p in written)
            with open(os.path.join(out, "rapporto-hardware.txt"), encoding="utf-8") as fh:
                texts[code] = fh.read()
            with open(os.path.join(out, "facts.json"), "rb") as fh:
                data[code] = fh.read()
        self.assertEqual(listing["it"], listing["en"])
        for expected in ("facts.json", "rapporto-hardware.txt", "profilo-hackmate.json", "acpi/DSDT.aml"):
            self.assertIn(expected, listing["en"])
        self.assertEqual(data["it"], data["en"])
        self.assertIn("CONTROLLI PRIMA DI INIZIARE", texts["it"])
        self.assertIn("CORRECTIONS TO HACKMATE'S PROFILE", texts["en"])
        self.assertIn("serial numbers", texts["en"])
        for line in texts["en"].splitlines():
            self.assertEqual(italian_in(line), [], line)


# ---------------------------------------------------------------------------
# Command line and environment
# ---------------------------------------------------------------------------
class CommandLine(LanguageCase):
    def run_module(self, *argv, lang_env=None, code="-m"):
        env = dict(os.environ, PYTHONPATH=fx.LIB, PYTHONDONTWRITEBYTECODE="1")
        env.pop("HACKMATE_SRC", None)
        env.pop("HML_LANG", None)
        if lang_env is not None:
            env["HML_LANG"] = lang_env
        cmd = [sys.executable, "-m", "hwprobe", *argv] if code == "-m" else [sys.executable, "-c", code]
        return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60, check=False)

    def json_doc(self, *argv, lang_env=None):
        done = self.run_module("--root", self.root(), "--json", "--summary", "--checks", *argv, lang_env=lang_env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def assert_english_doc(self, doc):
        self.assertEqual(doc["lang"], "en")
        labels = [label for label, _value in doc["summary"]]
        self.assertEqual(labels[:2], ["Model", "Processor"])
        self.assertIn("Wired network", labels)
        texts = [t for row in doc["summary"] for t in row]
        for check in doc["checks"]:
            self.assertTrue(check["title"].strip())
            texts += [check["title"], check["detail"], check["fix"]]
        for text in texts:
            self.assertEqual(italian_in(text), [], text)

    def assert_italian_doc(self, doc):
        self.assertEqual(doc["lang"], "it")
        self.assertEqual([label for label, _value in doc["summary"]][:2], ["Modello", "Processore"])
        self.assertTrue(any(italian_in(c["title"] + " " + c["detail"]) for c in doc["checks"]))

    def test_default_language_comes_from_the_environment(self):
        probe = "import hwprobe; print(hwprobe.get_language())"
        for value, expected in ((None, "it"), ("it", "it"), ("en", "en"), ("xx", "it"), ("", "it"), ("fr_FR", "it")):
            with self.subTest(HML_LANG=value):
                done = self.run_module(lang_env=value, code=probe)
                self.assertEqual((done.returncode, done.stdout.strip()), (0, expected), done.stderr)
        later = "import hwprobe; hwprobe.set_language('it'); print(hwprobe.get_language())"
        self.assertEqual(self.run_module(lang_env="en", code=later).stdout.strip(), "it")

    def test_env_selects_english_and_lang_overrides_it(self):
        fx.build_laptop_tigerlake(self.root())
        english = self.json_doc(lang_env="en")
        self.assert_english_doc(english)
        self.assertIn("vmd", [c["id"] for c in english["checks"]])
        italian = self.json_doc("--lang", "it", lang_env="en")
        self.assert_italian_doc(italian)
        self.assertEqual([(c["id"], c["level"]) for c in italian["checks"]],
                         [(c["id"], c["level"]) for c in english["checks"]])
        self.assertEqual(italian["worst_level"], english["worst_level"])
        self.assert_english_doc(self.json_doc("--lang", "en", lang_env="it"))
        self.assert_english_doc(self.json_doc("--lang=en"))
        self.assert_italian_doc(self.json_doc())
        self.assert_italian_doc(self.json_doc(lang_env="xx"))
        self.assert_italian_doc(self.json_doc("--lang", "xx", lang_env="en"))

    def test_raw_facts_are_the_same_in_both_languages(self):
        fx.build_desktop_z390(self.root())
        docs = {}
        for code in ("it", "en"):
            done = self.run_module("--root", self.root(), "--json", "--lang", code)
            self.assertEqual(done.returncode, 0, done.stderr)
            docs[code] = json.loads(done.stdout)
            docs[code].pop("collected_at")
            self.assertNotIn("lang", docs[code])
        self.assertEqual(docs["it"], docs["en"])

    def test_human_output_in_english(self):
        fx.build_laptop_tigerlake(self.root())
        done = self.run_module("--root", self.root(), lang_env="en")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Model:", done.stdout)
        self.assertIn("[WARNING] Intel VMD is enabled", done.stdout)
        self.assertIn("    What to do: In the BIOS, set", done.stdout)
        self.assertIn("[NOTE]", done.stdout)
        self.assertIn("[OK]", done.stdout)
        for line in done.stdout.splitlines():
            self.assertEqual(italian_in(line), [], line)
        for marker in ("[ATTENZIONE]", "[NOTA]", "[BLOCCO]", "Cosa fare"):
            self.assertNotIn(marker, done.stdout)

    def test_spec_and_report_messages_in_english(self):
        fx.build_desktop_z390(self.root())
        profile_path = os.path.join(self.tmp, "scan.json")
        with open(profile_path, "w", encoding="utf-8") as fh:
            json.dump(fx.hackmate_profile_z390(), fh)
        spec = os.path.join(self.tmp, "spec.json")
        report = os.path.join(self.tmp, "report")
        done = self.run_module("--root", self.root(), "--profile", profile_path, "--spec", spec, "--report", report,
                               "--lang", "en", "--hackmate-src", os.path.join(self.tmp, "missing"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Corrections to HackMate's profile (", done.stdout)
        self.assertIn("  note (", done.stdout)
        self.assertIn(f"Spec written to {spec}", done.stdout)
        self.assertIn(f"Report written to {report} (", done.stdout)
        for line in done.stdout.splitlines():
            self.assertEqual(italian_in(line), [], line)
        self.assertTrue(os.path.isfile(os.path.join(report, "rapporto-hardware.txt")))
        with open(spec, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["profile"]["audio_codec"], "Realtek ALCS1220A (ALC1220)")
        # same spec whatever the language
        spec_it = os.path.join(self.tmp, "spec-it.json")
        done = self.run_module("--root", self.root(), "--profile", profile_path, "--spec", spec_it,
                               "--hackmate-src", os.path.join(self.tmp, "missing"))
        self.assertIn("Spec scritto in", done.stdout)
        with open(spec, "rb") as a, open(spec_it, "rb") as b:
            self.assertEqual(a.read(), b.read())
        # stderr notice of --spec without HackMate
        done = self.run_module("--root", self.root(), "--spec", spec, "--lang", "en",
                               "--hackmate-src", os.path.join(self.tmp, "missing"))
        self.assertIn("cannot be imported", done.stderr)
        self.assertIn("profile built from the low-level readings alone", done.stderr)

    def test_no_corrections_message(self):
        for code, expected in (("it", "Nessuna correzione al profilo di HackMate.\n"),
                               ("en", "No corrections to HackMate's profile.\n")):
            hwprobe.set_language(code)
            out = io.StringIO()
            cli._print_corrections([], out)
            self.assertEqual(out.getvalue(), expected)

    def test_help_and_errors(self):
        italian = self.run_module("--help")
        self.assertEqual(italian.returncode, 0)
        self.assertIn("--lang it|en", italian.stdout)
        self.assertIn("Rilevazione hardware a basso livello", italian.stdout)
        for done in (self.run_module("--help", "--lang", "en"), self.run_module("--lang=en", "-h"),
                     self.run_module("--help", lang_env="en")):
            self.assertEqual(done.returncode, 0)
            self.assertIn("Low-level hardware detection for HackMate-Live.", done.stdout)
            self.assertIn("checks before you start", done.stdout)
            for line in done.stdout.splitlines():
                self.assertEqual(italian_in(line), [], line)
        missing = os.path.join(self.tmp, "nope.json")
        self.assertIn("hwprobe: errore interno:", self.run_module("--profile", missing).stderr)
        done = self.run_module("--profile", missing, "--lang", "en")
        self.assertEqual(done.returncode, 1)
        self.assertIn("hwprobe: internal error:", done.stderr)
        bad = os.path.join(self.tmp, "bad.json")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("[1]")
        self.assertIn("not a JSON object", self.run_module("--profile", bad, lang_env="en").stderr)
        self.assertIn("non è un oggetto JSON", self.run_module("--profile", bad).stderr)

    def test_main_in_process_keeps_the_callers_language(self):
        fx.build_desktop_pentium(self.root())

        def call(*argv):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = cli.main(list(argv))
            return code, out.getvalue()

        code, out = call("--root", self.root(), "--checks", "--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("[WARNING] Booted in Legacy mode (CSM)", out)
        self.assertEqual(hwprobe.get_language(), "it")
        code, out = call("--root", self.root(), "--checks")
        self.assertIn("[ATTENZIONE] Avvio in modalità Legacy (CSM)", out)
        hwprobe.set_language("en")
        code, out = call("--root", self.root(), "--json", "--checks")          # no --lang: the current language
        self.assertEqual(json.loads(out)["lang"], "en")
        code, out = call("--root", self.root(), "--json", "--checks", "--lang", "it")
        self.assertEqual(json.loads(out)["lang"], "it")
        self.assertEqual(hwprobe.get_language(), "en")


if __name__ == "__main__":
    unittest.main()
