"""Dove sta un pulsante di HackMate Assistenza fra le parole lette sullo schermo. Le stesse parole stanno anche nei titoli, nelle
domande e nelle spiegazioni («Qualcuno chiede di entrare», «Accetta solo se», «ACCETTO», «questo comando»): vale solo una riga
fatta tutta di parole di pulsanti, dentro la finestra; se sono più d'una, la più bassa.   Le prove: tests/test_assistenza_macos.py"""
import re

PULSANTI = ("Collega", "Connect", "Interrompi tutto", "Stop everything", "Ferma il comando", "Stop the command",
            "Togli il controllo", "Withdraw control", "Salva un rapporto", "Save a report", "Mostra il rapporto", "Show the report",
            "Fai entrare", "Let them in", "Accetta", "Accept", "Rifiuta", "Refuse")
PAROLE = {w for p in PULSANTI for w in p.split()}
ALTRA = dict(zip(PULSANTI[::2], PULSANTI[1::2]))
LARGA = 720                                                 # la finestra, che sta al centro


def _pulita(t: str) -> str:
    """Senza i bordi del pulsante letti come segni. «ACCETTO» e «ACCEPT» restano maiuscole: non sono un pulsante."""
    t = re.sub(r"^[^\w«\"]+|[^\w»\":]+$", "", t)
    return next((w for w in PAROLE if t in (w, w.lower(), w.capitalize())), t)


def righe(p, larga: int) -> list:
    """[(y, [(x, parola)])] dentro la finestra, dall'alto in basso. Alla stessa altezza è la stessa riga anche se tesseract la spezza."""
    fuori = []
    for t, _r, x, y in sorted(p, key=lambda v: v[3]):
        t = _pulita(t)
        if abs(x - larga / 2) > LARGA / 2 or len(re.sub(r"\W", "", t)) < 2:      # icone della Scrivania, segni, il puntatore
            continue
        if fuori and y - fuori[-1][0] <= 7:
            fuori[-1][1].append((x, t))
        else:
            fuori.append((y, [(x, t)]))
    return [(y, sorted(r)) for y, r in fuori]


def pulsante(nome: str, p, larga: int = 1280) -> tuple:
    """(x, y, come) oppure niente. «nome» è quello italiano. Per «Accetta» e «Fai entrare» fa fede «Rifiuta», che è sulla stessa
    riga: una volta è stato letto «Lit them in» (run 52535739743)."""
    nomi, si = (nome, ALTRA[nome]), nome in ("Accetta", "Fai entrare")
    tutte = righe(p, larga)
    if si:
        for y, r in reversed(tutte):
            no = [x for x, t in r if t in ("Rifiuta", "Refuse")]
            if len(no) == 1 and len(r) <= 4 and all(t in PAROLE or no[0] - 180 < x < no[0] - 40 for x, t in r):
                prima = [(x, t) for x, t in r if no[0] - 180 < x < no[0] - 40]
                if any(t in PAROLE and t not in " ".join(nomi).split() for _x, t in prima):
                    return ()                               # è ancora la domanda di prima
                return (sum(x for x, _t in prima) / len(prima), y, " ".join(t for _x, t in prima)) if prima else (no[0] - 108, y, "accanto a Rifiuta")
    for y, r in reversed(tutte):
        if not all(t in PAROLE for _x, t in r):
            continue
        for n in nomi:
            altrui = {w for q in PULSANTI if q != n for w in q.split()}
            sue = [(x, t) for x, t in r if t in n.split() and t not in altrui]
            # tutte le sue parole; se una non si legge bastano le altre, ma con almeno un'altra parola di pulsante accanto
            if sue and (len(sue) == len([w for w in n.split() if w not in altrui]) or (not si and len(r) > 1)):
                return sum(x for x, _t in sue) / len(sue), y, " ".join(t for _x, t in sue)
    if nome == "Accetta":
        parola = [y for y, r in tutte if any(re.fullmatch(r"(ACCEPT|ACCETTO)\W*", t) for _x, t in r)]
        if parola:                                          # sotto quella riga: 8 di spazio, il campo da 24, altri 8 e il pulsante da 32
            return 345, parola[-1] + 64, "sotto la parola da scrivere"
    return ()
