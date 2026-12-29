"""Solo su un Mac di GitHub: l'app aperta con «open», la finestra letta e premuta con l'accessibilità (mac_finestra.js), e la
console finta dall'altra parte. Nei registri va solo testo della nostra finestra.   python3 tests/prova_finestra.py"""
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import portalino_finto  # noqa: E402
from console_finta import Console  # noqa: E402

APP = "/Applications/HackMate Assistenza.app"
QUI = Path(__file__).resolve().parent


def finestra(*args: str) -> str:
    out = subprocess.run(["osascript", "-l", "JavaScript", str(QUI / "mac_finestra.js"), *args], capture_output=True, text=True, timeout=60)
    return (out.stdout + out.stderr).strip()


def finche(cosa, che: str, secondi: float = 60) -> str:
    scade, t = time.time() + secondi, ""
    while time.time() < scade:
        t = finestra("leggi")
        if cosa(t):
            print(f"--- {che}\n{t}\n", flush=True)
            misure = [list(map(int, m)) for m in re.findall(r"^\w+ (-?\d+),(-?\d+) (\d+),(\d+)", t, re.M)]
            fx, fy, fw, fh = misure[0]
            fuori = [m for m in misure[1:] if m[0] < fx or m[1] < fy or m[0] + m[2] > fx + fw or m[1] + m[3] > fy + fh]
            if fuori:
                sys.exit(f"::error::{che}: fuori dalla finestra {misure[0]}: {fuori}")
            return t
        time.sleep(0.5)
    sys.exit(f"::error::{che}: non visto. Ultima lettura:\n{t}")


def premi(nome: str) -> None:
    for _ in range(20):                                     # appena arriva una domanda i pulsanti sono spenti
        r = finestra("premi", nome)
        if not r.startswith("spento"):
            break
        time.sleep(0.3)
    print(r, flush=True)
    if not r.startswith("premuto"):
        print(finestra("leggi"))
        print(subprocess.run("pid=$(pgrep -f Resources/finestra.js | head -1); ps -o pid,stat,time,etime -p $pid; sample $pid 3 2>/dev/null | sed -n '/Call graph/,/Total number/p' | cut -c1-210 | head -150; cat /tmp/hml-err",
                             shell=True, capture_output=True, text=True).stdout, flush=True)
        sys.exit(f"::error::pulsante {nome}: {r}")


def motori() -> str:
    return subprocess.run(["pgrep", "-fl", "motore.pl"], capture_output=True, text=True).stdout.strip()


def dietro() -> None:
    """Un altro programma davanti: la nostra finestra resta visibile ma non è quella attiva."""
    finestra("attiva", "Finder")
    for _ in range(20):
        if finestra("davanti") == "Finder":
            return
        time.sleep(0.3)
    sys.exit("::error::il Finder non viene davanti: " + finestra("davanti"))


def clic(nome: str, come: str = "clicca") -> None:
    r = finestra(come, nome)
    print(f"{r}; davanti dopo: {finestra('davanti')}", flush=True)
    if not r.startswith(come):
        sys.exit(f"::error::{come} {nome}: {r}")


def accetta() -> None:
    """«Accept» con il mouse vero: con l'accessibilità non vale."""
    for _ in range(20):
        r = finestra("clicca", "Accept")
        if not r.startswith("spento"):
            break
        time.sleep(0.3)
    print(r, flush=True)
    if not r.startswith("clicca"):
        sys.exit(f"::error::Accept: {r}\n{finestra('leggi')}")


SOLO_MOUSE = "To say yes use the mouse, or Tab and Space."

CODICE = r"(?:[2-9A-Z]{4}-){3}[2-9A-Z]{4}"


def collegamenti() -> int:
    f = Path.home() / "Library/Logs/HackMate/assistenza.log"
    return f.read_text(encoding="utf-8").count("Connection on") if f.exists() else 0


def sullo_schermo() -> bool:
    """Per il WindowServer, non per la finestra: quella si credeva visibile anche quando non c'era."""
    return any("HackMate" in r and "sullo schermo true" in r and re.search(r'"Width":[67]\d\d', r) for r in finestra("elenco").splitlines())


def sotto_al_pulsante() -> bool:
    """Al centro di «Connect» c'è davvero la nostra finestra? L'accessibilità dà la posizione di prima anche se macOS l'ha spostata."""
    x, y, l, a = map(int, re.search(r"^\w+ (\d+),(\d+) (\d+),(\d+) Connect$", finestra("leggi"), re.M).groups())
    r = finestra("sotto", str(x + l // 2), str(y + a // 2))
    print("sotto il pulsante:", r, flush=True)
    return bool(re.match("osascript|HackMate", r))


def riapri() -> None:
    """Un'altra app davanti con un clic vero, un clic sulla nostra finestra, chiudi e riapri: era lì che spariva. Due giri per ogni modo."""
    giri = [(altra, come) for altra in ("scrivania", "Calcolatrice", "Finder") for come in ("rosso", "comando-q")]
    for n, (altra, come) in enumerate(giri + [("niente", "chiudi")]):
        chi = f"riaperta {n + 1} ({altra}, {come})"
        subprocess.run(["open", "--stderr", "/tmp/hml-err2", "--env", f"HML_ASSIST_CONF={conf}", APP], check=True)
        for _ in range(30):
            t = finestra("leggi")
            if "Assistance is off" in t and sullo_schermo():
                break
            time.sleep(1)
        else:
            sys.exit(f"::error::{chi}: non è sullo schermo\n{finestra('elenco')}\n{Path('/tmp/hml-err2').read_text()[:1000]}")
        assert re.search("osascript|HackMate", finestra("davanti")), f"{chi}: non è davanti"
        time.sleep(1)
        if altra == "Finder":
            dietro()
        elif altra == "Calcolatrice":
            subprocess.run(["open", "-a", "Calculator"])
            time.sleep(5)
        elif altra == "scrivania":
            print("clic sulla scrivania:", finestra("punto", "30", "400"))
            time.sleep(2)
            if not sotto_al_pulsante():                     # di serie il clic sulla scrivania sposta via tutte le finestre
                print("macOS ha spostato le finestre per mostrare la scrivania; un altro clic le rimette:", finestra("punto", "30", "400"))
                time.sleep(2)
                assert sotto_al_pulsante(), f"{chi}: non torna al suo posto"
        if altra != "niente":
            print("davanti:", finestra("davanti"))
            assert not re.search("osascript|HackMate", finestra("davanti")), f"{chi}: l'altra app non è andata davanti"
        prima = collegamenti()
        if altra == "Calcolatrice":                         # può coprire il pulsante: prima la barra del titolo
            finestra("barra")
            time.sleep(1)
        assert sotto_al_pulsante(), f"{chi}: il pulsante è coperto"
        clic("Connect")
        time.sleep(3)
        assert collegamenti() == prima + 1, f"{chi}: il clic non è stato preso"
        assert sullo_schermo(), f"{chi}: dopo il clic non è sullo schermo"
        subprocess.run(["pkill", "-x", "Calculator"])
        print("chiusa:", finestra(come))
        for _ in range(15):
            if not motori() and not subprocess.run(["pgrep", "-f", "Resources/finestra.js"], capture_output=True, text=True).stdout:
                break
            time.sleep(1)
        else:
            sys.exit(f"::error::{chi}: non si è chiusa")
        print(f"RIAPERTURA {chi}: riuscita", flush=True)
    caduti = subprocess.run("ls ~/Library/Logs/DiagnosticReports /Library/Logs/DiagnosticReports 2>/dev/null | grep -iE 'osascript|hackmate'", shell=True, capture_output=True, text=True).stdout
    assert not caduti, "rapporti di arresto: " + caduti


server = portalino_finto.crea()
url = f"http://127.0.0.1:{server.server_address[1]}/"
conf = Path("/tmp/hml-conf")
conf.write_text(f"HML_ASSIST_URL='{url}'\n")
if sys.argv[1:] == ["riapri"]:
    riapri()
    sys.exit()
subprocess.run(["open", "--stderr", "/tmp/hml-err", "--env", f"HML_ASSIST_CONF={conf}", APP], check=True)
finche(lambda t: "Connect" in t, "aperta, spenta")
assert not server.sessioni, "si è collegata da sola"
for _ in range(20):
    if finestra("davanti") != "Finder":
        break
    time.sleep(0.5)
print("davanti all'apertura:", finestra("davanti"))
assert re.search("osascript|HackMate", finestra("davanti")), "non viene davanti da sola"
# il primo clic vale anche con un altro programma davanti
dietro()
clic("Connect")
finche(lambda t: re.search(CODICE, t), "un clic solo, finestra non attiva")
# solo tastiera: Tab fino al primo pulsante, Spazio; poi Maiuscole-Tab, e Invio
finestra("tasti", "48 49")
finche(lambda t: "Assistance is off" in t, "tastiera: Tab, Spazio su «Stop everything»")
time.sleep(1)
finestra("tasti", "36")
finche(lambda t: re.search(CODICE, t), "tastiera: Invio su «Connect», che era già scelto")
time.sleep(1)
finestra("tasti", "49")
finche(lambda t: "Assistance is off" in t, "di nuovo spenta")
time.sleep(1)
# un doppio clic vale uno: non collega e subito interrompe
clic("Connect", "doppio")
time.sleep(3)
t = finche(lambda t: re.search(CODICE, t), "doppio clic: resta collegata")
c = Console(url, re.search(CODICE, t).group(0))
c.entra("Prova")
finche(lambda t: "Let them in" in t, "chiede di entrare")
time.sleep(2)
dietro()
clic("Let them in")                                         # un clic fatto pensando ad altro non fa entrare nessuno
time.sleep(3)
assert "Let them in" in finestra("leggi"), "il clic a finestra non attiva ha fatto entrare"
dietro()
clic("Let them in", "lungo")                                # premuto, tenuto 2,5 secondi, rilasciato
time.sleep(3)
assert "Let them in" in finestra("leggi"), "il clic lungo a finestra non attiva ha fatto entrare"
for _ in range(8):
    if finestra("fuoco") == "Let them in":
        break
    finestra("tasti", "48")
else:
    sys.exit("::error::con Tab non si arriva a «Let them in»: " + finestra("fuoco"))
# scelto con la tastiera; poi un altro programma davanti, e si torna
dietro()
print("barra del titolo e subito Spazio:", finestra("barra-e-spazio"))
time.sleep(3)
assert "Let them in" in finestra("leggi"), "Spazio subito dopo l'attivazione ha fatto entrare"
assert SOLO_MOUSE not in finestra("leggi"), "la riga di stato compare senza motivo"
premi("Let them in")                                        # il «premi» dell'accessibilità non è un sì, e la finestra lo dice
t = finche(lambda t: SOLO_MOUSE in t, "«premi» dell'accessibilità rifiutato, con la sua riga")
time.sleep(2)
assert "Let them in" in finestra("leggi") and not any(m.get("stato") == "collegato" for m in c.visti), "il «premi» dell'accessibilità ha fatto entrare"
clic("Let them in", "lungo")                                # a finestra attiva il clic lungo vale
c.aspetta(lambda m: m.get("stato") == "collegato")
c.manda(t="comando", id="prima", testo="echo no")
assert "off" in c.esito("prima")["testo"]
finche(lambda t: "Report saved" in t, "rapporto automatico", 240)
# con la password pubblica non si accende, cambiata sì: dscl vero. L'utente di GitHub non si può cambiare (chiede la sua password
# di prima), quindi la password pubblica l'ha un secondo amministratore, che per il programma conta lo stesso
def root(comando: str) -> str:
    out = subprocess.run(["sudo", "sh", "-c", comando], capture_output=True, text=True)
    return (out.stdout + out.stderr).strip()


UTENTE = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
PUBBLICA = re.search(r"^my \$PUBBLICA = '([^']+)'", Path(APP + "/Contents/Resources/motore.pl").read_text(encoding="utf-8"), re.M).group(1)
print("dscl con quella sbagliata:", root(f"dscl . -authonly {UTENTE} '{PUBBLICA}'; echo $?").replace(UTENTE, "[utente]"))
print("secondo amministratore:", root(f"sysadminctl -addUser hmlprova -password '{PUBBLICA}' -admin; dscl . -read /Groups/admin GroupMembership").replace(UTENTE, "[utente]"))
print("dscl con quella giusta:", root(f"dscl . -authonly hmlprova '{PUBBLICA}'; echo $?"))
c.manda(t="esegui", id="c0", passo="comandi")
assert c.esito("c0")["livello"] == "errore"
t = finche(lambda t: "Full control stays off" in t and "Users & Groups" in t, "password pubblica: spiegata, non si accende")
assert "type ACCEPT" not in t
print("cambiata:", root(f"dscl . -passwd /Users/hmlprova '{PUBBLICA}' prova-$(uuidgen); echo $?"))
print("dscl con quella di prima:", root(f"dscl . -authonly hmlprova '{PUBBLICA}'; echo $?"))
c.manda(t="esegui", id="presto", passo="comandi")
assert "Too soon" in c.esito("presto")["testo"]
time.sleep(31)
c.manda(t="esegui", id="cc", passo="comandi")
finche(lambda t: "type ACCEPT" in t, "chiede il controllo completo")
accetta()
finche(lambda t: "To accept, type ACCEPT" in t, "senza la parola non si accende")
print(finestra("batti", "accept"))                          # la tastiera è già nel campo
finestra("tasti", "36")
dietro()
clic("Accept")                                              # con la parola già scritta, ma da finestra non attiva
time.sleep(3)
assert "type ACCEPT" in finestra("leggi"), "il clic a finestra non attiva ha acceso il controllo completo"
premi("Accept")
finche(lambda t: SOLO_MOUSE in t and "type ACCEPT" in t, "«Accept» premuto con l'accessibilità: rifiutato")
finestra("tasti", "48 48 36")                               # Tab su «Refuse», Tab su «Accept», Invio: non deve bastare
time.sleep(2)
assert "type ACCEPT" in finestra("leggi"), "Invio ha acceso il controllo completo"
finestra("tasti", "49")
c.aspetta(lambda m: m.get("stato") == "comandi" and m["attivo"] is True)
finche(lambda t: "FULL CONTROL IS ON" in t, "controllo completo")
time.sleep(12)                                              # più di VISTA_VALE: la finestra visibile lo tiene acceso
c.manda(t="comando", id="e", testo="echo ciao da qui; sw_vers -productVersion")
print(c.esito("e"))
finche(lambda t: "echo ciao da" in t and "Finished, code 0" in t, "comando sullo schermo")
# il sì vale per quello che si legge: stesso numero dalla console, testi diversi
segni = [Path(f"/tmp/hml-segno{n}") for n in range(3)]
for n in (0, 1):
    c.manda(t="comando", id="uguale", testo=f"touch {segni[n]}")
    finche(lambda t: f"touch {segni[n]}\n" in t.split("What is happening")[0] + "\n", f"domanda {n}")
    premi("Refuse") if n == 0 else accetta()
    c.aspetta(lambda m: m["t"] == "esito" and m["id"] == "uguale" and m["livello"] == ("errore" if n == 0 else "ok"), 30)
assert [s.exists() for s in segni] == [False, True, False], "è partito un altro comando"
lungo = "\n".join(f"echo riga {n}" for n in range(30)) + f"\ntouch {segni[2]}"
c.manda(t="comando", id="lungo", testo=lungo)
finche(lambda t: "There is more" in t and "31 lines" in t, "testo lungo: va letto tutto")
time.sleep(2)
assert finestra("premi", "Accept").startswith("spento"), "si accetta senza aver letto tutto"
print(finestra("scorri"))
finche(lambda t: "There is more" not in t, "in fondo")
accetta()
assert c.esito("lungo")["livello"] == "ok" and segni[2].exists()
c.manda(t="comando", id="s", testo="sudo id")
time.sleep(6)
print("finestra della password:", subprocess.run(["pgrep", "-l", "SecurityAgent"], capture_output=True, text=True).stdout.strip() or "non vista")
finche(lambda t: "Stop the command" in t, "comando da amministratore in attesa della password")
premi("Stop the command")
print(c.esito("s"))
c.manda(t="comando", id="l", testo="sleep 1234")
finche(lambda t: "sleep 1234" in t, "comando lungo")
print("memoria della finestra, KB:", subprocess.run("ps -axo rss=,command= | grep '[f]inestra.js'", shell=True, capture_output=True, text=True).stdout.strip()[:80])
dietro()
clic("Stop the command")
print("fermato con un clic a finestra non attiva:", c.esito("l"))
assert "Stopped" in c.esito("l")["testo"]
c.manda(t="comando", id="l2", testo="sleep 1234")
finche(lambda t: "Stop the command" in t, "un altro comando lungo")
print(finestra("chiudi"))
c.aspetta(lambda m: m.get("stato") == "fine", 20)
time.sleep(4)
assert not motori(), motori()
assert not subprocess.run(["pgrep", "-f", "sleep 1234"], capture_output=True, text=True).stdout, "il comando è rimasto acceso"
riapri()
print("FINESTRA: tutto riuscito")
