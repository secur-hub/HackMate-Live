"""Lingua, paese, fuso orario e tastiera italiani sul disco appena scritto (costruisci-in-alpine.sh «scrivi»).

La copia non ha scelte: macOS 27 parte in inglese, senza paese e con la sola tastiera americana, anche alla schermata di
accesso. Qui si scrivono le preferenze di sistema, quelle che valgono per la schermata di accesso e per chi non ha ancora
scelto: le stesse chiavi che scrive Anathema (anathema-rootapply: region.rs e «keyboard layout»), aggiunte a quelle che ci
sono già. In più di Anathema: la tastiera ABC resta di riserva, e il menu della tastiera si vede anche alla schermata di accesso.

    italiano-macos.py ANATHEMA_MEDIA PARTIZIONE CARTELLA LINGUA TASTIERA ELENCO

LINGUA e TASTIERA: «it», oppure «no» per lasciare com'è. CARTELLA è di passaggio. In ELENCO finiscono i percorsi toccati («messo»
o «cambiato», una tabulazione, il percorso). Tutto in una sola transazione di apfs-edit, poi riletto. Uscita 0: è sul disco;
1: niente di certo, macOS parte lo stesso, in inglese o con la tastiera americana.
"""
import importlib.util
import plistlib
import sys
from pathlib import Path

QUI = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("accesso_macos", QUI / "accesso-macos.py")
_accesso = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_accesso)
Volume, NonFatto = _accesso.Volume, _accesso.NonFatto

PREFERENZE = "/Library/Preferences"
LAYOUT = "com.apple.keylayout."


def tasti(numero: int, nome: str) -> dict:
    return {"InputSourceKind": "Keyboard Layout", "KeyboardLayout ID": numero, "KeyboardLayout Name": nome}


# «Italiano»: quella dei PC (il nome interno è Italian - Pro). ABC è l'americana che macOS accende da solo.
ITALIANA, ABC = tasti(223, "Italian - Pro"), tasti(252, "ABC")


def con_tastiera(prima: dict) -> dict:
    """com.apple.HIToolbox: italiana scelta e prima nell'elenco, poi quelle che c'erano, con ABC sempre fra loro."""
    altre = [x for x in prima.get("AppleEnabledInputSources", [])
             if x.get("KeyboardLayout Name") not in ("Italian - Pro", "ABC")]
    return dict(prima, AppleCurrentKeyboardLayoutInputSourceID=LAYOUT + "Italian-Pro",
                AppleEnabledInputSources=[ITALIANA, ABC, *altre], AppleSelectedInputSources=[ITALIANA])


def con_lingua(prima: dict) -> dict:
    """.GlobalPreferences: italiano, Italia e le sue misure; le altre lingue che c'erano restano dopo."""
    altre = [x for x in prima.get("AppleLanguages", []) if x.split("-")[0] != "it"]
    return dict(prima, AppleLocale="it_IT", AppleLanguages=["it-IT", *altre], Country="IT", AppleTemperatureUnit="Celsius",
                AppleMetricUnits=True, AppleMeasurementUnits="Centimeters")


def cambi(lingua: bool, tastiera: bool) -> dict:
    """Preferenza -> come cambia."""
    out = {}
    if tastiera:
        out["com.apple.HIToolbox.plist"] = con_tastiera
        out["com.apple.loginwindow.plist"] = lambda p: dict(p, showInputMenu=True)
        out["com.apple.TextInputMenu.plist"] = lambda p: dict(p, visible=True)
    if lingua:
        out[".GlobalPreferences.plist"] = con_lingua
    return out


def metti(v: Volume, lingua: bool, tastiera: bool) -> list[tuple[str, str]]:
    ci_sono = {d: v.nomi(d) for d in ("/usr", "/usr/local", "/usr/local/hackmate", "/Library", PREFERENZE,
                                      "/Library/LaunchDaemons")}
    if "Preferences" not in ci_sono["/Library"]:
        raise NonFatto(f"manca {PREFERENZE}")
    operazioni, attesi, toccati = [], {}, []

    def file(cartella: str, nome: str, dati: bytes, permessi: str = "644") -> None:
        nuovo, percorso, da = nome not in ci_sono[cartella], f"{cartella}/{nome}", v.cartella / f"dato-{len(attesi)}"
        da.write_bytes(dati)
        # un file che c'è tiene proprietario e permessi suoi
        operazioni.extend(["put", percorso, "--from", str(da), *(["--mode", permessi, "--owner", "0:0"] if nuovo else [])])
        attesi[percorso] = dati
        toccati.append(("messo" if nuovo else "cambiato", percorso))

    for nome, cambia in cambi(lingua, tastiera).items():
        prima = plistlib.loads(v.leggi(f"{PREFERENZE}/{nome}")) if nome in ci_sono[PREFERENZE] else {}
        file(PREFERENZE, nome, plistlib.dumps(cambia(prima), fmt=plistlib.FMT_BINARY, sort_keys=False))
    if lingua:
        for cartella in ("/usr/local", "/usr/local/hackmate", "/Library/LaunchDaemons"):
            sopra, nome = cartella.rsplit("/", 1)
            if nome not in ci_sono[sopra]:
                operazioni.extend(["mkdir", cartella, "--mode", "755", "--owner", "0:0"])
        file("/usr/local/hackmate", "fuso-orario.sh", (QUI / "italiano/fuso-orario.sh").read_bytes(), "755")
        nome = "org.hackmate.fuso-orario.plist"
        file("/Library/LaunchDaemons", nome, (QUI / "italiano" / nome).read_bytes())
    ok, testo = v._fa(*operazioni)
    if not ok:
        raise NonFatto("apfs-edit: " + (testo.strip().splitlines() or ["?"])[-1][:200])
    for percorso, dati in attesi.items():
        if v.leggi(percorso) != dati:
            raise NonFatto(f"{percorso} riletto diverso")
    return toccati


def main(argv: list[str]) -> int:
    if len(argv) != 6 or not set(argv[3:5]) <= {"it", "no"} or argv[3:5] == ["no", "no"]:
        print(__doc__, file=sys.stderr)
        return 2
    lingua, tastiera = (x == "it" for x in argv[3:5])
    try:
        toccati = metti(Volume(argv[0], argv[1], Path(argv[2])), lingua, tastiera)
    except Exception as e:       # il disco parte lo stesso: si dice soltanto perché
        print(f"impostazioni italiane non messe: {e if isinstance(e, NonFatto) else type(e).__name__}")
        return 1
    Path(argv[5]).write_text("".join(f"{come}\t{dove}\n" for come, dove in toccati), encoding="utf-8")
    print("impostazioni italiane messe e rilette dal disco: " + ", ".join(
        [*(["lingua, paese e fuso orario (dal primo avvio)"] if lingua else []), *(["tastiera, con ABC di riserva"] if tastiera else [])]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
