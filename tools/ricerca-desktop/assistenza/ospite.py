"""Fuori dal macOS simulato: portalino finto con HTTPS, console finta, e chi è davanti al Mac (mouse e tastiera dal monitor di
QEMU, leggendo le parole sullo schermo). Nessuna immagine resta.   ospite.py SERIALE QMP CARTELLA_CERTIFICATO RISPONDE.py"""
import csv
import importlib.util
import io
import itertools
import os
import re
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

from PIL import Image, ImageChops

RADICE = Path(__file__).resolve().parents[3]
MOTORE = next((RADICE / "rootfs-overlay").rglob("motore.pl"))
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


GRANDEZZE = itertools.cycle((2, 2.5))                       # lo stesso errore di lettura non si ripete uguale a ogni tentativo


def leggi(ppm: str):
    """Come risponde.leggi, ma veloce: con lo sfondo a colori a 5760 punti tesseract ci metteva minuti."""
    volte = next(GRANDEZZE)
    with Image.open(ppm) as im:
        w, h = im.size
        im.convert("L").resize((int(w * volte), int(h * volte)), Image.Resampling.BICUBIC).save(FOTO + ".pgm")
    try:
        t = subprocess.run(["tesseract", FOTO + ".pgm", "-", "-l", "eng+ita", "--psm", "11", "tsv"], capture_output=True, timeout=120,
                           env=dict(os.environ, OMP_THREAD_LIMIT="1")).stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        d("lettura dello schermo troppo lenta")
        t = ""
    finally:
        Path(FOTO + ".pgm").unlink(missing_ok=True)
    return w, h, [(r["text"].strip(), (r["block_num"], r["par_num"], r["line_num"]), (int(r["left"]) + int(r["width"]) / 2) / volte,
                   (int(r["top"]) + int(r["height"]) / 2) / volte)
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


# Di ogni schermata bastano una o l'altra di queste frasi: una parola letta male non decide più da sola
FRASI = {
    "spenta": r"Assistance is off|Assistenza spenta|Nobody can see this Mac|Nessuno pu. vedere|Without a mouse|Senza mouse",
    "chiede di entrare": r"(?i)let them in|fai entrare|wants to connect|vuole collegarsi|Someone asks to enter|Qualcuno chiede",
    "password pubblica": r"(?i)stays off|resta spento|suggested by the HackMate|proposta dalla guida|report work anyway|funzionano lo stesso",
    "chiede il controllo": r"(?i)handing over the keys|dargli le chiavi|to accept, type|per accettare scrivi|accept only if|accetta solo se",
    "comando eseguito": r"(?i)buongiorno|uname -m",
    "comando da approvare": r"(?i)hml.accettat|touch /Users|wants to run this|vuole eseguire questo",
    "ferma": r"(?i)stop the command|ferma il comando|\$ sleep 444",
}
ICONA = None                                                # dove si è premuto l'ultima volta sull'icona


def clicca(che: str, secondi: float = 120, volte: int = 1, su: int = 0) -> bool:
    """Preme la parola più in basso che corrisponde (i pulsanti stanno sotto le spiegazioni)."""
    global ICONA
    scade = time.time() + secondi
    while time.time() < scade:
        w, h, p = schermo()
        buone = sorted((y, x, t) for t, _r, x, y in p if re.fullmatch(che, t))
        if buone:
            y, x, t = buone[-1]
            d(f"premo «{t}» a {x:.0f},{y - su:.0f}")
            R.fai(qmp, *R.clic(x, y - su, w, h, volte))
            ICONA = (x, y - su)
            return True
        time.sleep(3)
    d(f"NON TROVO {che}; letto:\n" + parole(schermo()[2])[:1500])
    return False


def visto(che: str, secondi: float = 60) -> bool:
    che = FRASI.get(che, che)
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


def grigio():
    R.fai(qmp, ("screendump", {"filename": FOTO}), ("aspetta", 1))
    try:
        with Image.open(FOTO) as im:
            return im.convert("L")
    finally:
        Path(FOTO).unlink(missing_ok=True)


def pulsante(che: str, p) -> tuple:
    """(x, y, parola) del pulsante, o niente. «Accetta» è anche nel testo della domanda: quello vero è sulla riga di «Rifiuta», e se
    lì non si legge sta 108 punti prima (le misure sono quelle viste con l'accessibilità sui Mac). Anche «Fai entrare» è lì accanto:
    una volta è stato letto «Lit them in» (run 52535739743). Se il clic ha preso lo dice la console, non la parola letta."""
    buone = sorted((y, x, t) for t, _r, x, y in p if re.fullmatch(che, t))
    no = sorted((y, x) for t, _r, x, y in p if re.fullmatch("Refuse|Rifiuta", t))
    if "Let" in che:                                        # in italiano «entrare» è anche nel titolo, «Qualcuno chiede di entrare» (52566877379)
        titolo = {r for t, r, _x, _y in p if re.fullmatch("(?i)chiede|asks", t)}
        buone = sorted((y, x, t) for t, r, x, y in p if re.fullmatch(che, t) and r not in titolo)
    if "Let" in che and not buone and no:
        buone = sorted((y, x, t) for t, _r, x, y in p if abs(y - no[-1][0]) < 12 and no[-1][1] - 180 < x < no[-1][1] - 40)
    if "Accept" in che:
        parola = sorted((y, x) for t, _r, x, y in p if re.fullmatch("(ACCEPT|ACCETTO)\\W*", t))
        if not no and parola:                               # sotto quella riga: 8 di spazio, il campo da 24, altri 8 e il pulsante da 32
            return 345, parola[-1][0] + 64, "sotto la parola da scrivere"
        if not no:
            return ()
        y, x = no[-1]
        buone = [b for b in buone if abs(b[0] - y) < 12 and b[1] < x] or [(y, x - 108, "accanto a Rifiuta")]
    return (buone[-1][1], buone[-1][0], buone[-1][2]) if buone else ()


def davanti() -> str:
    """L'ultimo programma attivo detto da prova.sh, che guarda ogni 3 secondi e scrive solo i cambi."""
    return (re.findall(r"HMLASSIST davanti (.*) \d+,\d+", righe()) or ["?"])[-1]


def aspetta_davanti(chi: str, secondi: float = 40) -> bool:
    scade = time.time() + secondi
    while time.time() < scade:
        if re.search(chi, davanti()):
            return True
        time.sleep(1)
    return False


def finestra_e(che: str, secondi: float) -> bool:
    """La finestra è aperta o chiusa, secondo i processi del Mac e non secondo quello che si legge."""
    scade = time.time() + secondi
    while time.time() < scade:
        if (re.findall(r"HMLASSIST finestra (aperta|chiusa)", righe()) or [""])[-1] == che:
            return True
        time.sleep(1)
    return False


def premi(che: str, fatto, nome: str, noto: tuple, secondi: float = 40) -> bool:
    """Il pulsante premuto col mouse, una volta sola; se non succede niente, prima un clic sulla barra del titolo e poi il pulsante.
    «fatto» dice se ha preso: lo stato vero, non la lettura. «noto» è dove il pulsante è stato in tutte le run (1280x800): serve solo
    se la parola non si legge. Il puntatore si cerca nell'immagine dello schermo: quello che cambia dove lo si porta."""
    scade = time.time() + secondi
    while True:
        w, h, p = schermo()
        buono = pulsante(che, p)
        if buono:
            break
        if time.time() > scade:
            d(f"NON LEGGO {che}, premo dove sta di solito; letto:\n" + parole(p)[:1500])
            if (w, h) != (1280, 800):
                return False
            buono = (*noto, "non letto")
            break
        time.sleep(3)
    x, y, t = buono
    R.fai(qmp, *R.clic(w / 2, h - 60, w, h, 0))
    prima = grigio()
    R.fai(qmp, *R.clic(x, y, w, h, 0))
    zona = ImageChops.difference(prima, grigio()).point(lambda v: 255 if v > 60 else 0).crop((int(x) - 40, int(y) - 40, int(x) + 40, int(y) + 40)).getbbox()
    d(f"«{t}» a {x:.0f},{y:.0f}; puntatore sullo schermo: " + (f"cambiano i punti {zona[0] + int(x) - 40},{zona[1] + int(y) - 40} - {zona[2] + int(x) - 40},{zona[3] + int(y) - 40}" if zona else "NON VISTO"))
    for come in ("un clic", "clic sulla barra del titolo e poi sul pulsante"):
        if come != "un clic":
            R.fai(qmp, *R.clic(w / 2, BARRA, w, h, 1), ("aspetta", 2))
        R.fai(qmp, *R.clic(x, y, w, h, 1))
        fino = time.time() + 30
        while time.time() < fino:
            if fatto():
                d(f"PREMUTO {nome}: {come}")
                return True
            time.sleep(1)
        d(f"non preso {nome}: {come}")
    return False


def tasti(*nomi) -> None:
    for n in nomi:
        R.fai(qmp, *R.tasti(n), ("aspetta", .5))


BARRA = 52                                                  # la barra del titolo della finestra al centro di 1280x800; si rilegge sotto


def di_lato(che: str, nome: str, preso) -> None:
    """Un clic su «sì» mentre è attivo un altro programma non deve valere. Due clic sulla scrivania: il primo sposta le finestre,
    il secondo le rimette, e davanti resta il Finder. Senza la prova che era davanti lui, l'esito è NO."""
    w, h, _p = schermo()
    R.fai(qmp, *R.clic(100, 560, w, h, 1), ("aspetta", 4))
    if not pulsante(che, schermo()[2]):
        R.fai(qmp, *R.clic(100, 560, w, h, 1), ("aspetta", 4))
    finder = aspetta_davanti("^Finder$")
    w, h, p = schermo()
    buono = pulsante(che, p)
    d(f"prima del clic da finestra non attiva: davanti {davanti()}, pulsante {buono or 'NON VISTO'}")
    if not buono:
        d("sullo schermo:\n" + parole(p)[:1500])
    if not buono or not finder or preso():
        return esito(nome, False)
    R.fai(qmp, *R.clic(buono[0], buono[1], w, h, 1))
    nostra = aspetta_davanti("(?i)osascript|hackmate")       # il clic è arrivato alla nostra finestra: l'ha portata davanti
    time.sleep(10)
    d(f"dopo il clic: davanti {davanti()}")
    esito(nome, not preso() and nostra)


def finestra() -> None:
    global BARRA
    if seriale_dice("HMLASSIST (ATTACCA|RIMETTI)", 7200).group(1) == "RIMETTI":      # quella già inserita all'accensione non si è aperta
        R.fai(qmp, ("device_del", {"id": "s1"}), ("aspetta", 10),
              ("blockdev-add", {"node-name": "rimessa", "driver": "raw", "file": {"driver": "file", "filename": "/work/fat.raw"}}),
              ("device_add", {"driver": "usb-storage", "id": "rimessa0", "bus": "xhci.0", "port": "1", "drive": "rimessa", "removable": True}))
        d("chiavetta dell'accensione tolta e rimessa")
        seriale_dice("HMLASSIST ATTACCA", 7200)
    R.fai(qmp, ("blockdev-add", {"node-name": "calda", "driver": "raw", "file": {"driver": "file", "filename": "/work/calda.raw"}}),
          ("device_add", {"driver": "usb-storage", "id": "calda0", "bus": "xhci.0", "port": "5", "drive": "calda", "removable": True}))
    d("chiavetta FAT32 inserita a macchina accesa")
    seriale_dice("HMLASSIST FINDER", 900)
    for su in (45, 0, 60, 45):
        if re.search("ESITO doppio-clic|processi .*motore.pl", righe()):
            break
        clicca(r"(?i)[\W_]*assisten\w*\W*", 40, 2, su)        # il nome sotto l'icona non si legge sempre intero
        time.sleep(25)
    seriale_dice("FINESTRA pronta", 1200)
    esito("finestra-letta", visto("spenta", 90))
    time.sleep(12)
    visti = re.findall(r"HMLASSIST davanti (.*) \d+,\d+", righe())
    esito("finestra-davanti-da-sola", visti and re.search("(?i)osascript|hackmate", visti[-1]))
    titoli = [y for t, _r, x, y in schermo()[2] if re.search("(?i)assisten", t) and 400 < x < 880 and 25 < y < 200]
    BARRA = min(titoli, default=BARRA)
    d(f"barra del titolo a {BARRA:.0f}")
    # un clic sulla scrivania, uno sul pulsante rosso, e riaperta dall'icona: sui Mac la finestra non compariva più
    w, h, _p = schermo()
    R.fai(qmp, *R.clic(100, 560, w, h, 1), ("aspetta", 3))
    if not visto("spenta", 8):                                # macOS può spostare le finestre per mostrare la scrivania
        R.fai(qmp, *R.clic(100, 560, w, h, 1), ("aspetta", 3))
    R.fai(qmp, *R.clic(w / 2, BARRA, w, h, 1), ("aspetta", 2), *R.clic((w - 720) / 2 + 14, BARRA, w, h, 1))
    chiusa = finestra_e("chiusa", 40)
    d(f"chiusa col pulsante rosso: {chiusa}")
    time.sleep(3)
    for su in (45, 0, 60, 45):
        if not clicca(r"(?i)[\W_]*assisten\w*\W*", 40, 2, su) and ICONA:
            d(f"nome non letto: premo dove ha funzionato prima, {ICONA}")
            R.fai(qmp, *R.clic(*ICONA, w, h, 2))
        if finestra_e("aperta", 30):
            break
    esito("chiusa-e-riaperta-dopo-la-scrivania", chiusa and finestra_e("aperta", 1) and visto("spenta", 60))
    time.sleep(3)

    def codice():
        m = re.findall(r"CODICE-B ([2-9A-Z-]{19})", righe())
        return m[-1] if m else ""
    preso = premi("Connect|Collega", codice, "Collega", (344, 679))
    esito("collega-col-mouse", preso)
    if not preso:
        d("seconda strada: la tastiera")
        tasti("tab", "spc")
        time.sleep(20)
    if not codice():
        raise SystemExit("nessun codice, né col mouse né con la tastiera")
    # uno qualsiasi dei quattro gruppi, letto esatto: J e 3 in quel carattere si confondono (run 52535739743)
    esito("codice-sullo-schermo", visto("|".join(codice().split("-")), 60))
    # la stessa cosa senza mouse: spegne e ricollega; il codice deve essere un altro
    vecchio = codice()
    if preso:
        tasti("tab", "spc")
        visto("spenta", 40)
        tasti("spc")
        time.sleep(20)
        esito("collega-con-la-tastiera", codice() != vecchio)      # un codice nuovo c'è solo se prima si è spenta davvero
    c = Console(URL, codice())
    c.entra("Prova B")

    def arrivato(cosa):
        def guarda():
            c.leggi()
            return any(cosa(m) for m in c.visti)
        return guarda
    dentro = arrivato(lambda m: m.get("stato") == "collegato")
    visto("chiede di entrare", 60)
    di_lato("Let|entrare", "fai-entrare-da-finestra-non-attiva-non-vale", dentro)
    esito("fatto-entrare-col-mouse", premi("Let|entrare", dentro, "Fai entrare", (334, 225)))
    c.aspetta(lambda m: m.get("stato") == "collegato", 5)
    c.manda(t="comando", id="prima", testo="id")
    esito("finestra-comando-prima-rifiutato", c.esito("prima")["livello"] == "errore")
    c.aspetta(lambda m: m["t"] == "file", 400)
    c.manda(t="esegui", id="c0", passo="comandi")
    m = c.esito("c0")
    d(breve(m))
    esito("password-pubblica-non-si-accende", m["livello"] == "errore" and "ubblic" in m["testo"].replace("public", "pubblic"))
    esito("password-pubblica-spiegata-nella-finestra", visto("password pubblica", 60))
    seriale_dice("PASSWORD cambiata", 300)
    c.manda(t="esegui", id="cc", passo="comandi")
    inglese = "public" in m["testo"]                        # la lingua la dice il motore, non la lettura
    visto("chiede il controllo", 60)
    time.sleep(3)
    acceso = arrivato(lambda m: m.get("stato") == "comandi" and m["attivo"] is True)
    R.fai(qmp, *R.scrivi("accept" if inglese else "accetto")[:-2])
    tasti("ret")
    time.sleep(6)
    esito("invio-non-accetta", not acceso())
    di_lato("Accept|Accetta", "accetta-da-finestra-non-attiva-non-vale", acceso)
    if not acceso():
        tasti("tab", "tab", "spc")                          # Rifiuta, Accetta, e lo si preme
        time.sleep(10)
    esito("accettato-con-la-parola-e-la-tastiera", acceso())
    if not acceso():
        premi("Accept|Accetta", acceso, "Accetta", (345, 246))
    c.aspetta(lambda m: m.get("stato") == "comandi" and m["attivo"] is True, 30)
    esito("controllo-completo-dopo-il-cambio", True)
    time.sleep(25)
    c.manda(t="comando", id="e", testo="echo buongiorno; uname -m")
    d(breve(c.esito("e")))
    esito("resta-acceso-se-visibile", c.esito("e")["livello"] == "ok")
    esito("comando-sullo-schermo", visto("comando eseguito", 60))
    c.manda(t="comando", id="si", testo="touch /Users/Shared/hml-accettato")
    esito("comando-da-approvare-sullo-schermo", visto("comando da approvare", 60))
    finito = arrivato(lambda m: m["t"] == "esito" and m["id"] == "si" and m["livello"] in ("ok", "errore"))
    esito("comando-approvato-col-mouse", premi("Accept|Accetta", finito, "Accetta il comando", (345, 313)) and c.esito("si")["livello"] == "ok")
    c.manda(t="comando", id="su", testo="sudo id")
    time.sleep(12)
    esito("password-chiesta-da-macOS", visto(r"(?i)password", 60))
    c.manda(t="ferma-comando")
    d(breve(c.esito("su")))
    time.sleep(5)
    c.manda(t="comando", id="ferma", testo="sleep 444")
    visto("ferma", 40)
    fermo = arrivato(lambda m: m["t"] == "esito" and m["id"] == "ferma" and m["livello"] in ("ok", "errore"))
    preso = premi("command|comando", fermo, "Ferma il comando", (380, 643))      # l'ultima in basso: il pulsante, non il testo sopra
    d(breve(c.esito("ferma", 10)))
    esito("comando-fermato-col-pulsante", preso and re.search("Stopped|Fermato", c.esito("ferma")["testo"]))
    c.manda(t="comando", id="cade", testo="sleep 555")
    m = c.aspetta(lambda m: m.get("stato") == "fine", 120)
    esito("console-avvisata-della-caduta", m)
    parola = re.search(r"^my \$PUBBLICA = '([^']+)'", MOTORE.read_text(encoding="utf-8"), re.M).group(1)      # mai nel registro
    for n in range(1, 5):                                   # la schermata di accesso, con la tastiera americana
        try:
            seriale_dice(rf"HMLASSIST ACCEDI {n}\b", 400 if n == 1 else 150)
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
Path("/work/srv/basta").write_text("", encoding="utf-8")      # prova.sh smette di aspettare
