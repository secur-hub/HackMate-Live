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
        sys.exit(f"::error::pulsante {nome}: {r}")


def motori() -> str:
    return subprocess.run(["pgrep", "-fl", "motore.pl"], capture_output=True, text=True).stdout.strip()


server = portalino_finto.crea()
url = f"http://127.0.0.1:{server.server_address[1]}/"
conf = Path("/tmp/hml-conf")
conf.write_text(f"HML_ASSIST_URL='{url}'\n")
subprocess.run(["open", "--stderr", "/tmp/hml-err", "--env", f"HML_ASSIST_CONF={conf}", APP], check=True)
finche(lambda t: "Connect" in t, "aperta, spenta")
assert not server.sessioni, "si è collegata da sola"
premi("Connect")
t = finche(lambda t: re.search(r"(?:[2-9A-Z]{4}-){3}[2-9A-Z]{4}", t), "codice")
c = Console(url, re.search(r"(?:[2-9A-Z]{4}-){3}[2-9A-Z]{4}", t).group(0))
c.entra("Prova")
finche(lambda t: "Let them in" in t, "chiede di entrare")
premi("Let them in")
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
premi("Accept")
finche(lambda t: "To accept, type ACCEPT" in t, "senza la parola non si accende")
print(finestra("scrivi", "ACCEPT"))
premi("Accept")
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
    premi("Refuse" if n == 0 else "Accept")
    c.aspetta(lambda m: m["t"] == "esito" and m["id"] == "uguale" and m["livello"] == ("errore" if n == 0 else "ok"), 30)
assert [s.exists() for s in segni] == [False, True, False], "è partito un altro comando"
lungo = "\n".join(f"echo riga {n}" for n in range(30)) + f"\ntouch {segni[2]}"
c.manda(t="comando", id="lungo", testo=lungo)
finche(lambda t: "There is more" in t and "31 lines" in t, "testo lungo: va letto tutto")
time.sleep(2)
assert finestra("premi", "Accept").startswith("spento"), "si accetta senza aver letto tutto"
print(finestra("scorri"))
finche(lambda t: "There is more" not in t, "in fondo")
premi("Accept")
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
print(finestra("chiudi"))
c.aspetta(lambda m: m.get("stato") == "fine", 20)
time.sleep(4)
assert not motori(), motori()
assert not subprocess.run(["pgrep", "-f", "sleep 1234"], capture_output=True, text=True).stdout, "il comando è rimasto acceso"
print("FINESTRA: tutto riuscito")
