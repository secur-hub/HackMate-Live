"""Gli ESITO della prova della finestra in macOS 27: senza un SI per ognuno di questi la prova è fallita.   python3 esiti.py FILE..."""
import re
import sys
from pathlib import Path

OBBLIGATORI = """scrivania copiata-dalla-chiavetta
password-della-copia-non-e-pubblica password-pubblica-riconosciuta
finestra-letta finestra-davanti-da-sola chiusa-e-riaperta-dopo-la-scrivania collega-col-mouse codice-sullo-schermo collega-con-la-tastiera
fai-entrare-da-finestra-non-attiva-non-vale accetta-da-finestra-non-attiva-non-vale fatto-entrare-col-mouse
finestra-comando-prima-rifiutato password-pubblica-non-si-accende password-pubblica-spiegata-nella-finestra cambio-della-password-visto
invio-non-accetta accettato-con-la-parola-e-la-tastiera controllo-completo-dopo-il-cambio resta-acceso-se-visibile comando-sullo-schermo
comando-da-approvare-sullo-schermo comando-approvato-col-mouse comando-fermato-col-pulsante
comando-in-corso-alla-caduta caduta-ferma-tutto console-avvisata-della-caduta rapporto-resta
entrato-dalla-tastiera dopo-l-accesso-ancora-pubblica finestra-fino-in-fondo""".split()


def mancanti(testo: str) -> list:
    """[(nome, "NO" oppure "mai provato")]: basta un NO, anche se altrove c'è un SI."""
    visti = {}
    for nome, come in re.findall(r"ESITO (\S+) (SI|NO)\b", testo):
        visti.setdefault(nome, set()).add(come)
    return [(n, "NO" if n in visti else "mai provato") for n in OBBLIGATORI if visti.get(n) != {"SI"}]


if __name__ == "__main__":
    male = mancanti("\n".join(Path(f).read_text(encoding="utf-8", errors="replace") for f in sys.argv[1:] if Path(f).exists()))
    for nome, come in male:
        print(f"::error::{nome}: {come}")
    print(f"obbligatori riusciti: {len(OBBLIGATORI) - len(male)} su {len(OBBLIGATORI)}")
    sys.exit(bool(male))
