"""The password for macOS 27 on the disk just written (anathema/accesso-macos.py and «scrivi»), with a stand-in for apfs-edit."""
import hashlib
import importlib.util
import io
import json
import os
import re
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "rootfs-overlay/usr/local/lib/hackmate-live"
SCRIPT = LIB / "anathema/accesso-macos.py"
spec = importlib.util.spec_from_file_location("accesso_macos", SCRIPT)
am = importlib.util.module_from_spec(spec)
spec.loader.exec_module(am)
sys.path.insert(0, str(LIB))
os.environ.setdefault("HML_RUN", tempfile.mkdtemp(prefix="hml-test-"))      # as the other tests: hmlsys reads it once
import hmlanathema as hana  # noqa: E402
hana._accanto().BLOCCO = False       # qui si prova il resto; il blocco è in test_accanto.py

GIRI = 45454        # gen_credentials.py of Anathema
BASE = hana.LOGIN_BASE.encode()

# anathema-media: the volume is a folder; owner and mode in meta.json; guasti: what goes wrong, in order
FINTO = r'''
import json, os, shutil, sys
qui = os.path.dirname(os.path.abspath(__file__)); vol = os.path.join(qui, "vol")
a = sys.argv[1:]
open(os.path.join(qui, "chiamate"), "a", encoding="utf-8").write(json.dumps(a) + "\n")
if len(a) == 2:
    print('container: transaction 7'); print('  volume "M27" role - ' + ("editable" if a[1].endswith("@p2") else "no")); sys.exit()
op, p = a[4], a[5]
f = os.path.join(vol, p.lstrip("/"))
guasti = os.path.join(qui, "guasti")
coda = open(guasti).read().split() if os.path.exists(guasti) else []
def guasto(op):
    if coda and coda[0].startswith(op):
        g = coda.pop(0); open(guasti, "w").write(" ".join(coda)); return g
if not os.path.exists(f):
    sys.exit("Error: %s: not found" % p)
if op == "ls":
    for n in sorted(os.listdir(f)): print("d %10d %s" % (20, n))
elif op == "stat":
    m = json.load(open(os.path.join(qui, "meta.json")))
    print("%s: inode 9 parent 8 private 9 mode %s uid %d gid %d nlink 1 flags 0x0" % (p, m["mode"], m["uid"], m["gid"]))
elif op == "get":
    if guasto("get"): sys.exit("Error: reading")
    shutil.copy(f, a[a.index("--out") + 1])
elif op == "put":
    assert "--mode" not in a and "--owner" not in a
    da = a[a.index("--from") + 1]
    if os.name == "posix": assert os.stat(da).st_mode & 0o777 == 0o600
    g = guasto("put")
    if g == "put-rovina": open(f, "wb").write(b"rovinato"); sys.exit("Error: injected")
    if g == "put-niente": sys.exit("Error: injected")
    if g == "put-altro": open(f, "wb").write(b"altro"); sys.exit()
    shutil.copyfile(da, f)
'''


class Disco(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-acc-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "am.py").write_text(FINTO, encoding="utf-8")
        (self.tmp / "meta.json").write_text(json.dumps({"mode": "100600", "uid": 0, "gid": 0}))
        self.vol = self.tmp / "vol"
        for d in ("Users/anathema/Library", "private/etc", "private/var/db/dslocal/nodes/Default/users"):
            (self.vol / d).mkdir(parents=True)
        self.file = self.vol / "private/var/db/dslocal/nodes/Default/users/anathema.plist"
        sale = b"\x05" * 32
        blob = plistlib.dumps({"SALTED-SHA512-PBKDF2": {
            "entropy": hashlib.pbkdf2_hmac("sha512", b"CasualeDellaCopia", sale, GIRI, dklen=128), "iterations": GIRI,
            "salt": sale}}, fmt=plistlib.FMT_BINARY)
        self.record = {"ShadowHashData": [blob], "accountPolicyData": [b"<plist/>"],
                       "authentication_authority": [";ShadowHash;HASHLIST:<SALTED-SHA512-PBKDF2>"],
                       "generateduid": ["U-U"], "gid": ["20"], "home": ["/Users/anathema"], "name": ["anathema"],
                       "passwd": ["********"], "realname": ["anathema"], "shell": ["/bin/zsh"], "uid": ["501"]}
        self.file.write_bytes(plistlib.dumps(self.record, fmt=plistlib.FMT_BINARY))
        self.prima = self.file.read_bytes()
        self.passa = self.tmp / "passa"
        self.passa.mkdir()

    def cambia(self, parola=BASE, guasti=""):
        (self.tmp / "guasti").write_text(guasti)
        v = am.Volume("x", "disco@p2", self.passa)
        v.base = [sys.executable, "-I", str(self.tmp / "am.py"), "apfs-edit", "disco@p2", "--volume", "M27"]
        out = io.StringIO()
        with redirect_stdout(out):
            rc = am.cambia(v, "anathema", parola, b"CasualeDellaCopia")
        self.assertEqual(list(self.passa.iterdir()), [], "the record does not stay behind")
        calls = (self.tmp / "chiamate").read_text(encoding="utf-8")
        self.assertNotIn(parola.decode(), out.getvalue() + calls)
        return rc, out.getvalue()


class Record(Disco):
    def test_new_password_same_format_new_salt(self):
        sali = set()
        for _ in range(2):
            self.file.write_bytes(self.prima)
            rc, out = self.cambia()
            self.assertEqual(rc, 0, out)
            now = plistlib.loads(self.file.read_bytes())
            self.assertTrue(self.file.read_bytes().startswith(b"bplist00"))
            self.assertEqual({k: v for k, v in now.items() if k != "ShadowHashData"},
                             {k: v for k, v in self.record.items() if k != "ShadowHashData"})
            d = plistlib.loads(now["ShadowHashData"][0])["SALTED-SHA512-PBKDF2"]
            self.assertEqual((d["iterations"], len(d["entropy"]), len(d["salt"])), (GIRI, 128, 32), "as Anathema makes it")
            self.assertEqual(d["entropy"], hashlib.pbkdf2_hmac("sha512", BASE, d["salt"], GIRI, dklen=128))
            self.assertFalse(am.apre(now, b"CasualeDellaCopia"))
            sali.add(d["salt"])
        self.assertEqual(len(sali), 2)

    def test_if_it_fails_the_copy_s_password_stays(self):
        for guasti in ("put-niente", "put-rovina", "put-altro", "get"):
            with self.subTest(guasti):
                self.file.write_bytes(self.prima)
                rc, out = self.cambia(guasti=guasti)
                self.assertEqual(rc, 3, out)
                self.assertEqual(self.file.read_bytes(), self.prima)
        rc, out = self.cambia(guasti="put-rovina put-niente")
        self.assertEqual(rc, 2, "neither of the two")
        self.assertIn("non si sa quale vale", out)

    def test_any_surprise_is_decided_by_what_is_on_the_disk(self):
        from xml.parsers.expat import ExpatError
        real = am.plistlib.loads
        for when, rc_wanted in ((3, 3), (5, 3)):        # the parser gives up while reading back; the old record is put back
            self.file.write_bytes(self.prima)
            count = []

            def loads(data, *a, **k):
                count.append(1)
                if len(count) == when:
                    raise ExpatError("broken")
                return real(data, *a, **k)
            am.plistlib.loads = loads
            try:
                rc, out = self.cambia()
            finally:
                am.plistlib.loads = real
            self.assertIn(rc, (0, rc_wanted), out)
            self.assertEqual(am.apre(real(self.file.read_bytes()), BASE if rc == 0 else b"CasualeDellaCopia"), True)
        v = am.Volume("x", "disco@p2", self.passa)
        v.base = [sys.executable, "-I", str(self.tmp / "am.py"), "apfs-edit", "disco@p2", "--volume", "M27"]
        with redirect_stdout(io.StringIO()):
            self.file.write_bytes(self.prima)
            self.assertEqual(am.quale(v, "anathema", BASE, b"CasualeDellaCopia"), 3)
            self.assertEqual(am.quale(v, "anathema", BASE, b""), 2, "the copy's is unknown")
            self.file.write_bytes(plistlib.dumps(am.con_password(self.record, BASE), fmt=plistlib.FMT_BINARY))
            self.assertEqual(am.quale(v, "anathema", BASE, b"CasualeDellaCopia"), 0)
            self.file.write_bytes(b"rovinato")
            self.assertEqual(am.quale(v, "anathema", BASE, b"CasualeDellaCopia"), 2)

    def test_wrong_permissions_afterwards_are_a_failure(self):
        real = am.Volume.permessi
        seen = iter(["100600 0 0", "100644 0 0", "100600 0 0"])
        am.Volume.permessi = lambda *_a: next(seen)
        self.addCleanup(setattr, am.Volume, "permessi", real)
        self.assertEqual(self.cambia()[0], 3)
        self.assertEqual(self.file.read_bytes(), self.prima)

    def test_not_after_the_first_login_nor_with_autologin(self):
        keys = self.vol / "Users/anathema/Library/Keychains"
        keys.mkdir()
        self.assertEqual(self.cambia()[0], 0, "an empty folder is not a keychain")
        self.file.write_bytes(self.prima)
        (keys / "login.keychain-db").write_text("x")
        rc, out = self.cambia()
        self.assertEqual((rc, self.file.read_bytes()), (3, self.prima))
        self.assertIn("portachiavi", out)
        shutil.rmtree(keys)
        (self.vol / "private/etc/kcpassword").write_text("x")
        self.assertEqual(self.cambia()[0], 3)
        self.assertEqual(self.file.read_bytes(), self.prima)

    def test_unknown_records_are_left_alone(self):
        for change in ({"name": ["altro"]}, {"ShadowHashData": []}, {"ShadowHashData": [b"x"]},
                       {"ShadowHashData": [plistlib.dumps({"SRP-RFC5054": {}}, fmt=plistlib.FMT_BINARY)]}):
            data = plistlib.dumps(dict(self.record, **change), fmt=plistlib.FMT_BINARY)
            self.file.write_bytes(data)
            self.assertEqual(self.cambia()[0], 3, change)
            self.assertEqual(self.file.read_bytes(), data)

    def test_the_rule_is_the_guide_s(self):
        for p in ("Hackmate2026!", "a" * 8, "a" * 64, "con spazi in mezzo", "~`|\\\"'$x{}"):
            self.assertEqual((hana.login_error(p), am.valida(p.encode())), ("", True), p)
        for p in ("", "corta77", "a" * 65, " spazioprima", "spaziodopo ", "perché no", "tab\tdentro", "a capo\ndentro"):
            self.assertTrue(hana.login_error(p), p)
            self.assertFalse(am.valida(p.encode()), p)

    def test_keys_that_move(self):
        self.assertEqual(hana.login_moving_keys(hana.LOGIN_BASE), "")
        self.assertEqual(hana.login_moving_keys("Prova-2026_@"), "-@_")


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs Linux")
class Scrivi(Disco):
    """accesso_disco of costruisci-in-alpine.sh."""

    def test_from_the_shell(self):
        tool = self.tmp / "w/metal/anathema-media"
        tool.parent.mkdir(parents=True)
        tool.write_text(f'#!/bin/sh\nexec {sys.executable} -I {self.tmp / "am.py"} "$@"\n')
        tool.chmod(0o755)
        (self.tmp / "w/m27/credentials").mkdir(parents=True)
        (self.tmp / "w/m27/credentials/user").write_text("anathema\n")
        text = (LIB / "anathema/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        body = "".join(text[text.index(f"\n{n}() {{") + 1:text.index("\n}\n", text.index(f"\n{n}() {{")) + 3]
                       for n in ("volume_m27", "accesso_disco"))
        prog = self.tmp / "hml/prova.sh"
        prog.parent.mkdir()
        (self.tmp / "w/m27/credentials/password").write_text("CasualeDellaCopia\n")
        shutil.copy(SCRIPT, prog.parent)
        prog.write_text("set -euo pipefail\nW=$1 SRC=/non/c-e\n" + body +
                        "IFS= read -r ACCESSO\naccesso_disco disco\n", encoding="utf-8")
        out = subprocess.run(["bash", str(prog), str(self.tmp / "w")], input='Pro"va $x \\2026\n', capture_output=True,
                             text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue(am.apre(plistlib.loads(self.file.read_bytes()), b'Pro"va $x \\2026'), "not touched by the shell")
        self.assertNotIn("2026", out.stdout + out.stderr + (self.tmp / "chiamate").read_text())
        self.assertEqual(sorted(p.name for p in (self.tmp / "w").iterdir()), ["m27", "metal"])

    def test_a_program_that_dies_is_followed_by_a_look_at_the_disk(self):
        text = (LIB / "anathema/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        body = text[text.index("\naccesso_disco() {") + 1:text.index("\n}\n", text.index("\naccesso_disco() {")) + 3]
        (self.tmp / "w/m27/credentials").mkdir(parents=True)
        (self.tmp / "w/m27/credentials/user").write_text("anathema\n")
        prog = self.tmp / "accesso.sh"
        for first, then, wanted in ((0, 9, 0), (3, 9, 1), (1, 0, 0), (1, 3, 1), (137, 3, 1), (137, 2, 2), (2, 1, 2)):
            prog.write_text("set -euo pipefail\nW=$1 ACCESSO=x\nvolume_m27() { am=a dove=b; }\n"
                            f"python3() {{ [ \"$3\" = cambia ] && return {first}; return {then}; }}\n{body}"
                            "r=0; accesso_disco d || r=$?; echo $r\n", encoding="utf-8")
            out = subprocess.run(["bash", str(prog), str(self.tmp / "w")], capture_output=True, text=True)
            self.assertEqual(out.stdout.split(), [str(wanted)], (first, then, out.stderr))

    def test_when_it_stays_the_copy_s_nobody_says_base(self):
        """The step of «scrivi», with accesso_disco that does not manage: the additions must not call it the public one."""
        text = (LIB / "anathema/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        step = text[text.index("\taccesso=copia\n"):text.index("\t# le aggiunte della live")]
        conf = self.tmp / "hml/nel-disco/assistenza/radice/usr/local/hackmate/assistenza.conf"
        conf.parent.mkdir(parents=True)
        # not known: it may be the copy's, which nobody can try from macOS
        for esito, kind, file in ((0, "base", "base"), (1, "copia", "copia"), (2, "incerta-base", "copia")):
            conf.write_text("HML_ASSIST_URL='https://e.it/'\nHML_ACCESSO='base'\n")
            prog = self.tmp / "hml/passo.sh"
            prog.write_text(f"set -euo pipefail\npasso() {{ return {esito}; }}\nDEV=x ACCESSO=p HML_ACCESSO=base "
                            f"HML_MACOS_LINGUA=no HML_MACOS_TASTIERA=no\n{step}"
                            'echo "$accesso"\n', encoding="utf-8")
            out = subprocess.run(["bash", str(prog)], capture_output=True, text=True)
            self.assertEqual(out.stdout.split(), [kind], out.stderr)
            self.assertEqual(conf.read_text(), f"HML_ASSIST_URL='https://e.it/'\nHML_ACCESSO='{file}'\n")


class RigaDiComando(unittest.TestCase):
    """The password reaches the program only on stdin, from the shell's own printf: never an argument of a program."""

    @staticmethod
    def solo_da_stdin(text: str) -> bool:
        code = "\n".join(line.split("  # ")[0] for line in text.splitlines() if not line.lstrip().startswith("#"))
        uses = [line.strip() for line in code.splitlines() if re.search(r"\$\{?!?ACCESSO\b", line)]
        return ("ACCESSO=; export -n ACCESSO" in code and len(uses) == 1 and uses[0].startswith("printf '%s' \"$ACCESSO\" | python3 ")
                and len(re.findall(r"\$\{?!?ACCESSO\b", uses[0])) == 1
                and not re.search(r"^\s*(function\s+)?printf\s*\(\)|alias printf|export\s+(-[^n]\S*\s+)?ACCESSO|enable -n", code, re.M))

    def test_scrivi_never_passes_it_on_the_command_line(self):
        text = (LIB / "anathema/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        self.assertTrue(self.solo_da_stdin(text))
        line = next(x for x in text.splitlines() if x.strip().startswith("printf '%s' \"$ACCESSO\""))
        for wrong in (line.replace(" || r=$?", ' "$ACCESSO" || r=$?'),                       # also as an argument
                      line.replace(" || r=$?", ' "${ACCESSO}" || r=$?'),
                      line.replace("printf '%s' \"$ACCESSO\" | python3", 'python3').replace(" || r=$?", ' "$ACCESSO" || r=$?'),
                      line.replace("printf", "/usr/bin/printf"), line.replace("printf", "env printf"),   # a program, not the shell's
                      line + '\n\tlogger "$ACCESSO"', "\texport ACCESSO\n" + line, "printf() { /usr/bin/printf \"$@\"; }\n" + line):
            self.assertNotEqual(wrong, line)
            self.assertFalse(self.solo_da_stdin(text.replace(line, wrong)), wrong)


if __name__ == "__main__":
    unittest.main()
