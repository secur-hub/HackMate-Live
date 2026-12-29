"""Fuori dal macOS simulato: portalino finto con HTTPS, console finta, e chi è davanti al Mac (mouse e tastiera dal monitor di
QEMU, leggendo le parole sullo schermo). Nessuna immagine resta.   ospite.py SERIALE QMP CARTELLA_CERTIFICATO RISPONDE.py"""
import csv
import importlib.util
import io
import os
import re
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

from PIL import Image

RADICE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RADICE / "tests"))
import portalino_finto  # noqa: E402

seriale, qmp, cert, risponde = sys.argv[1:]
os.environ["SSL_CERT_FILE"] = cert + "/ca.pem"
from console_finta import Console  # noqa: E402

spec = importlib.util.spec_from_file_location("risponde", risponde)
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
FOTO = "/work/ocr.ppm"


def d(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def righe() -> str:
    return re.sub(r"[^\x20-\x7e\n]", "", Path(seriale).read_text(encoding="utf-8", errors="replace"))


def seriale_dice(che: str, secondi: float) -> re.Match:
    scade = time.time() + secondi
    while time.time() < scade:
        m = re.search(che, righe())
        if m:
            return m
        if "HMLASSIST CHIUSO" in righe():
            break
        time.sleep(1)
    raise SystemExit(f"::error::non detto dalla macchina: {che}")


def leggi(ppm: str):
    """Come risponde.leggi, ma veloce: con lo sfondo a colori a 5760 punti tesseract ci metteva minuti."""
    with Image.open(ppm) as im:
        w, h = im.size
        im.convert("L").resize((w * 2, h * 2), Image.Resampling.BICUBIC).save(FOTO + ".pgm")
    try:
        t = subprocess.run(["tesseract", FOTO + ".pgm", "-", "-l", "eng+ita", "--psm", "11", "tsv"], capture_output=True, timeout=120,
                           env=dict(os.environ, OMP_THREAD_LIMIT="1")).stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        d("lettura dello schermo troppo lenta")
        t = ""
    finally:
        Path(FOTO + ".pgm").unlink(missing_ok=True)
    return w, h, [(r["text"].strip(), (r["block_num"], r["par_num"], r["line_num"]), (int(r["left"]) + int(r["width"]) / 2) / 2,
                   (int(r["top"]) + int(r["height"]) / 2) / 2)
                  for r in csv.DictReader(io.StringIO(t), delimiter="\t", quoting=csv.QUOTE_NONE) if (r["text"] or "").strip() and float(r["conf"]) > 40]


def schermo():
    R.fai(qmp, ("screendump", {"filename": FOTO}), ("aspetta", 1))
    try:
        return leggi(FOTO)
    finally:
        Path(FOTO).unlink(missing_ok=True)


def parole(p) -> str:
    per_riga = {}
    for t, riga, _x, _y in p:
        per_riga.setdefault(riga, []).append(t)
    return "\n".join(" ".join(r) for r in per_riga.values())


def clicca(che: str, secondi: float = 120, volte: int = 1, su: int = 0) -> bool:
    """Preme la parola più in basso che corrisponde (i pulsanti stanno sotto le spiegazioni)."""
    scade = time.time() + secondi
    while time.time() < scade:
        w, h, p = schermo()
        buone = sorted((y, x, t) for t, _r, x, y in p if re.fullmatch(che, t))
        if buone:
            y, x, t = buone[-1]
            d(f"premo «{t}» a {x:.0f},{y - su:.0f}")
            R.fai(qmp, *R.clic(x, y - su, w, h, volte))
            return True
        time.sleep(3)
    d(f"NON TROVO {che}; letto:\n" + parole(schermo()[2])[:1500])
    return False


def visto(che: str, secondi: float = 60) -> bool:
    scade = time.time() + secondi
    while time.time() < scade:
        t = parole(schermo()[2])
        if re.search(che, t):
            d(f"letto {che} in:\n" + "\n".join("    " + r for r in t.splitlines() if len(r) > 12)[:1200])
            return True
        time.sleep(3)
    d(f"non letto {che}; sullo schermo:\n{t[:1500]}")
    return False


def esito(nome: str, bene) -> None:
    d(f"ESITO {nome} {'SI' if bene else 'NO'}")


def breve(m: dict, n: int = 500) -> str:
    return f"[{m['livello']}] {m['testo']} | {m.get('dettagli', '')[:n]!r}"


server = portalino_finto.crea(8443)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(cert + "/server.pem", cert + "/server.key")
server.socket = ctx.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
URL = "https://127.0.0.1:8443/"


def motore() -> None:
    codice = seriale_dice(r"CODICE-A ([2-9A-Z-]{19})", 7200).group(1)
    c = Console(URL, codice)
    c.entra("Prova A")
    m = c.aspetta(lambda m: m.get("stato") == "collegato")
    esito("motore-collegato", True)
    c.manda(t="comando", id="prima", testo="id")
    m = c.esito("prima")
    esito("comando-prima-di-ACCETTO-rifiutato", m["livello"] == "errore" and not m.get("dettagli"))
    for passo, _nome in [p for p in m_controlli(c) if p[0] != "rapporto-mac"]:
        t0 = time.time()
        c.manda(t="esegui", id="k-" + passo, passo=passo)
        m = c.esito("k-" + passo, 400)
        d(f"controllo {passo} in {time.time() - t0:.0f} s: {breve(m, 160)}")
        esito(f"controllo-{passo}", m.get("dettagli") or passo == "metal")
    esito("rapporto-arrivato", c.aspetta(lambda m: m["t"] == "file", 400))
    c.manda(t="esegui", id="cc", passo="comandi")
    c.aspetta(lambda m: m.get("stato") == "comandi" and m["attivo"] is True, 60)
    c.manda(t="comando", id="id", testo="id -u; sw_vers -buildVersion; sleep 300 &")
    d(breve(c.esito("id")))
    c.manda(t="comando", id="rm", testo="rm -rf /Users/Shared/HackMate")
    esito("pericoloso-chiede", c.esito("rm")["testo"] in ("Refused on the computer", "Rifiutato sul computer"))
    c.manda(t="fine-comandi")
    c.aspetta(lambda m: m.get("stato") == "comandi" and m["attivo"] is False, 60)
    esito("motore-console", True)
    c.manda(t="fine")


def m_controlli(c) -> list:
    return next(m for m in c.visti if m.get("stato") == "collegato")["controlli"]


def finestra() -> None:
    seriale_dice("HMLASSIST ATTACCA", 7200)
    R.fai(qmp, ("blockdev-add", {"node-name": "calda", "driver": "raw", "file": {"driver": "file", "filename": "/work/calda.raw"}}),
          ("device_add", {"driver": "usb-storage", "id": "calda0", "bus": "xhci.0", "port": "5", "drive": "calda", "removable": True}))
    d("chiavetta FAT32 inserita a macchina accesa")
    seriale_dice("HMLASSIST FINDER", 900)
    for su in (45, 0, 60, 45, 0):
        if re.search("ESITO doppio-clic", righe()):
            break
        clicca(r"(?i)hackmate|assistenza", 40, 2, su)
        time.sleep(20)
    seriale_dice("FINESTRA pronta", 1200)
    esito("finestra-letta", visto(r"Assistance is off|Assistenza spenta", 90))
    clicca("Connect|Collega")
    codice = seriale_dice(r"CODICE-B ([2-9A-Z-]{19})", 90).group(1)
    esito("codice-sullo-schermo", visto(codice[:4], 60))
    c = Console(URL, codice)
    c.entra("Prova B")
    clicca("Let|entrare")
    c.aspetta(lambda m: m.get("stato") == "collegato", 90)
    esito("fatto-entrare-col-mouse", True)
    c.manda(t="comando", id="prima", testo="id")
    esito("finestra-comando-prima-rifiutato", c.esito("prima")["livello"] == "errore")
    c.aspetta(lambda m: m["t"] == "file", 400)
    c.manda(t="esegui", id="c0", passo="comandi")
    m = c.esito("c0")
    d(breve(m))
    esito("password-pubblica-non-si-accende", m["livello"] == "errore" and "ubblic" in m["testo"].replace("public", "pubblic"))
    esito("password-pubblica-spiegata-nella-finestra", visto(r"(?i)stays off|resta spento", 25))
    seriale_dice("PASSWORD cambiata", 200)
    c.manda(t="esegui", id="cc", passo="comandi")
    visto("ACCEPT|ACCETTO", 60)
    R.fai(qmp, *R.scrivi("accept" if visto("ACCEPT", 5) else "accetto")[:-2])
    clicca("Accept|Accetta")
    c.aspetta(lambda m: m.get("stato") == "comandi" and m["attivo"] is True, 90)
    esito("accettato-con-la-parola", True)
    time.sleep(25)
    c.manda(t="comando", id="e", testo="echo buongiorno; uname -m")
    d(breve(c.esito("e")))
    esito("resta-acceso-se-visibile", c.esito("e")["livello"] == "ok")
    esito("comando-sullo-schermo", visto("buongiorno", 40))
    c.manda(t="comando", id="si", testo="touch /Users/Shared/hml-accettato")
    esito("comando-da-approvare-sullo-schermo", visto("hml-accettato", 60))
    clicca("Accept|Accetta")
    esito("comando-approvato-col-mouse", c.aspetta(lambda m: m["t"] == "esito" and m["id"] == "si" and m["livello"] in ("ok", "errore"), 90)["livello"] == "ok")
    c.manda(t="comando", id="su", testo="sudo id")
    time.sleep(12)
    esito("password-chiesta-da-macOS", visto(r"(?i)password", 60))
    c.manda(t="ferma-comando")
    d(breve(c.esito("su")))
    c.manda(t="comando", id="ferma", testo="sleep 444")
    visto("(?i)stop the command|ferma il comando", 40)
    clicca("command|comando")                               # l'ultima in basso: il pulsante «Stop the command», non «Stop everything»
    m = c.aspetta(lambda m: m["t"] == "esito" and m["id"] == "ferma" and m["livello"] in ("ok", "errore"), 90)
    d(breve(m))
    esito("comando-fermato-col-pulsante", re.search("Stopped|Fermato", m["testo"]))
    c.manda(t="comando", id="cade", testo="sleep 555")
    m = c.aspetta(lambda m: m.get("stato") == "fine", 90)
    esito("console-avvisata-della-caduta", m)
    for n in range(1, 5):                                   # la schermata di accesso, con la tastiera americana
        try:
            parola = seriale_dice(rf"HMLASSIST ACCEDI {n} (\S+)", 400 if n == 1 else 150).group(1)
        except SystemExit:
            break
        time.sleep(15)
        d(f"schermata di accesso, prova {n}:\n" + parole(schermo()[2])[:300])
        for k in parola:
            R.fai(qmp, *R.tasti(*(("shift", "1") if k == "!" else ("shift", k.lower()) if k.isupper() else (k,))), ("aspetta", .15))
        R.fai(qmp, *R.tasti("ret"))


seriale_dice(r"HMLASSIST (?:passo rapporto|solo la finestra)", 7200)
for prova in (finestra,) if "HMLASSIST solo la finestra" in righe() else (motore, finestra):
    def corri(prova=prova):
        try:
            prova()
        except (Exception, SystemExit) as errore:           # si va avanti con la prova dopo: la macchina non aspetta
            d(f"ESITO {prova.__name__}-fino-in-fondo NO: {str(errore)[:1500]}")
        else:
            esito(prova.__name__ + "-fino-in-fondo", True)
    filo = threading.Thread(target=corri, daemon=True)
    filo.start()
    while filo.is_alive() and "HMLASSIST CHIUSO" not in righe():
        filo.join(5)
d("fine delle prove")
