"""hml-prova-nvidia: le domande e le schermate della prova NVIDIA (il lavoro lo fa hmlnvidia.py).

Testo semplice, senza Textual: deve funzionare anche se la guida non si apre. Niente è scelto in anticipo: Invio da solo
vuol dire sempre «no» o «torna indietro».
"""
from __future__ import annotations

import shutil
import sys
import textwrap

import hmlanathema as hana
import hmlnvidia as nv

SEPARA = "-" * 60


def chiedi(domanda: str) -> str:
    try:
        return input(domanda).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return ""


def si_no(domanda: str):
    """True, False o None (non lo so). Invio da solo ripete la domanda; a tastiera staccata vale «non lo so»."""
    for _ in range(5):
        r = chiedi(f"{domanda} [S = sì, N = no, X = non lo so]: ").lower()
        if r in ("s", "si", "sì"):
            return True
        if r in ("n", "no"):
            return False
        if r == "x":
            return None
    return None


def avanzamento(totale: int):
    ultimo = [-1]

    def f(fatti: int) -> None:
        p = fatti * 100 // max(totale, 1)
        if p // 10 != ultimo[0]:
            ultimo[0] = p // 10
            print(f"\r  {min(p, 100)}%", end="", flush=True)
    return f


def pagine(testo: str) -> bool:
    """Tutto il testo, una schermata alla volta. False se si smette prima della fine."""
    largo, alto = shutil.get_terminal_size((80, 24))
    righe = []
    for r in testo.splitlines():
        r = "".join(c if c.isprintable() else " " for c in r.expandtabs(4)).rstrip()
        righe += textwrap.wrap(r, max(largo - 1, 20), replace_whitespace=False, drop_whitespace=False) or [""]
    passo = max(alto - 2, 5)
    for i in range(0, len(righe), passo):
        print("\n".join(righe[i:i + passo]))
        fatto = min(i + passo, len(righe))
        if fatto < len(righe) and chiedi(f"-- {fatto} righe di {len(righe)} -- Invio = avanti, Q = smetti: ").lower() == "q":
            return False
    return True


def voce_licenza(d: dict) -> None:
    print("\nCerco il pacchetto di NVIDIA sulla chiavetta e controllo la sua impronta (un minuto o due).")
    nv.contenitore(d)                                   # se macOS non è stato spento bene, meglio dirlo prima
    with nv.pacchetto() as file:
        # l'impronta prima di aprirlo: la licenza che si legge deve venire dal pacchetto vero
        nv.controlla(file, avanzamento(nv.PACCHETTO[1]))
        print("\r  Il pacchetto è quello giusto.")
        testo = nv.licenza(file)
        print("\nQuesta è la licenza di NVIDIA, intera, com'è nel pacchetto. Vale per i due file che vanno copiati dentro")
        print("macOS 27. Leggila fino in fondo: la scelta è tua.\n" + SEPARA)
        letta = pagine(testo.decode("utf-8", "replace"))
        print(SEPARA)
        if not letta or not nv.accettata(chiedi("Per accettare la licenza scrivi ACCETTO e premi Invio.\n"
                                                "Per rifiutare premi solo Invio: ")):
            print("\nLicenza non accettata. Non ho copiato niente: macOS resta com'era. La fase 1 si può fare lo stesso.")
            return
        print("\nAccettata. Prendo i due file e controllo le loro impronte.")
        presi = nv.firmware(file)
        nv.metti_firmware(d, testo, presi)
    print("\nFatto: i due file e la licenza sono in macOS 27, e riletti sono uguali. Non si è avviato né installato niente.")


def voce_prepara(d: dict, cartella, man: dict) -> None:
    s = nv.stato(d)
    fase = nv.prossima(s)
    if fase not in nv.FASI:
        print("\nLe quattro fasi sono riuscite: non c'è altro da provare da qui.")
        return
    ultimo = s["esiti"].get(str(fase))
    print(f"\nFase {fase} di {max(nv.FASI)}: {nv.FASI[fase][0]}." + (f" (L'ultima volta: {ultimo}.)" if ultimo else ""))
    print("macOS 27 parte UNA volta con il driver NVIDIA di prova. Alla partenza dopo torna da solo quello normale.")
    print(f"Dopo {nv.GUARDIANO // 60} minuti il PC si riavvia da solo, anche se va tutto bene.")
    if fase == 4:
        print("Questa si fa da freddo: dopo aver preparato, spegni, togli la spina per 30 secondi e riaccendi.")
    if chiedi("Scrivi PREPARA per continuare, o premi solo Invio per tornare indietro: ").upper() != "PREPARA":
        print("Non ho cambiato niente.")
        return
    print("Preparo e rileggo tutto (un minuto o due): non staccare niente.")
    nv.prepara(d, fase, cartella, man, nv.impronte_registri(d))
    print(f"\nPronta: fase {fase}. Adesso torna alla guida, spegni il computer, togli la chiavetta della live e accendi dal")
    print("disco USB di macOS 27. Che cosa guardare è nel foglio PER CHI STA AL PC.")


def voce_registri(d: dict) -> None:
    print("\nLeggo i registri, senza cambiare niente.")
    r = nv.raccogli(d)
    if not r["tornato"]:
        print("Dopo la prova non è ancora partito il macOS normale: il motivo di un blocco lo scrive proprio quella partenza.")
        if si_no("È meglio avviarlo una volta e poi tornare qui. Vuoi leggere lo stesso adesso?") is not True:
            print("Va bene: avvia il macOS normale, spegni dal menu Apple e torna qui.")
            return
    fase = r["stato"]["fase"]
    scrivania = si_no("Durante la prova sei arrivato alla Scrivania di macOS?")
    immagine = si_no("L'immagine sul monitor era giusta (colori, forme, niente righe)?") if fase > 2 else None
    esito, perche = nv.giudizio(fase, {**r, "scrivania": scrivania, "immagine": immagine})
    testo = nv.riassunto(r, esito, perche, nv.schede(), scrivania, immagine)
    dove = nv.salva(d, r, testo, esito)
    print("\n" + SEPARA + "\n" + testo + SEPARA)
    print(f"Salvato sulla chiavetta, parte {nv.ETICHETTA_PROVA}, cartella {dove}.")
    print("Manda solo riassunto.txt. La cartella «privati» ha i codici del disco e del PC: solo a chi ti aiuta, mai in pubblico.")
    if not r["intatti"]:
        print("ATTENZIONE: la collezione stabile o i suoi argomenti sono cambiati dopo la preparazione. Non fare altre prove.")


def voce_annulla(d: dict) -> None:
    if chiedi("\nTolgo la prova dalla partizione di avvio, anche se non è ancora partita. Scrivi TOGLI: ").upper() != "TOGLI":
        print("Non ho cambiato niente.")
        return
    nv.annulla(d)
    print("Fatto: parte il macOS normale.")
    if si_no("Vuoi togliere anche i file di NVIDIA da macOS 27?") is True:
        print("Tolti." if nv.togli_firmware(d) else "Non c'erano.")


def voce_controlla(d: dict) -> None:
    s = nv.stato(d)
    print(f"\nScheda: {', '.join(nv.schede()) or 'NESSUNA scheda NVIDIA GTX 16 o RTX 20 in questo PC'}")
    print(f"Disco di macOS 27 della prova: {d['nome'] or d['disco']} (USB)")
    print("File di NVIDIA in macOS 27: " + ("presenti e giusti" if nv.firmware_pronto(d) else "non ci sono ancora"))
    for f, (nome, _) in nv.FASI.items():
        print(f"  Fase {f}, {nome}: {s['esiti'].get(str(f), 'da fare')}")
    if s["in_attesa"]:
        print("C'è una prova pronta che non è ancora partita." if s.get("stato") == "pronta" else "C'è una prova rimasta a metà: usa la voce 5.")
    elif s.get("stato") == "pronta":
        print("Una prova è partita: leggi i registri (voce 4).")


VOCI = (("1", "Controlla scheda, disco e a che punto siamo"), ("2", "Licenza e file di NVIDIA"), ("3", "Prepara la prossima prova"),
        ("4", "Leggi i registri dell'ultima prova"), ("5", "Togli la prova (torna indietro)"), ("0", "Torna alla guida"))


def main() -> int:
    print("\nProva della scheda NVIDIA sotto macOS 27\n" + SEPARA)
    print("Lavora solo sul disco USB di macOS 27 della prova. Gli altri dischi non si aprono: è comunque meglio staccarli.")
    if hana.running():
        print("Una costruzione o un'installazione è in corso: aspetta che finisca.")
        return 1
    try:
        cartella, man = nv.pezzi()
    except nv.Errore as exc:
        print(exc)
        return 1
    while True:
        print()
        for k, v in VOCI:
            print(f"  {k}) {v}")
        try:
            scelta = input("Scrivi il numero e premi Invio: ").strip()
        except (EOFError, KeyboardInterrupt):
            return 0                                    # tastiera staccata o Ctrl+C: non si resta a girare
        if scelta == "0":
            return 0
        if scelta not in ("1", "2", "3", "4", "5"):
            continue
        try:
            d = nv.disco_della_prova(man)               # si cerca ogni volta: un disco può essere stato staccato
            {"1": voce_controlla, "2": voce_licenza, "4": voce_registri, "5": voce_annulla}[scelta](d) if scelta != "3" \
                else voce_prepara(d, cartella, man)
        except nv.Errore as exc:
            print(f"\n{exc}")
        except OSError as exc:
            nv.hs.log(f"nvidia: {exc}")
            print("\nUn disco o la chiavetta non risponde più. Spegni, controlla i cavi e riprova da qui.")


if __name__ == "__main__":
    sys.exit(main())
