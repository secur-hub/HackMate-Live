"""Installatore grafico (tools/installatore-grafico): controlli dei file e, se c'è Playwright, il giro completo con i
dati finti (nessun errore nella console, si arriva al passo Fine)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parent.parent / "tools" / "installatore-grafico"
WEB = BASE / "web"


def test_nessuna_risorsa_da_internet():
    for f in WEB.glob("*.*"):
        if f.suffix in (".html", ".css", ".js"):
            testo = f.read_text(encoding="utf-8")
            assert not re.search(r"(src|href|url)\s*[=(]\s*[\"']?(https?:)?//", testo), f.name


def test_file_citati_esistono():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for nome in re.findall(r'(?:src|href)="([^"]+)"', html):
        assert (WEB / nome).is_file(), nome
    css = (WEB / "stile.css").read_text(encoding="utf-8")
    for nome in re.findall(r'url\("([^"]+)"\)', css):
        assert (WEB / nome).is_file(), nome
    assert (WEB / "caratteri" / "OFL.txt").is_file()


def test_testi_nelle_due_lingue():
    testo = (WEB / "testi.js").read_text(encoding="utf-8")
    it = testo.split("\n  it: {", 1)[1].split("\n  en: {", 1)[0]
    en = testo.split("\n  en: {", 1)[1].split("\n};", 1)[0]
    chiavi = lambda s: set(re.findall(r"^\s{4}(\w+):", s, re.M))
    assert chiavi(it) == chiavi(en)
    usate = set(re.findall(r'\bt\("(\w+)"(?!\s*\+)', (WEB / "app.js").read_text(encoding="utf-8")))
    assert usate <= chiavi(it), usate - chiavi(it)


def test_giro_completo_con_i_dati_finti():
    node = shutil.which("node")
    if not node:
        pytest.skip("node non c'è")
    if subprocess.run([node, "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("Playwright non c'è")
    r = subprocess.run([node, str(BASE / "schermate.js"), "--prova"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
