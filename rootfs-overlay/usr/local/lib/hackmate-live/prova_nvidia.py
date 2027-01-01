"""hml-prova-nvidia: le domande e le schermate della prova NVIDIA (il lavoro lo fa hmlnvidia.py).

Testo semplice, senza Textual: deve funzionare anche se la guida non si apre. Niente è scelto in anticipo: Invio da solo
vuol dire sempre «no» o «torna indietro».
"""
from __future__ import annotations

import shutil
import sys
import textwrap

import hmlanathema as hana
import hmlmacosdisco
import hmlnvidia as nv
import nvidia_metal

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


def voce_monitor(fase: int) -> dict:
    """Con l'HDMI (e nel dubbio) si aggiunge nvc_60hz=1. Solo nelle fasi che accendono lo schermo."""
    if fase < 3:
        return {}
    doc = nv.monitor()
    if doc.get("output") == "nessuno":
        raise nv.Errore("Non vedo un monitor attaccato alla scheda NVIDIA: collegalo alla GTX e riparti dalla chiavetta. Non ho scritto niente.")
    risposta = ""
    if q := nv.domanda(doc):
        print("\n" + q["text"])
        for i, (_, testo) in enumerate(q["choices"], 1):
            print(f"  {i}) {testo}")
        n = chiedi("Scrivi il numero e premi Invio (Invio da solo = non lo so): ")
        risposta = q["choices"][int(n) - 1][0] if n in ("1", "2", "3") else "non_so"
    dove = nv.uscita(doc, risposta)
    print(f"Monitor: {dove['testo']}." + (" Per questa prova: 1920x1080 a 60 Hz, il modo più semplice." if dove["piu"] else ""))
    return dove


def voce_prepara(d: dict, cartella, man: dict) -> None:
    s = nv.stato(d)
    fase = nv.prossima(s)
    if fase not in nv.FASI:
        print("\nTutte le fasi sono riuscite: non c'è altro da provare da qui.")
        return
    if fase == nv.FASI_SCHERMO + 1 and not s["esiti"].get(str(fase)):
        print("\nLe quattro fasi dello schermo sono riuscite. Da qui in poi vale il foglio su METAL: non andare avanti se non ce l'hai.")
    ultimo = s["esiti"].get(str(fase))
    print(f"\nFase {fase} di {nv.FASI_SCHERMO if fase <= nv.FASI_SCHERMO else max(nv.FASI)}: {nv.FASI[fase][0]}." + (f" (L'ultima volta: {ultimo}.)" if ultimo else ""))
    print("macOS 27 parte UNA volta con il driver NVIDIA di prova. Alla partenza dopo torna da solo quello normale.")
    print(f"Dopo {nv.guardiano(fase) // 60} minuti il PC si riavvia da solo, anche se va tutto bene.")
    dove = voce_monitor(fase)
    if altri := nv.altri_interni(d):
        print(f"ATTENZIONE: nel PC ci sono altri dischi interni ({altri}). La live non li tocca, ma macOS 27 quando è acceso li vede:")
        print("prima di accendere macOS 27 stacca il cavo di Windows e dell'altro macOS, a PC spento.")
    if fase == 4:
        print("Questa si fa da freddo: dopo aver preparato, spegni, togli la spina per 30 secondi e riaccendi.")
    if fase in nv.PASSI_GPU:
        print("La prova la fa il driver da solo, dopo l'immagine: lascia il PC acceso 5 minuti prima di spegnere.")
    if fase == nv.FASE_METAL:
        print("In questa la chiavetta si rimette quando vedi la Scrivania: i comandi da scrivere sono nel foglio.")
    if chiedi("Scrivi PREPARA per continuare, o premi solo Invio per tornare indietro: ").upper() != "PREPARA":
        print("Non ho cambiato niente.")
        return
    print("Preparo e rileggo tutto (un minuto o due): non staccare niente.")
    nv.prepara(d, fase, cartella, man, nv.impronte_registri(d), dove)
    print(f"\nPronta: fase {fase}. Adesso torna alla guida, spegni il computer, togli la chiavetta della live e accendi dal")
    print("disco di macOS 27. Che cosa guardare è nel foglio PER CHI STA AL PC" + (", quello su METAL." if fase > nv.FASI_SCHERMO else "."))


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
    testo = nv.riassunto(r, esito, perche, [f"{s['nome']} {s['id']}" for s in nv.schermi()], scrivania, immagine)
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
    if nvidia_metal.stato(d) != "no" and si_no("In macOS 27 ci sono i file di Metal. Vuoi toglierli e rimettere il disco com'era prima?") is True:
        lasciati = nvidia_metal.togli(d) or []
        print("Tolti: il disco è com'era prima di Metal." if not lasciati else "Tolti, tranne questi, cambiati da qualcun altro: " + ", ".join(lasciati))


def voce_scheda() -> None:
    q = nv.quadro()
    print(f"\nScheda: {', '.join(nv.schede()) or 'NESSUNA scheda NVIDIA GTX 16 o RTX 20 in questo PC'}")
    altre = [f"{x['nome']} {x['id']}" for x in q["schermi"] if not x["turing"]]
    if altre and nv.schede():
        print(f"C'è anche: {', '.join(altre)}. Il monitor deve stare solo sulla GTX; se la prova non parte, la prima cosa è toglierla.")
    if q["perche"]:
        print("COSÌ LA PROVA NON SI PUÒ FARE. " + q["perche"])
    else:
        b = q["schermata"]
        print("Schermata d'avvio: sulla GTX, giusto" + (f" ({b['modo']}, {b['bit']} bit)." if q["certo"] else " (c'è solo lei)."))
        print(f"Monitor: {nv.uscita(nv.monitor())['testo'] or 'non si sa'}")
        senza = nv.senza_posto(q)
        print(f"Spazio per la scheda: {'manca un indirizzo (BAR ' + senza + ')' if senza else 'a posto'}. La voce «Above 4G» del BIOS non è obbligatoria.")


def voce_controlla(d: dict) -> None:
    s = nv.stato(d)
    print(f"Disco di macOS 27 della prova: {d['nome'] or d['disco']} ({'INTERNO' if d['interno'] else 'USB'})")
    print("File di NVIDIA in macOS 27: " + ("presenti e giusti" if nv.firmware_pronto(d) else "non ci sono ancora"))
    metal = nvidia_metal.stato(d)
    if metal != "no" or nv.prossima(s) > nv.FASI_SCHERMO:
        print("File di Metal in macOS 27: " + {"no": "non ci sono", "sì": "presenti e giusti", "a metà": "messi a metà, si tolgono con la voce 5",
                                              "cambiati": "presenti, ma qualcuno è cambiato"}[metal])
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
    print("Lavora solo sul disco di macOS 27 della prova. Windows e l'altro macOS non si aprono: è comunque meglio staccarli.")
    try:
        import fcntl
    except ImportError:                                     # i test su Windows
        fcntl = None
    try:                                                    # dal terminale della grafica si potrebbe aprire due volte
        nv.hs.RUN.mkdir(parents=True, exist_ok=True)
        sola = open(nv.hs.RUN / "prova-nvidia.lock", "w", encoding="utf-8")  # noqa: SIM115 - resta aperto finché dura la prova
        fcntl and fcntl.flock(sola, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Questa prova è già aperta in un'altra finestra: usa quella.")
        return 1
    except OSError as exc:                                  # senza il segno si va avanti: serve solo contro la seconda finestra
        nv.hs.log(f"nvidia: niente segno di prova aperta: {exc}")
    if hana.running():
        print("Una costruzione o un'installazione è in corso: aspetta che finisca.")
        return 1
    try:
        cartella, man = nv.pezzi()
    except nv.Errore as exc:
        print(exc)
        return 1
    aperto = hmlmacosdisco.Disco()                          # «Apri il disco di macOS» lo lascia aperto fino al riavvio
    if aperto.stato()["volumi"]:
        aperto.chiudi()
        print("Ho chiuso il disco di macOS che era aperto nel terminale.")
    with nv.protetti() as sicuri:
        if not sicuri:
            print("Non riesco a mettere in sola lettura tutti i dischi interni: la prova si può fare solo con un disco USB.")
        return menu(cartella, man)


def confermato(d: dict) -> bool:
    """Un disco interno si usa solo se chi è al PC ne scrive il nome."""
    if not nv.da_confermare(d):
        return True
    print(f"\nIl macOS 27 della prova è su un disco INTERNO: {d['nome']}, {nv.hs.human_size(d['byte'])}")
    print("L'ho riconosciuto dal suo codice. Se è il disco di Windows, dell'altro macOS o con dati tuoi, premi solo Invio.")
    if nv.conferma(d, chiedi("Se è quello giusto scrivi il suo nome, com'è scritto qui sopra: ")):
        return True
    print("Il nome non è lo stesso: non ho scritto niente.")
    return False


def menu(cartella, man: dict) -> int:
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
            if scelta == "1":
                voce_scheda()                           # si dice anche quando il disco manca
            d = nv.disco_della_prova(man)               # si cerca ogni volta: un disco può essere stato staccato
            if scelta != "1" and not confermato(d):
                continue
            {"1": voce_controlla, "2": voce_licenza, "4": voce_registri, "5": voce_annulla}[scelta](d) if scelta != "3" \
                else voce_prepara(d, cartella, man)
        except nv.Errore as exc:
            print(f"\n{exc}")
        except OSError as exc:
            nv.hs.log(f"nvidia: {exc}")
            print("\nUn disco o la chiavetta non risponde più. Spegni, controlla i cavi e riprova da qui.")


if __name__ == "__main__":
    sys.exit(main())
