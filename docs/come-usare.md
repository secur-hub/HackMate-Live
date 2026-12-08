[English](how-to-use.md) · **Italiano**

# Come usare HackMate-Live

HackMate-Live è una chiavetta avviabile: accendi il computer dalla chiavetta
e ti ritrovi dentro una procedura guidata, in italiano o in inglese, che prepara, con
[HackMate](https://github.com/riftaway7-code/hackmate), la chiavetta di
installazione di macOS adatta a **quel** computer. Non serve installare
nulla, non ci sono utenti né password.

## Cosa ti serve

| Cosa | Note |
|---|---|
| Il computer su cui vuoi installare macOS | 64 bit, almeno 2 GB di RAM (meglio 4 GB o più) |
| Una chiavetta per HackMate-Live | da 1 GB in su |
| Una chiavetta per macOS | da 4 GB in su, **verrà cancellata**. Se il computer ha almeno 3 GB di RAM può essere *la stessa* di HackMate-Live (vedi sotto) |
| Internet | cavo di rete (consigliato), Wi-Fi oppure telefono Android in tethering USB |
| 20-40 minuti | quasi tutti di download (circa 700 MB) |

## 1. Scrivi la ISO sulla chiavetta

La ISO va scritta "così com'è" (modalità immagine/DD), non copiata come file.

- **Windows**: [Rufus](https://rufus.ie) → seleziona la ISO → quando chiede
  la modalità scegli **«Scrivi in modalità Immagine DD»**. In alternativa
  [balenaEtcher](https://etcher.balena.io).
- **macOS**: balenaEtcher, oppure dal Terminale
  `sudo dd if=hackmate-live-1.0-x86_64.iso of=/dev/rdiskN bs=4m` (dove
  `diskN` è la chiavetta, vedi `diskutil list`; smontala prima con
  `diskutil unmountDisk /dev/diskN`).
- **Linux**:
  `sudo dd if=hackmate-live-1.0-x86_64.iso of=/dev/sdX bs=4M conv=fsync status=progress`
  (dove `/dev/sdX` è la chiavetta, vedi `lsblk`).

Controlla sempre due volte il nome del disco: `dd` cancella senza chiedere.

Puoi verificare che il download sia integro confrontando l'impronta con il
file `.sha256` che accompagna la ISO (`sha256sum -c hackmate-live-*.sha256`).

## 2. Avvia il computer dalla chiavetta

Inserisci la chiavetta, accendi e apri il menu di avvio (di solito **F12**;
su alcuni computer F9, F11, F8 o Esc). Scegli la chiavetta, preferibilmente
la voce che inizia con **UEFI**.

Se il computer rifiuta la chiavetta ("Secure Boot violation" o simili) entra
nel BIOS e disattiva **Secure Boot**: andrà comunque disattivato per macOS.

Compare il menu di HackMate-Live. Se non tocchi nulla, dopo 6 secondi parte
la prima voce.

| Voce | Quando usarla |
|---|---|
| **Avvia HackMate-Live / Start HackMate-Live** | sempre, come prima scelta |
| Schermo nero? Solo testo / Black screen? Text mode | se con la prima voce lo schermo resta nero |
| Driver video nativi / Native video drivers | ultima risorsa, se le prime due non mostrano nulla |
| Meno di 4 GB di RAM / Less than 4 GB of RAM | il sistema non viene copiato in memoria: la chiavetta deve restare inserita |

Le voci del menu sono scritte in italiano e in inglese: la lingua si sceglie
un attimo dopo.

## 3. Segui la procedura guidata

In circa mezzo minuto compare la prima domanda: **Lingua / Language**.
Scegli *Italiano* o *English* con le frecce e premi Invio. Si può cambiare
anche dopo, dal pulsante «Lingua» della schermata di benvenuto o dal menu
**F9**. Se scegli l'inglese ti viene chiesta subito anche la tastiera.

Poi parte la guida. Ci si muove con le **frecce** (o Tab, o il mouse), si
conferma con **Invio**.

1. **Benvenuto** – l'elenco di ciò che serve, con lo stato aggiornato dal
   vivo (Internet c'è? la chiavetta è inserita? il portatile è in carica?).
   Con **F2** scegli la tastiera se non è italiana.
2. **Internet** – con il cavo non devi fare nulla. Senza cavo compare
   l'elenco delle reti Wi-Fi: scegli la tua e scrivi la password. La prova
   è reale (connessione sicura a GitHub), non un semplice "ping"; se
   l'orologio del PC è sbagliato viene corretto da solo.
3. **Il tuo computer** – il riconoscimento dell'hardware: processore, scheda
   video, audio, rete, dischi, impostazioni del firmware. Gli avvisi dicono
   in chiaro cosa non andrà e **cosa fare** (per esempio "Secure Boot attivo
   → disattivalo nel BIOS").
4. **Chiavetta** – scegli quale chiavetta preparare. L'elenco si aggiorna
   da solo quando ne inserisci una. La guida ti mostra marca, dimensione e
   contenuto di ciascuna, così la riconosci, e ti avvisa se sono collegati
   altri dischi USB che potresti cancellare per sbaglio.
5. **Si parte** – HackMate è in inglese: la guida ti lascia un promemoria,
   schermata per schermata, di cosa scegliere, compresa la frase esatta da
   scrivere per la conferma finale (`WRITE /dev/sdX1`).

Alla chiusura di HackMate la guida ricompare, **controlla la chiavetta**
(OpenCore, configurazione e Recovery di macOS ci sono?) e ti spiega i passi
successivi: impostazioni del BIOS, avvio dalla chiavetta, installazione.
Con «Salva rapporto» copia sulla chiavetta il rapporto completo
dell'hardware (cartella `HackMate-Live-Rapporto`), utile se dovrai chiedere
aiuto.

### Una chiavetta sola o due?

- **Due chiavette (consigliato)**: una per HackMate-Live, una per macOS.
  Appena scegli la destinazione, la guida "scollega" via software la
  chiavetta di avvio: puoi toglierla e in HackMate non rischi di sceglierla.
- **Una sola chiavetta**: possibile se il sistema è stato caricato in
  memoria (succede in automatico con 3 GB di RAM o più). Nella guida scegli
  come destinazione la chiavetta di avvio: verrà cancellata e diventerà la
  chiavetta di macOS. HackMate-Live continua a funzionare fino allo
  spegnimento; per riusarlo dovrai riscrivere la ISO.

## Quale versione di macOS?

La versione si sceglie dentro HackMate (schermata 4, «macOS version»).
HackMate propone quella adatta al tuo computer: in caso di dubbio tieni
quella suggerita.

| Versione | Processore Intel richiesto (secondo HackMate) |
|---|---|
| **macOS Tahoe (26)** – la più recente installabile | 7ª generazione o successiva; l'eventuale scheda NVIDIA va disattivata nel BIOS |
| macOS Sequoia (15), Sonoma (14) | 7ª generazione o successiva |
| macOS Ventura (13) | 6ª generazione o successiva |
| macOS Monterey (12) | dalla 2ª generazione: è l'ultima per i processori precedenti a Skylake |
| macOS Big Sur (11) e precedenti, fino a Yosemite (10.10) | per i computer più vecchi |

Con i processori AMD Ryzen e con alcune schede video (NVIDIA in particolare)
l'elenco si restringe: è HackMate a mostrare solo le versioni possibili.

**macOS 27 e successivi non si possono installare con HackMate**, né con
nessun altro metodo basato su OpenCore: Apple ha dichiarato macOS Tahoe (26)
l'ultima versione per processori Intel, e dalla 27 macOS esiste solo per i
Mac con processore Apple Silicon. Non c'è più un macOS per x86 da avviare,
quindi non è un limite di HackMate-Live né qualcosa che un aggiornamento
possa sistemare.

Per macOS 27 su PC esistono progetti di tutt'altro tipo, come
[Stela](https://github.com/tylertms/Stela) e
[Stambha](https://github.com/garvitsurana271/stambha) (che ne deriva): non
usano OpenCore, ma avviano il macOS per Apple Silicon traducendone il
codice al volo. A fine 2026 sono in pieno sviluppo e i loro stessi autori
li dichiarano sperimentali: più lenti di un vero Mac, con l'avvio non
garantito su ogni computer; la grafica supportata è NVIDIA (GTX 16,
RTX 20-50), mentre AMD e Intel sono in prova. HackMate-Live non li usa e
non li prepara: per quelli segui le istruzioni dei rispettivi progetti. Con
HackMate la versione più recente resta Tahoe.

L'elenco esatto dipende da HackMate, che si aggiorna da solo all'avvio: se
cambia, vale quello che vedi sullo schermo.

## Tasti utili

| Tasto | Cosa fa |
|---|---|
| Frecce, Tab | spostarsi; ↑ ↓ scorrono il testo quando è più lungo dello schermo |
| Invio | confermare |
| **F2** | cambiare tastiera |
| **F9** | menu: ricomincia, lingua, avvia subito HackMate, shell, riavvia, spegni |
| Ctrl+Alt+F2 | una shell di root su un'altra console (Ctrl+Alt+F1 per tornare) |

## Se qualcosa non va

- **Schermo nero dopo il menu** → riavvia e scegli «Schermo nero? Solo testo».
- **Internet non funziona** → usa un cavo; in alternativa un telefono
  Android collegato via USB con «Tethering USB» attivo. Le reti con pagina
  di accesso (hotel) e quelle aziendali con nome utente non sono supportate.
- **La chiavetta non compare nell'elenco** → prova un'altra porta USB
  (meglio una porta posteriore/USB 2.0). Le schede SD nei lettori interni
  non sono utilizzabili.
- **HackMate si chiude con un errore** → la guida ricompare e propone di
  riprovare o di tornare alla versione di HackMate inclusa nella ISO.
- **Per chi vuole indagare** → i registri sono in `/var/log/`:
  `hackmate-launcher.log`, `hml-gui.log`, `hml-guide.log`, `hml-hackmate.log`.

## Opzioni di avvio (per esperti)

Al menu premi `e`, aggiungi le opzioni in fondo alla riga `linux` e avvia
con F10.

| Opzione | Effetto |
|---|---|
| `hml.text` | usa la console di testo invece del terminale grafico |
| `hml.kbd=us` | tastiera iniziale (codici: it, us, gb, de, fr, es...) |
| `hml.lang=en` / `it` | lingua della guida: salta la domanda iniziale |
| `hml.fontpx=24` | altezza dei caratteri, in pixel, nel terminale grafico |
| `hml.toram=yes` / `no` | forza o impedisce la copia del sistema in memoria |
| `hml.noupdate` | non aggiornare HackMate all'avvio: usa la versione inclusa |
| `hml.wait=90` | secondi di attesa massima della chiavetta di avvio (predefinito 45) |
| `hml.shell` | apre una shell nell'initramfs, prima di avviare il sistema |
| `hml.serial` | shell di root sulla porta seriale `ttyS0` (collaudo in macchina virtuale) |
