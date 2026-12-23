"""Test di hml-run-stambha: lo script vero, contro un finto sito dei rilasci.

Un piccolo server HTTP locale fa la parte di GitHub (rinvio all'ultima
versione, archivio, impronta) e l'archivio contiene un finto "stambha" che
annota come è stato chiamato. Non servono root, Internet né chiavette.
Esecuzione: python3 -m unittest discover -s tests
"""

import hashlib
import io
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "rootfs-overlay/usr/local/bin/hml-run-stambha"
I18N = ROOT / "rootfs-overlay/usr/local/lib/hackmate-live/i18n.sh"

FAKE_TOOL = """#!/bin/sh
if [ "$1" = --version ]; then
\t[ -e "$(dirname "$0")/broken" ] && exit 1
\techo "Stambha @VERSION@ (test)"
\texit 0
fi
echo "$*" >>"@CALLS@"
exit @EXIT@
"""


def archive(version: str, calls: Path, tool_exit: int = 0, broken: bool = False) -> bytes:
    """Un archivio fatto come quello vero: stambha-<v>-linux-x86_64/stambha."""
    folder = f"stambha-{version}-linux-x86_64"
    tool = (FAKE_TOOL.replace("@VERSION@", version).replace("@CALLS@", str(calls))
            .replace("@EXIT@", str(tool_exit))).encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        members = {f"{folder}/stambha": (tool, 0o755), f"{folder}/LICENSE": (b"GPL\n", 0o644)}
        if broken:
            members[f"{folder}/broken"] = (b"", 0o644)
        for name, (data, mode) in members.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class Releases:
    """Cosa risponde il finto sito."""

    def __init__(self):
        self.latest = "9.9.9"
        self.files = {}          # percorso -> contenuto
        self.online = True
        self.requests = []
        self.list = None         # le etichette nel feed dei rilasci; None: non risponde

    def publish(self, version: str, data: bytes, checksum: str | None = "ok", named: str = ""):
        name = f"stambha-{named or version}-linux-x86_64.tar.gz"
        base = f"/releases/download/v{version}/"
        self.files[base + name] = data
        if checksum == "ok":
            checksum = hashlib.sha256(data).hexdigest()
        if checksum is not None:
            self.files[base + name + ".sha256"] = f"{checksum}  {name}\n".encode()


def make_handler(rel: Releases):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            rel.requests.append(self.path)
            if not rel.online:
                self.send_error(503)
                return
            if self.path == "/releases.atom":
                if rel.list is None:
                    self.send_error(403)
                    return
                # come quello vero: i collegamenti nel testo delle note sono scritti con &quot;
                data = "".join(
                    f'<entry><link rel="alternate" type="text/html" href="https://github.com/x/y/releases/tag/{t}"/>'
                    '<content type="html">&lt;a href=&quot;https://github.com/x/y/releases/tag/v99.0.0-beta.1&quot;&gt;'
                    "</content></entry>" for t in rel.list).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            prefix = "/releases/latest/download/"
            if self.path.startswith(prefix):
                self.send_response(302)
                self.send_header("Location", f"/releases/download/v{rel.latest}/{self.path[len(prefix):]}")
                self.end_headers()
                return
            data = rel.files.get(self.path)
            if data is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def a_block_device() -> str:
    for name in sorted(os.listdir("/dev")):
        path = f"/dev/{name}"
        try:
            if stat.S_ISBLK(os.stat(path).st_mode):
                return path
        except OSError:
            continue
    return ""


@unittest.skipUnless(shutil.which("curl") and shutil.which("sha256sum"), "servono curl e sha256sum")
class RunStambha(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-stambha-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.run_dir = self.tmp / "run"
        self.run_dir.mkdir()
        self.dir = self.tmp / "opt-stambha"
        self.calls = self.tmp / "calls"
        self.rel = Releases()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.rel))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.conf = self.tmp / "stambha.conf"
        self.conf.write_text(
            f"STAMBHA_REPO=http://127.0.0.1:{self.server.server_address[1]}\n"
            "STAMBHA_FALLBACK_VERSION=1.2.3\n")

    def launch(self, answers: str = "2\n"):
        env = {
            "TERM": "dumb", "HML_RUN": str(self.run_dir), "HML_I18N": str(I18N),
            "HML_STAMBHA_LOG": str(self.tmp / "log"), "HML_STAMBHA_DIR": str(self.dir),
            "HML_STAMBHA_SHIM": str(self.tmp / "no-shim.so"), "HML_STAMBHA_CONF": str(self.conf),
            "no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1",
        }
        p = subprocess.run(["sh", str(SCRIPT)], input=answers, env=env, capture_output=True,
                           text=True, timeout=120)
        return p.returncode, p.stdout + p.stderr

    def tool_calls(self) -> list[str]:
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def rc_file(self) -> str:
        return (self.run_dir / "stambha-rc").read_text().strip()

    # -- quando va tutto bene ------------------------------------------------

    def test_downloads_latest_verifies_and_starts(self):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls))
        rc, out = self.launch()
        self.assertEqual(rc, 0, out)
        self.assertIn("Scarico Stambha 9.9.9", out)
        self.assertIn("Impronta SHA-256 verificata", out)
        self.assertEqual((self.dir / ".version").read_text().strip(), "9.9.9")
        self.assertEqual(self.tool_calls(), [""])        # nessuna chiavetta scelta: nessun argomento
        self.assertEqual(self.rc_file(), "0")
        self.assertFalse(Path(str(self.dir) + ".download").exists())

    def test_chosen_stick_and_online_installer_are_passed(self):
        dev = a_block_device()
        if not dev:
            self.skipTest("nessun dispositivo a blocchi in /dev")
        self.rel.publish("9.9.9", archive("9.9.9", self.calls))
        (self.run_dir / "stambha-target").write_text(dev + "\n")
        rc, out = self.launch()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tool_calls(), [f"create {dev} --installer online"])

    def test_target_that_is_not_a_device_is_ignored(self):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls))
        for bad in ("/etc/passwd", "sdb; reboot", "/dev/null", ""):
            self.calls.unlink(missing_ok=True)
            (self.run_dir / "stambha-target").write_text(bad + "\n")
            rc, out = self.launch()
            self.assertEqual(rc, 0, out)
            self.assertEqual(self.tool_calls(), [""], bad)

    def test_second_start_does_not_download_again(self):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls))
        self.launch()
        self.rel.requests.clear()
        rc, out = self.launch()
        self.assertEqual(rc, 0, out)
        self.assertIn("Stambha 9.9.9 è già pronto", out)
        self.assertFalse([r for r in self.rel.requests if r.endswith(".tar.gz")])

    def test_new_release_replaces_the_old_copy(self):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls))
        self.launch()
        self.rel.latest = "10.0.0"
        self.rel.publish("10.0.0", archive("10.0.0", self.calls))
        rc, out = self.launch()
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.dir / ".version").read_text().strip(), "10.0.0")

    # -- le beta -------------------------------------------------------------

    def _with_beta(self, *tags):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls))
        # come i rilasci veri: il file della beta porta il numero senza «-beta.3»
        self.rel.publish("9.10.0-beta.3", archive("9.10.0", self.calls), named="9.10.0")
        self.rel.list = list(tags or ("v9.10.0-beta.3", "v9.10.0-beta.2", "v9.9.9"))

    def _version(self) -> str:
        return (self.dir / ".version").read_text().strip()

    def test_beta_is_offered_and_enter_keeps_the_stable_one(self):
        self._with_beta()
        rc, out = self.launch("\n")
        self.assertEqual(rc, 0, out)
        self.assertIn("9.10.0-beta.3, beta", out)
        self.assertEqual(self._version(), "9.9.9")

    def test_chosen_beta_is_downloaded_and_verified(self):
        self._with_beta()
        rc, out = self.launch("2\n")
        self.assertEqual(rc, 0, out)
        self.assertIn("Scarico Stambha 9.10.0-beta.3", out)
        self.assertIn("Impronta SHA-256 verificata", out)
        self.assertEqual(self._version(), "9.10.0-beta.3")
        self.assertEqual(self.tool_calls(), [""])

    def test_beta_with_the_full_name_works_too(self):
        self._with_beta("v9.10.0-beta.4", "v9.9.9")
        self.rel.publish("9.10.0-beta.4", archive("9.10.0-beta.4", self.calls))
        rc, out = self.launch("2\n")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self._version(), "9.10.0-beta.4")

    def test_beta_with_a_wrong_checksum_is_refused(self):
        self._with_beta()
        self.rel.publish("9.10.0-beta.3", archive("9.10.0", self.calls), checksum="0" * 64, named="9.10.0")
        rc, out = self.launch("2\n2\n")
        self.assertEqual(rc, 97, out)
        self.assertIn("NON coincide", out)
        self.assertEqual(self.tool_calls(), [])

    def test_retry_keeps_the_choice_already_made(self):
        self._with_beta()
        self.rel.publish("9.10.0-beta.3", archive("9.10.0", self.calls, tool_exit=3), named="9.10.0")
        rc, out = self.launch("2\n1\n\n2\n")           # beta, riprova, Invio, torna alla guida
        self.assertEqual(rc, 3, out)
        self.assertEqual(self._version(), "9.10.0-beta.3")
        self.assertEqual(self.tool_calls(), ["", ""])

    def test_old_or_other_prereleases_are_not_offered(self):
        for tags in (("v9.9.9", "v9.9.9-beta.1"), ("v9.10.0-gpu-experimental", "v9.9.9"), ("v9.9.9",)):
            self._with_beta(*tags)
            rc, out = self.launch("")
            self.assertEqual(rc, 0, out)
            self.assertNotIn("versione di prova", out, tags)
            self.assertEqual(self._version(), "9.9.9")

    # -- quando qualcosa va storto -------------------------------------------

    def test_wrong_checksum_is_refused(self):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls), checksum="0" * 64)
        rc, out = self.launch("2\n")
        self.assertEqual(rc, 97, out)
        self.assertIn("NON coincide", out)
        self.assertIn("Non sono riuscito a preparare Stambha", out)
        self.assertFalse((self.dir / "stambha").exists())
        self.assertEqual(self.tool_calls(), [])
        self.assertEqual(self.rc_file(), "97")

    def test_missing_checksum_asks_and_defaults_to_no(self):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls), checksum=None)
        rc, out = self.launch("\n2\n")
        self.assertEqual(rc, 97, out)
        self.assertIn("non posso verificarlo", out)
        self.assertEqual(self.tool_calls(), [])
        # Con un sì esplicito lo usa.
        rc, out = self.launch("s\n")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tool_calls(), [""])

    def test_no_network_and_nothing_downloaded(self):
        self.rel.online = False
        rc, out = self.launch("2\n")
        self.assertEqual(rc, 97, out)
        self.assertIn("provo con la 1.2.3", out)          # la versione di riserva
        self.assertIn("Download non riuscito", out)
        self.assertEqual(self.tool_calls(), [])

    def test_no_network_uses_the_copy_already_downloaded(self):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls))
        self.launch()
        self.calls.unlink()
        self.rel.online = False
        rc, out = self.launch()
        self.assertEqual(rc, 0, out)
        self.assertIn("uso Stambha 9.9.9, già scaricato", out)
        self.assertEqual(self.tool_calls(), [""])

    def test_tool_that_does_not_start_is_reported(self):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls, broken=True))
        rc, out = self.launch("2\n")
        self.assertEqual(rc, 97, out)
        self.assertIn("non parte su HackMate-Live", out)
        self.assertFalse((self.dir / ".version").exists())
        self.assertEqual(self.tool_calls(), [])

    def test_tool_exit_code_is_reported_and_retry_works(self):
        self.rel.publish("9.9.9", archive("9.9.9", self.calls, tool_exit=3))
        rc, out = self.launch("1\n2\n")                   # riprova una volta, poi torna alla guida
        self.assertEqual(rc, 3, out)
        self.assertIn("codice 3", out)
        self.assertEqual(self.tool_calls(), ["", ""])
        self.assertEqual(self.rc_file(), "3")

    def test_archive_without_the_tool_is_refused(self):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            info = tarfile.TarInfo("altro/file")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
        self.rel.publish("9.9.9", buf.getvalue())
        rc, out = self.launch("2\n")
        self.assertEqual(rc, 97, out)
        self.assertIn("non contiene lo strumento atteso", out)


if __name__ == "__main__":
    unittest.main()
