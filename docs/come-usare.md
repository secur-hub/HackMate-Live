[English](how-to-use.md) · **Italiano**

# Come usare HackMate-Live

HackMate-Live è una chiavetta avviabile: accendi il computer dalla chiavetta
e ti ritrovi dentro una procedura guidata, in italiano o in inglese, che prepara, con
[HackMate](https://github.com/hackmatelabs/hackmate), la chiavetta di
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

Per **macOS 27** (strada sperimentale con Stambha) serve di più: chiavetta
da 8 GB, 8 GB di RAM, 60 GB di spazio non allocato sul disco. Vedi
[macOS 27 con Stambha](#macos-27-con-stambha-strada-sperimentale).

## 1. Scrivi la ISO sulla chiavetta

La ISO va scritta "così com'è" (modalità immagine/DD), non copiata come file.

- **Windows**: [Rufus](https://rufus.ie) → seleziona la ISO → quando chiede
  la modalità scegli **«Scrivi in modalità Immagine DD»**. In alternativa
  [balenaEtcher](https://etcher.balena.io).
- **macOS**: balenaEtcher, oppure dal Terminale
  `sudo dd if=hackmate-live-1.11-x86_64.iso of=/dev/rdiskN bs=4m` (dove
  `diskN` è la chiavetta, vedi `diskutil list`; smontala prima con
  `diskutil unmountDisk /dev/diskN`).
- **Linux**:
  `sudo dd if=hackmate-live-1.11-x86_64.iso of=/dev/sdX bs=4M conv=fsync status=progress`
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
   → disattivalo nel BIOS"). Sotto gli avvisi c'è **quale macOS
   scegliere**: la versione consigliata per questo computer, con il motivo
   quando non è la più recente (vedi [più avanti](#quale-versione-di-macos)).
   In fondo c'è il riquadro **macOS 27 con
   Stambha**, con l'esito del controllo dei suoi requisiti. Quando premi
   «Avanti» la guida chiede **quale macOS vuoi installare**: fino a Tahoe 26
   con HackMate (già selezionato: basta Invio) oppure macOS 27 con Stambha.
4. **Chiavetta** – scegli quale chiavetta preparare. L'elenco si aggiorna
   da solo quando ne inserisci una. La guida ti mostra marca, dimensione e
   contenuto di ciascuna, così la riconosci, e ti avvisa se sono collegati
   altri dischi USB che potresti cancellare per sbaglio.
5. **Si parte** – HackMate è in inglese: la guida ti lascia un promemoria,
   schermata per schermata, di cosa scegliere: la riga della versione di
   macOS consigliata e la frase esatta da scrivere per la conferma finale
   (`WRITE /dev/sdX1`).

Alla chiusura di HackMate la guida ricompare, **controlla la chiavetta**
(OpenCore, configurazione e Recovery di macOS ci sono?) e ti spiega i passi
successivi: impostazioni del BIOS, avvio dalla chiavetta, installazione.
Controlla anche i **driver (kext)**: se sulla chiavetta manca quello di un
componente riconosciuto nel tuo computer – per esempio la scheda di rete –
te lo dice, con il nome del kext e cosa non funzionerebbe (vedi
[Il controllo dei driver](#il-controllo-dei-driver-kext)).
Con «Salva rapporto» copia sulla chiavetta il rapporto completo
dell'hardware (cartella `HackMate-Live-Rapporto`), utile se dovrai chiedere
aiuto. Se la chiavetta preparata non c'è, lo salva su un'altra a tua scelta
(FAT32, exFAT o NTFS).

### Una chiavetta sola o due?

- **Due chiavette (consigliato)**: una per HackMate-Live, una per macOS.
  Appena scegli la destinazione, la guida "scollega" via software la
  chiavetta di avvio: puoi toglierla e in HackMate non rischi di sceglierla.
- **Una sola chiavetta**: possibile se il sistema è stato caricato in
  memoria (succede in automatico con 3 GB di RAM o più). Nella guida scegli
  come destinazione la chiavetta di avvio: verrà cancellata e diventerà la
  chiavetta di macOS. HackMate-Live continua a funzionare fino allo
  spegnimento; per riusarlo dovrai riscrivere la ISO. Vale anche per la
  strada di macOS 27, con una chiavetta da almeno 8 GB.

## Quale versione di macOS?

La versione si sceglie dentro HackMate (schermata 4, «Select macOS
Version»). HackMate elenca tutte quelle che il tuo processore e la tua
scheda video permettono, **dalla più recente in giù**. La più recente però
non è sempre la scelta migliore: può installarsi e lasciare senza driver un
pezzo proprio del tuo computer.

Per questo, nel passo «Il tuo computer», la guida ti dice **quale versione
consiglia**: la più recente tra quelle proposte da HackMate che non toglie
nulla a ciò che ha riconosciuto (con le successive qualcosa in più smette
di funzionare). Se
non è la prima dell'elenco spiega perché, e nel promemoria del passo «Si
parte» ti indica la riga da scegliere. Resta un consiglio: puoi scegliere
un'altra versione, e alla fine la guida ti ricorda cosa comporta.

![La versione consigliata nel passo «Il tuo computer»](img/9-macos-consigliato.png)

(Schermata presa in una macchina virtuale: l'hardware è quello simulato.)

I limiti di cui tiene conto (fonte: le guide Dortania):

| Se il computer ha… | …la versione consigliata non supera | Perché |
|---|---|---|
| un chip audio integrato (quasi tutti) | **macOS Sequoia (15)** | in Tahoe (26) Apple ha tolto il driver audio su cui si appoggia AppleALC: con la configurazione di HackMate casse, cuffie e microfono restano muti. HDMI/DisplayPort e audio USB funzionano. Con il driver sperimentale IOAudioHDA possono funzionare anche in Tahoe (vedi sotto) |
| un processore senza AVX2 | macOS Monterey (12) | da Ventura (13) Apple richiede AVX2 |
| un processore senza SSE4.2 | macOS High Sierra (10.13) | da Mojave (10.14) Apple richiede SSE4.2 |
| solo la grafica integrata Intel di 4ª o 5ª generazione | macOS Monterey (12) | driver tolto da Ventura |
| solo la grafica integrata Intel di 3ª generazione | macOS Big Sur (11) | driver tolto da Monterey |
| solo la grafica integrata Intel di 2ª generazione | macOS High Sierra (10.13) | driver tolto da Mojave |
| una Radeon HD 7000/8000 o R7/R9 serie 200-300 | macOS Monterey (12) | driver tolto da Ventura |

In più la guida segnala, senza cambiare il consiglio, ciò che dipende dalla
versione per il Wi-Fi: le schede Broadcom funzionano da sole fino a Ventura
(13), quelle Intel compaiono nel menu Wi-Fi solo fino a Sonoma (14) e poi si
gestiscono con HeliPort.

Le versioni che HackMate propone, per processore:

| Versione | Processore Intel richiesto (secondo HackMate) |
|---|---|
| **macOS Tahoe (26)** – la più recente installabile | 7ª generazione o successiva; l'eventuale scheda NVIDIA va disattivata nel BIOS |
| macOS Sequoia (15), Sonoma (14) | 7ª generazione o successiva |
| macOS Ventura (13) | 6ª generazione o successiva |
| macOS Monterey (12) | dalla 2ª generazione: è l'ultima per i processori precedenti a Skylake |
| macOS Big Sur (11) e precedenti, fino a Yosemite (10.10) | per i computer più vecchi |

Con i processori AMD Ryzen e con alcune schede video (NVIDIA in particolare)
l'elenco si restringe: è HackMate a mostrare solo le versioni possibili.

L'elenco esatto dipende da HackMate, che si aggiorna da solo all'avvio: se
cambia, vale quello che vedi sullo schermo.

**macOS 27 e successivi non si possono installare con HackMate**, né con
nessun altro metodo basato su OpenCore: Apple ha dichiarato macOS Tahoe (26)
l'ultima versione per processori Intel, e dalla 27 macOS esiste solo per i
Mac con processore Apple Silicon. Non c'è più un macOS per x86 da avviare,
quindi non è qualcosa che un aggiornamento di HackMate possa sistemare.
Per macOS 27 HackMate-Live offre una seconda strada, di tutt'altro tipo.

## Il controllo dei driver (kext)

I kext sono i driver di macOS: HackMate li sceglie e li scarica mentre
prepara la chiavetta. Se uno scaricamento non riesce, la chiavetta viene
scritta lo stesso e nessuno ti avvisa che un pezzo del computer è rimasto
senza driver.

Alla fine la guida apre la chiavetta in sola lettura, legge la cartella
`EFI/OC/Kexts` e la confronta con l'hardware che ha riconosciuto:

- **tutto presente** → una riga di conferma con il numero dei kext;
- **manca un driver importante** (Lilu, VirtualSMC, scheda video, rete
  cablata, tastiera del portatile) → la chiavetta è segnalata come «scritta,
  ma le manca un driver importante»: conviene scegliere «Riapri HackMate» e
  ripetere la preparazione, quasi sempre è stato un download non riuscito;
- **manca un driver secondario** (Wi-Fi, Bluetooth, audio, touchpad,
  batteria, NVMe, porte USB) → una nota: la chiavetta funziona, quel
  componente no.

![Il controllo dei kext nella schermata finale](img/10-controllo-kext.png)

(Chiavetta di prova in macchina virtuale, da cui il kext della scheda di
rete era stato tolto apposta.)

Se in HackMate hai scelto di lasciare stare il Wi-Fi integrato, i suoi kext
non vengono cercati. Il controllo **non aggiunge e non modifica nulla**
sulla chiavetta: un kext va anche scritto nella configurazione di OpenCore,
nell'ordine giusto, e quello è il lavoro di HackMate. Nella stessa schermata
trovi la versione di macOS che hai scelto, confrontata con quella
consigliata.

### Correzioni automatiche

Finito HackMate, se la chiavetta è completa la guida corregge da sola i
difetti già noti, solo se ci sono davvero:

- **Wi-Fi Intel**: mette il driver giusto, itlwm, quando HackMate ha copiato
  quello per macOS Big Sur;
- **tastiera, touchpad e touch screen**: attiva i componenti di
  VoodooPS2Controller e VoodooI2C che mancano nella configurazione;
- **menu di OpenCore**: usa quello di testo, perché quello grafico su un
  computer vero si è bloccato con lo schermo nero;
- **rete Wi-Fi senza password**: se la stai usando adesso, la imposta anche
  per l'installazione di macOS. Le reti con password non vengono salvate.

Se riconosce il tuo computer aggiunge ciò che serve a quel modello. Per ora
ne conosce uno, il **Dell Latitude 5285**: grafica e schermo, porte USB e
modello di Mac accettato da Sequoia.

La schermata finale elenca ciò che è stato corretto. Prima la guida salva una
copia, `EFI/OC/config.plist.prima-delle-correzioni` (e i driver sostituiti in
`EFI/OC/Kexts-prima-delle-correzioni`): **«Togli le correzioni»** rimette
tutto com'era. Per non farle mai, aggiungi `hml.nofix` ai parametri di avvio.

### Audio integrato in Tahoe: IOAudioHDA (sperimentale)

In macOS Tahoe (26) Apple ha tolto il driver su cui si appoggia AppleALC:
con la configurazione di HackMate casse, cuffie e microfono del computer
restano muti. [IOAudioHDA](https://github.com/chris1111/IOAudioHDA), di
chris1111, è un driver nuovo che comanda direttamente il chip audio e legge
dal chip stesso come sono collegati altoparlanti, cuffie e microfono: non
servono AppleALC né il layout.

Se hai scelto Tahoe e la guida ha riconosciuto un chip audio integrato, la
schermata finale mostra la sezione **«Audio integrato in Tahoe
(sperimentale)»** con il pulsante **«Prova IOAudioHDA»**. Dopo una
conferma, la guida:

1. scarica IOAudioHDA 1.0.3 dalla pagina ufficiale e ne controlla
   l'impronta SHA-256 (serve Internet);
2. salva una copia identica della configurazione di HackMate,
   `EFI/OC/config.plist.prima-di-IOAudioHDA`;
3. copia `IOAudioHDA.kext` in `EFI/OC/Kexts` e lo aggiunge alla
   configurazione;
4. disattiva AppleALC (e SimpleHDA, VoodooHDA, HDAUniversal se ci sono)
   senza cancellarli, mette `#` davanti a `layout-id` (OpenCore ignora le
   voci che iniziano con `#`) e toglie `alcid=` dagli argomenti di avvio,
   come indica l'autore di IOAudioHDA.

Se poi macOS non parte o l'audio non funziona, avvia di nuovo HackMate-Live,
arriva alla schermata finale (menu **F9** → «Avvia subito HackMate» e poi
«Quit», oppure dopo una nuova preparazione) e scegli **«Rimetti AppleALC»**:
la configurazione di HackMate torna al suo posto e IOAudioHDA viene tolto.

È sperimentale: l'autore l'ha provato su pochi computer, e un driver del
kernel che non va d'accordo con un chip può impedire l'avvio. Per questo la
guida non lo usa mai da sola e lascia sempre la strada per tornare indietro.

![La proposta di IOAudioHDA nella schermata finale](img/13-audio-tahoe.png)

(Chiavetta di prova in macchina virtuale, con un `config.plist` generato
dal codice di HackMate per macOS Tahoe.)

## Solo la cartella EFI (per chi ha già macOS)

Se macOS è già installato sul computer (per esempio un portatile con Tahoe)
e ti serve solo una EFI di OpenCore nuova o aggiornata, la guida può
prepararla **senza scaricare l'installazione di macOS e senza cancellare
nessuna chiavetta**. Usa HackMate come sempre, con il riconoscimento di
precisione della guida, e le stesse correzioni automatiche della chiavetta
completa.

Si apre dal passo «Il tuo computer»: **Avanti** → nell'elenco delle strade
l'ultima voce, **«Ho già macOS qui: solo la cartella EFI di OpenCore, oppure
controlla una EFI»**. C'è anche nel menu **F9**.

### Preparare la EFI

Con **«Prepara la EFI»** la guida chiede:

1. **dove metterla**:
   - *nella cartella principale di una chiavetta FAT32* (consigliato): la
     chiavetta si può avviare per provare la EFI;
   - *in una cartella nuova* `HackMate-EFI-AAAAMMGG` su una chiavetta FAT32
     o exFAT: solo una copia da portare dove serve;
2. **quale chiavetta**: sono elencate solo le partizioni FAT32 (o exFAT)
   delle chiavette e dei dischi USB. Il disco interno qui non compare: una
   EFI nuova si prova prima dalla chiavetta;
3. **per quale macOS** (quello che c'è sul computer, o che installerai), il
   **Wi-Fi**, la **seconda scheda video** se c'è, e se sul computer ci sono
   anche **Windows o Linux**: sono le domande di HackMate, in italiano;
4. una conferma con il riepilogo.

Poi HackMate prepara la EFI (OpenCore, `config.plist`, kext, tabelle ACPI)
in una cartella vuota nella memoria della live, e solo alla fine la guida la
copia sulla chiavetta:

- la chiavetta **non viene formattata** e gli altri file restano dove sono;
- se c'è già una cartella `EFI`, **non viene cancellata né sovrascritta**:
  prima la nuova viene copiata accanto e controllata, poi la vecchia viene
  rinominata `EFI.prima-di-HackMate-AAAAMMGG` (con `-2`, `-3`... se lo fai
  più volte lo stesso giorno) e la nuova prende il nome `EFI`;
- se la EFI di prima era per lo stesso modello di Mac, la nuova ne tiene il
  **numero di serie** (con MLB, UUID e ROM), come la «Repair EFI» di
  HackMate: per macOS resta lo stesso computer, e iCloud e iMessage non
  cambiano;
- se lo spazio non basta, o la partizione non è FAT32, la guida lo dice e
  non scrive niente;
- accanto alla EFI c'è un file `HackMate-Live-solo-EFI.txt` che ricorda
  cosa è stato fatto e come tornare indietro.

Finita la scrittura la guida ricontrolla la EFI sulla chiavetta: il
controllo dei kext descritto qui sopra e il controllo di HackMate
(`hackmate.py --doctor`), poi spiega:

- **come provarla senza rischi**: avvia dalla chiavetta (menu di avvio del
  PC, voce UEFI) e scegli il tuo disco con macOS in OpenCore. Il disco del
  computer non viene toccato: se qualcosa non va basta togliere la chiavetta;
- **come metterla nel disco del computer**, quando va tutto bene: da macOS
  monta la partizione EFI (`sudo diskutil mount disk0s1`, il numero giusto lo
  dice `diskutil list`), rinomina la sua `EFI` in `EFI-vecchia` e copia la
  nuova;
- **come tornare indietro**: sulla chiavetta cancella `EFI` e rinomina
  `EFI.prima-di-HackMate-AAAAMMGG` in `EFI`; sul disco interno rimetti
  `EFI-vecchia`.

Da sapere:

- la mappa delle porte USB (UTBMap) è quella automatica di HackMate: per una
  mappa precisa usa USBToolBox da Windows (è in `EFI/HackMate-Extras`);
- la cartella `EFI/HackMate-Extras` contiene programmi da aprire in macOS
  (HeliPort, USBToolBox): non serve copiarla nel disco interno, dove la
  partizione EFI spesso è piccola (100-200 MB);
- le tabelle ACPI (SSDT) sono fatte con SSDTTime sulle tabelle di questo
  computer e vanno bene solo qui; quelle che SSDTTime non riesce a fare sono
  elencate in `EFI/OC/ACPI/README_MANUAL_SSDTS.txt`;
- una EFI fatta a mano può contenere correzioni che HackMate non conosce: se
  la tua aveva cose particolari, confronta i due `config.plist` prima di
  cambiare.

### Controllare una EFI esistente

Con **«Controlla una EFI»** la guida elenca le partizioni FAT32 di tutti i
dischi, prima le partizioni EFI dei dischi interni. Quella scelta viene
aperta **in sola lettura** (non si scrive niente, neanche sul disco interno)
e la guida mostra:

- il controllo di HackMate (`hackmate.py --doctor`): quanti problemi gravi,
  avvisi e note, e le voci una per una, in inglese come le scrive HackMate;
- il controllo dei kext rispetto all'hardware riconosciuto;
- il modello di Mac configurato e le altre cartelle presenti nella EFI (per
  esempio `Microsoft`).

Una EFI senza OpenCore (solo Windows o Linux) viene riconosciuta e lasciata
stare.

## macOS 27 con Stambha (strada sperimentale)

[Stambha](https://github.com/garvitsurana271/stambha), costruito su
[Stela](https://github.com/tylertms/Stela), non usa OpenCore: avvia il vero
macOS per Apple Silicon su un PC, traducendone il codice mentre gira. È un
progetto di altri autori, in pieno sviluppo, che loro stessi dichiarano
**sperimentale**: «può non avviarsi sul tuo hardware ed è più lento di un
vero Mac». HackMate-Live non lo modifica: controlla se il tuo computer ne
rispetta i requisiti, lo scarica e lo avvia sulla chiavetta che hai scelto.

### Cosa serve (requisiti di Stambha 0.6.7)

| Cosa | Requisito |
|---|---|
| Processore | Intel o AMD x86-64-v2 (da Intel Nehalem, AMD Bulldozer) |
| Memoria | 8 GB con una scheda video dedicata (16 GB consigliati); 12 GB o più con la grafica integrata (dalla 0.6.6 si può provare anche con 8, in via sperimentale) |
| Firmware | UEFI a 64 bit, Secure Boot disattivato |
| Scheda video | NVIDIA GeForce GTX 16 o RTX 20/30/40/50, AMD Radeon RX 6000/7000/9000 (dalla 0.6.7; qualche app può disegnare male). Grafica integrata Intel (Iris Xe, UHD) e dei Ryzen: sperimentale. Portatili con MUX: modalità «solo scheda dedicata» |
| Disco | NVMe, oppure SATA in modalità AHCI, con **almeno 60 GB di spazio non allocato** (riduci una partizione e lascia lo spazio vuoto: Stambha non tocca le partizioni esistenti) |
| Rete (per installare) | cavo (Intel, Realtek, Broadcom, Aquantia, Qualcomm Atheros, adattatori USB comuni) oppure un Wi-Fi supportato: Realtek RTL8852CE, Intel AX201/AX211, MediaTek MT7921 e MT7922; altri sono sperimentali (anche Realtek RTL8852BE e RTL8821CE, MediaTek MT7920, Broadcom BCM4350/DW1820A, Intel BE200); l'Intel Wireless-AC 3165 funziona solo con l'opzione di avvio `--intel-wifi-7000`; gli altri Broadcom non hanno driver |
| Chiavetta | da **8 GB** in su, verrà cancellata |

Nel passo «Il tuo computer» il riquadro **macOS 27 con Stambha** confronta
questi requisiti con ciò che la sonda ha letto dal computer e dà un esito:

- **requisiti soddisfatti** – niente che lo impedisca (non è una garanzia
  che si avvii);
- **sperimentale** – la scheda video è tra quelle che Stambha considera in
  prova;
- **non adatto** – manca un requisito (per esempio scheda video non
  supportata, avvio Legacy, niente disco NVMe/AHCI): viene detto quale e,
  quando si può rimediare, come;
- le voci «da sistemare prima» sono cose che puoi correggere tu: Secure
  Boot attivo, SATA in modalità RAID, spazio non allocato insufficiente.

Se i requisiti ci sono, il riquadro aggiunge la **velocità attesa**: buona,
discreta o bassa. Con Stambha macOS viene tradotto mentre gira, quindi
conta molto l'hardware. La guida elenca ciò che frena:

| Cosa frena | Quanto |
|---|---|
| processore senza istruzioni AVX2 | molto |
| processore con 2 core o meno | molto |
| disco meccanico (HDD) | molto |
| 8 GB di memoria con la sola grafica integrata | molto |
| processore con 3-4 core | un po' |
| meno di 16 GB di memoria | un po' |
| solo grafica integrata | un po' |

Basta un freno forte per «bassa»; con soli freni leggeri è «discreta». È
una **stima dai componenti, non una misura**: in ogni caso macOS con
Stambha è più lento che su un vero Mac.

![La velocità attesa nel riquadro di Stambha](img/11-stambha-velocita.png)

(Schermata della ISO in macchina virtuale, a cui sono stati dati i dati di
un portatile di riferimento simulato: la macchina virtuale non ha una
scheda video adatta a Stambha.)

![Il riquadro di Stambha nel passo «Il tuo computer»](img/6-macos27-stambha.png)

### Come procede

1. Alla domanda «Quale macOS vuoi installare?» scegli **macOS 27 -
   Stambha**. Se il computer risulta non adatto la guida chiede conferma.
2. **Chiavetta**: scegline una da almeno 8 GB.
3. **Si parte**: HackMate-Live scarica l'ultima versione di Stambha (circa
   35 MB), ne verifica l'impronta SHA-256 e lo avvia sulla chiavetta
   scelta, con il programma di installazione «Online» (quello «Offline»
   richiede una chiavetta da 32 GB e scaricherebbe 18 GB nella memoria del
   sistema live). Stambha è in inglese e fa una sola domanda; la guida
   lascia il promemoria:
   - *Erase sdX (modello, dimensione)? Everything on it is deleted.* →
     controlla che sia la tua chiavetta; la risposta parte da «No»: freccia
     **su** per passare a **Yes**, poi Invio;
   - *Type its model or size to erase it* (solo con alcuni dischi USB) →
     scrivi la dimensione della chiavetta così come la indica la guida (per
     esempio `32.0GB`): è una sicurezza in più di Stambha.

   Poi Stambha scarica i file di avvio (circa mezzo GB) e scrive la
   chiavetta. Prima scarica e solo dopo cancella: se il download non
   riesce, la chiavetta resta com'era.
4. Alla chiusura la guida ricompare, controlla che sulla chiavetta ci siano
   i file di avvio di Stambha e spiega i passi successivi.

![Il promemoria prima di avviare Stambha](img/8-stambha-si-parte.png)

### Dopo: installare macOS 27

1. Prepara sul disco del computer **almeno 60 GB di spazio non allocato**
   (da Windows: Gestione disco → «Riduci volume»). Stambha installa solo
   nello spazio vuoto.
2. Nel BIOS: Secure Boot disattivato, SATA in AHCI.
3. Avvia dalla chiavetta e scegli **Install macOS**. Per usare il Wi-Fi
   durante l'installazione premi **W** nel menu di Stambha.
4. Se non parte: il registro dell'avvio è sulla chiavetta, in
   `EFI/stela/boot.log`. Per aiuto e segnalazioni rivolgiti a Stambha
   (GitHub e il loro Discord): è il loro programma a fare il lavoro.

Da sapere, secondo gli autori di Stambha (versione 0.6.6): i microfoni non
funzionano, la sospensione vera non c'è, audio e Bluetooth sono recenti,
AirDrop non funziona e l'aggiornamento di macOS a 27.3 non è ancora
supportato (resta su 27.2). Grafica Intel: su Lunar Lake la scrivania può
restare nera, su Arrow Lake la scheda video non parte ancora.

**Rapporti di velocità (dalla 0.6.7).** Stambha chiede, una volta sola, se
inviare ai suoi autori dei rapporti sulla velocità di macOS sul tuo PC. Si
può rispondere di no. Con la chiavetta collegata, `stambha report` mostra
l'ultimo rapporto inviato e `stambha report --off` li spegne.

**Beta di Stambha.** Se gli autori hanno pubblicato una versione di prova più
nuova di quella stabile, HackMate-Live chiede quale usare: **1** la stabile
(consigliata, basta Invio), **2** la beta. La beta ha le correzioni più recenti,
per esempio per i PC da 8 GB con grafica Intel, ma è meno provata. I requisiti
mostrati dalla guida restano quelli della versione stabile.

Con il parametro di avvio `hml.stambha=0.6.5` si usa una versione precisa
di Stambha invece dell'ultima (vale anche per una beta: `0.6.7-beta.3`); con
`hml.stambha=beta` si prende l'ultima beta senza domande.

## Rapporto hardware per Anathema (progetto di ricerca)

[Anathema](https://github.com/summythq/anathema) è un altro progetto per
macOS 27 sui PC: avvia il kernel Intel di macOS con un proprio programma di
avvio, senza OpenCore. **Non è una strada per installare**: secondo i suoi
sviluppatori nessuno ha ancora avviato macOS 27.3 su un PC reale, e per
capire su quali PC lavorare chiedono rapporti sull'hardware.

HackMate-Live può prepararne uno: menu **F9** → «Rapporto hardware per
Anathema». La guida:

1. prova a scaricare il database aggiornato di Anathema
   ([anathema-hwdb](https://github.com/summythq/anathema-hwdb)); senza
   Internet usa la copia inclusa, e dice di quale giorno è;
2. mostra, componente per componente, che cosa dice quel database:
   funziona (provato su un PC reale), in parte, c'è un driver ma nessuno
   l'ha provato, nessun driver;
3. con «Salva su chiavetta USB» scrive tre file in una cartella
   `Anathema-Rapporto` su una chiavetta formattata FAT32, exFAT o NTFS, anche
   senza partizioni. Nell'elenco compaiono tutte le chiavette collegate (una
   inserita dopo compare da sola): quelle che non si possono usare hanno il
   motivo e cosa fare. Non cancella e non formatta nulla.

Da un computer con Internet apri `anathema-segnalazione.html` e premi il
collegamento: si apre su GitHub la segnalazione già compilata nel loro
modello (serve un account GitHub). Le ultime tre voci restano a te: che cosa
hai provato, il risultato, i log; se non hai provato Anathema scrivi «not
tried». Il file `anathema-dispositivi.txt` contiene tutti i dispositivi PCI
nel formato che il loro strumento `hwdb check` legge.

Il rapporto contiene modello del computer, scheda madre e versione del BIOS,
processore e codici dei dispositivi. **Niente numeri di serie, UUID,
indirizzi di rete o nomi utente**: la sonda non li legge.

![Il rapporto per Anathema dal menu F9](img/12-rapporto-anathema.png)

(Schermata presa in una macchina virtuale, senza Internet: per questo la
guida avvisa che il computer è virtuale e usa la copia inclusa del
database.)

## Costruire Anathema sul disco fisso (ricerca, sperimentale)

Dal menu **F9** → «Anathema: costruisci macOS 27 sul disco fisso (ricerca)»
la live prepara da sola il disco di Anathema, senza Mac e senza un altro
Linux. È per chi vuole provare il progetto e mandare un riscontro: **non è
un'installazione da usare tutti i giorni**.

Cosa serve:

- **16 GB di RAM**, **Internet** (circa 22 GB da scaricare) e avvio **UEFI**;
- una partizione del computer con almeno **115 GB liberi**: Windows (NTFS),
  exFAT oppure Linux (ext4, XFS, Btrfs), anche su un disco esterno;
- un **disco da almeno 40 GB** su cui installare macOS 27, che verrà cancellato
  tutto: un **SSD o un disco interno libero**, oppure una chiavetta da 64 GB o un
  disco esterno USB. Su un disco **GPT** basta anche **lo spazio libero** (almeno
  37 GB, meglio 60 o più) o **una partizione** da cancellare: le altre restano;
- **ore** di lavoro con il computer acceso.

Come procede:

1. **Area di lavoro.** Scegli la partizione: la live ci crea la cartella
   `HackMate-Live-Anathema` con un solo file da 110 GB, che occupa spazio solo
   man mano che serve. Non formatta e non ridimensiona nulla. Se Windows non è
   stato spento del tutto (avvio rapido), la partizione NTFS non si può
   scrivere: la guida lo dice e spiega come fare.
2. **Strumenti.** Dentro quel file la live installa un piccolo Alpine con i
   pacchetti ufficiali e scarica il codice di Anathema a una versione fissata.
3. **Licenze Apple.** La costruzione scarica da Apple macOS 27.3 e le
   intestazioni dell'SDK di macOS: le loro licenze le accetti tu, scrivendo
   AGREE. Quella della beta chiede riservatezza; quella dell'SDK di norma ne
   consente l'uso solo su computer Apple.
4. **Costruzione.** Ore. La schermata mostra i passi fatti e quello in
   corso; si può tornare alla guida, la costruzione continua. Se si ferma, si
   riprende dal passo interrotto.
5. **Installazione su un disco.** «Installa su un disco» elenca gli SSD e i
   dischi interni e quelli USB (mai il disco della live né quello dell'area di
   lavoro). Per un disco interno la guida mostra prima cosa contiene e avvisa se
   c'è Windows; poi si riscrive il nome del disco per confermare. La live ci
   scrive macOS 27 già installato e il caricatore di Anathema e, su un disco
   interno, aggiunge la voce **«macOS 27 Golden Gate»** al menu di avvio del PC.
   Riavvia (Secure Boot disattivato) e scegli quella voce, o la voce UEFI del
   disco USB; annota fin dove arriva e manda il rapporto (F9 → «Rapporto
   hardware per Anathema»).
   **Accanto agli altri sistemi (doppio avvio).** Dopo il disco la guida chiede
   dove mettere macOS 27: «Tutto il disco» (si cancella tutto, come sopra), lo
   **spazio libero** del disco (compare solo se ce n'è abbastanza: almeno circa
   37 GB, 300 MB in più se serve una partizione EFI nuova) oppure **una partizione
   che c'è già**, che si cancella da sola. Le altre partizioni (Windows, Linux, un
   altro macOS, dati) restano identiche; non si possono scegliere la partizione
   EFI, quelle aperte, quelle di un RAID e quelle troppo piccole. La conferma
   elenca che cosa si cancella e che cosa resta, poi si riscrive il nome del
   disco. Come funziona:
   - prima di cambiare qualcosa la live salva una **copia della tabella delle
     partizioni** nell'area di lavoro (`work/tabelle/prima-...gpt`) e anche in
     `\anathema\tabella-prima.gpt` nella partizione EFI. Per rimetterla com'era,
     dalla live: `sgdisk --load-backup=FILE /dev/sdX`;
   - crea una partizione «macOS 27» all'inizio dello spazio scelto, grande
     quanto il sistema (circa 36 GB), e ci copia solo il contenitore APFS del
     disco costruito: gli stessi byte, quindi lo stesso volume che il caricatore
     cerca per UUID (`boot-uuid` in `\anathema\xargs.txt`), in qualunque
     posizione sia la partizione. Il resto dello spazio scelto resta libero
     subito dopo, e al primo avvio macOS lo prende da solo (vedi sotto): diskutil
     allarga solo nello spazio libero che segue la sua partizione e non tocca le
     altre;
   - il caricatore di Anathema va nella **partizione EFI che c'è già**, nella
     cartella `\anathema\` (anche `BOOTX64.EFI` sta lì): `\EFI\Microsoft`,
     `\EFI\BOOT`, `\EFI\OC`, `\EFI\ubuntu` non si toccano. Se la EFI ha meno
     di circa 210 MB liberi (quella di Windows spesso è da 100 MB) o c'è già il
     caricatore di un altro macOS 27, la live ne crea una nuova da 300 MB nello
     spazio scelto;
   - nel menu di avvio del PC (F12, F11, F8 o Esc all'accensione, secondo la
     marca) compare **«macOS 27 Golden Gate»**. L'ordine di avvio resta com'era:
     macOS 27 parte per primo solo se lo scegli nella guida.
   Limiti: solo dischi **GPT** (con un disco MBR, avvio «Legacy», si può solo
   cancellare tutto, oppure convertirlo prima da Windows con `mbr2gpt`); con
   **BitLocker** Windows può chiedere la chiave di ripristino al primo avvio dopo
   (tienila a portata di mano); dischi in **RAID** (anche il modo RAID/RST di
   Intel) non si usano; Windows non va ibernato né lasciato con l'avvio rapido
   se poi vuoi aprire la sua partizione da macOS o dalla live.
   **La password per entrare in macOS** la chiede la guida prima di scegliere il
   disco. Propone `Hackmate2026!`: premi Invio per tenerla, oppure scrivine una
   tua, da 8 a 64 caratteri senza accenti. È anche la password di
   amministratore. Quella proposta è scritta qui, in un progetto pubblico, e la
   conoscono tutti: se nel Mac metti dati veri cambiala, nella guida o dopo in
   Impostazioni di Sistema › Utenti e gruppi, e non usarla altrove. Se un segno
   può cambiare tasto nella schermata di accesso, la guida avvisa. Alla
   fine la guida mostra nome utente e password di quel disco: se non è riuscita
   a mettere quella scelta, vale quella casuale della copia, e lo dice.
   **macOS parte in italiano**, se nella guida non scegli l'inglese: lingua, paese e ora
   italiani, e tastiera italiana se è quella scelta nella guida (F2). La
   tastiera americana (ABC) resta di riserva: si cambia dal menu della tastiera,
   anche nella schermata di accesso. Con la guida in inglese macOS resta in
   inglese, con la tastiera americana. Un disco installato con una versione
   precedente alla 1.13 usa la tastiera americana finché non aggiungi quella
   italiana in Impostazioni di Sistema › Tastiera: lì lettere, cifre e
   `! $ % , .` si scrivono uguali, gli altri segni no.
   **macOS prende tutto il disco.** Il sistema che Anathema prepara occupa circa
   36 GB, e Linux non sa allargare un contenitore APFS. Quando il disco scelto è
   più grande (almeno 2 GB in più), la live lascia lo spazio libero subito dopo
   la partizione di macOS e mette in macOS un piccolo servizio che parte una
   volta sola: al primo avvio, qualche minuto dopo l'accensione, fa
   `diskutil apfs resizeContainer <partizione> 0`, che allarga partizione e
   contenitore fino alla fine del disco (accanto agli altri sistemi: fino alla
   partizione che segue), e poi si toglie da solo. Se
   non riesce riprova ai due avvii dopo; poi si toglie lo stesso e macOS resta
   com'era, con circa 36 GB. Com'è andata si legge in
   `/Library/Logs/HackMate/allarga-disco.log` (in macOS, con Console o con
   `cat` nel Terminale). A mano, dal Terminale di macOS: `diskutil list`, poi
   `sudo diskutil apfs resizeContainer disk0s2 0` con la partizione
   «Apple_APFS» del disco.
6. **Pulizia.** «Elimina l'area di lavoro» cancella il file: lo spazio torna
   libero.

Il passo più lungo è la ricompilazione di circa mille programmi di macOS 27: la
live decide da sola quanti pezzi compilare insieme secondo la memoria (circa
uno ogni 3 GB, tenendone 4 di riserva), così il computer non finisce nello swap
e non sembra fermo per ore.

È la stessa procedura che la CI di HackMate-Live prova su GitHub
(`rootfs-overlay/usr/local/lib/hackmate-live/anathema/`).

**Usa la mia copia.** Chi ha fatto la costruzione con la prova su GitHub e
l'opzione `copia_personale` ne ha una copia cifrata con la sua password
(segreto `CHIAVE_PERSONALE` dell'archivio). Ad area aperta premi «Usa la mia
copia» e scegli da dove prenderla: **da Internet**, scrivendo l'indirizzo che
scarica direttamente il file dal tuo spazio personale oppure il link di
condivisione di **Google Drive** (il file va condiviso con «Chiunque abbia il
link»; la pagina «controllo antivirus» di Google viene superata da sola). Va
bene anche un link accorciato (tinyurl.com, is.gd...): sul PC il link va scritto
a mano, e uno corto si sbaglia meno. Il
download riprende se si interrompe e si cancella dopo l'apertura. Oppure **da un disco**, con il
file (`PERSONALE-cifrato-anathema-....zip`) su un disco USB in exFAT o NTFS o
nella partizione dell'area. Poi scrivi la password, che non viene salvata. Il **risultato finale** si
scrive subito sul disco USB, senza download da Apple né compilazione; i
**programmi ricompilati** fanno saltare il passo più lungo della costruzione.
La copia contiene software Apple: è solo per uso personale e non va condivisa.

**Driver grafici Intel (sperimentale, facoltativo).** macOS 27 non ha driver per
le grafiche Intel. Quando macOS 27 è pronto (costruito o dalla tua copia) e il
computer ha una grafica conosciuta, compare il pulsante «Driver Intel»: la live
scarica da Apple i driver di macOS 26 (Tahoe), li adatta e rifà solo il
caricatore. Va fatto **prima** di «Installa su un disco».

| Grafica | Computer | Prova |
|---|---|---|
| Iris Plus 655 (`3EA5`) | NUC8, non portatili | solo in un simulatore |
| UHD 620 (`3EA9`) | NUC8 della serie BE, non portatili | un PC vero (scrivania, Metal, rete col cavo, audio) e il simulatore |
| UHD 630 (`3E92`, `3E98`, `3E91`) | PC Coffee Lake da fisso (8ª e 9ª generazione), non portatili | solo in un simulatore |
| HD 530 (`1912`) | PC Skylake da fisso | un PC vero (macOS 27 parte, dichiara Metal 3) e il simulatore |
| HD 630 (`5912`) | PC Kaby Lake da fisso | mai provata |
| HD 620 (`5916`) | portatili Kaby Lake | solo in un simulatore |
| HD 515, 520, 530, Iris 540 e 550 | portatili Skylake | mai provata |

Molti portatili, soprattutto Dell, riservano alla grafica solo **32 MB** e non
lo lasciano cambiare: ai driver originali non bastano e macOS si ferma
all'avvio. La live se ne accorge e adatta il driver da sola. Negli altri casi
in cui la memoria non basta lo dice e non aggiunge i driver: si alza a 64 MB la
voce *DVMT Pre-Allocated* del BIOS.

Con 32 MB di memoria grafica, come sul Latitude 5285, un monitor esterno arriva
al massimo a 2560x1440 o 2560x1600 (anche 3440x1440): macOS scarta da solo i modi
più grandi e accende il più alto che il monitor offre fra quelli che ci stanno.
Il 4K (3840x2160), a 30 o a 60 Hz, si ha solo con 64 MB riservati, se il BIOS lo
permette.

**Portatili Kaby Lake (prova).** Con la HD 620 dei portatili (piattaforma
`59160000`, come il Latitude 5285) la live aggiunge da sola, insieme ai driver
Intel, i driver da portatile di Anathema (`M27_LAPTOP`: tastiera e touchpad,
batteria, alimentatore, coperchio) e l'audio Realtek ALC225 con IOAudioHDA
corretto. Se il portatile non ha una presa di rete supportata la guida propone
la rete «Wi-Fi» (itlwm e adattatori USB, vedi sotto). Tutto provato solo nel
simulatore, mai su un portatile vero.

**UHD 630 dei PC fissi Coffee Lake (prova).** Con la UHD 630 (per esempio i mini
PC per ufficio con i5-8500T o i7-8700T) la live usa i driver dello schermo Coffee
Lake con la piattaforma da fisso `3E9B0007`, tre uscite DisplayPort, e vuole
almeno 64 MB di memoria grafica riservata dal BIOS. Questi driver non accendono le
prese HDMI native della scheda madre: collega il monitor a una **DisplayPort**
(un monitor HDMI con un adattatore da DisplayPort a HDMI è a rischio:
[i limiti](limitazioni.md)). La guida lo ricorda quando il BIOS dice che c'è una
presa HDMI.

Servono Internet, circa 12 GB liberi nell'area di lavoro (sulla chiavetta
completa non ci stanno) e l'accettazione delle licenze Apple (AGREE). Le uscite
HDMI dei PC da fisso la live le ricava dal BIOS. Se c'è una scheda Ethernet Intel
adatta (I217, I218, I219, I210 e simili) si può aggiungere anche la **rete via
cavo** di Anathema, anch'essa sperimentale. Con una scheda Wi-Fi Intel fra la
7260 e la 8265 si può aggiungere il **Wi-Fi** con
[itlwm](https://github.com/OpenIntelWireless/itlwm): la guida chiede nome e
password della rete (WPA o WPA2) prima di installare e li scrive, in chiaro, solo
sul disco di macOS 27. La stessa scelta fa funzionare gli adattatori da USB a
Ethernet con chip Realtek (RTL8153, RTL8156) o ASIX (AX88179). Su macOS 27 non è
mai stato provato con una scheda vera. Con una Wi-Fi Intel 9260, 9560 (quella dei
NUC8), AX200, AX201, AX210 o AX211 la guida usa invece il driver Wi-Fi di
Anathema, insieme alla rete via cavo Intel: anche qui nome e password si
scelgono prima di installare (solo reti WPA2 o aperte; vanno negli argomenti di
avvio del disco); fino al riavvio si cambiano anche dal Terminale con
`sudo sysctl -w net.anxwifi.ssid="NOME" net.anxwifi.psk="PASSWORD"`. Provato solo
nel simulatore con una scheda finta; gli adattatori USB con questa scelta non
funzionano. Con «Togli i driver Intel» torna il
caricatore di prima; per cambiare un disco già scritto bisogna reinstallarlo.

**Metal, l'accelerazione grafica (prova).** Nel pulsante «Driver Intel» la live
propone per prima la scelta «con Metal»: prende da macOS 26 il driver Metal
della grafica trovata, lo adatta e lo mette nel disco quando si preme «Installa
su un disco». Servono altri 10 GB liberi e circa 1,6 GB di download in più, e un
processore con AVX2. **Su computer veri è stato provato due volte**: su un
NUC8 BE con UHD 620 (`3EA9`), dove va, e su un PC fisso con HD 530, dove macOS 27
dichiara «Metal 3»; che lì la scrivania sia
composta davvero con Metal è ancora da confermare.

| Grafica | Metal nel simulatore |
|---|---|
| Iris Plus 655 (`3EA5`) | macOS lo usa per la scrivania, 30 minuti senza errori |
| UHD 620 dei NUC8 (`3EA9`) | macOS lo usa per la scrivania, 40 minuti senza errori |
| UHD 630 dei PC fissi (`3E92`) | macOS lo usa per la scrivania, 40 minuti senza errori (monitor DisplayPort) |
| HD 530 (`1912`) | macOS lo usa per la scrivania, 40 minuti senza errori |
| HD 620 (`5916`) | macOS lo usa per la scrivania, anche con 32 MB riservati |
| tutte le altre della tabella (anche la UHD 630 `3E98` e `3E91`) | mai provato |

Il simulatore conta i lavori della scheda ma non mostra l'immagine: che la
scrivania si veda giusta si può sapere solo su un computer vero.

Se lo schermo resta nero o si blocca, rifai «Driver Intel» scegliendo «senza
Metal» e reinstalla. Il registro di Metal resta in macOS nel file
`/private/var/tmp/HMLMetal.log`: allegalo alla segnalazione. Le schede AMD e
NVIDIA non sono comprese.

**OpenGL accelerato Intel (sperimentale, facoltativo).** Dopo la scelta dei driver
la live chiede se aggiungere anche l'OpenGL accelerato: i programmi che usano
OpenGL disegnano con la grafica Intel invece che con il processore. Il driver
OpenGL di macOS 26 (Tahoe 26.7.3) non è un kext ma fa parte del sistema: la live
scarica a pezzi dal programma di installazione di Tahoe circa 1,7 GB, ricostruisce
il driver dalla cache delle librerie, lo firma e lo tiene pronto; lo copia nel
sistema di macOS 27 a ogni «Installa su un disco». Vale per tutte le grafiche della
tabella (è il driver dell'acceleratore KBL); è stato provato **solo nel simulatore**
(Iris Plus 655 e HD 530: renderer accelerato e contesti OpenGL 4.1 creati), mai su
un PC vero. Servono 10 GB liberi in più nell'area di lavoro e la licenza di macOS
Tahoe, compresa nell'AGREE; serve Internet anche con la chiavetta completa.
Insieme a Metal non è ancora stato provato. Se non riesce, i driver Intel restano
e macOS 27 parte lo stesso, senza OpenGL accelerato.

**La chiavetta completa.** C'è anche un modo senza area di lavoro e senza
Internet: il flusso `chiavetta-completa` su GitHub prende la copia personale e
la ISO e prepara un'immagine da scrivere con balenaEtcher. Contiene la live e,
in una partizione in più (`HML-MACOS27`), macOS 27 già pronto con gli
attrezzi per installarlo. Arriva in un archivio 7z cifrato con la password
`CHIAVE_PERSONALE`: si apre con 7-Zip, non con altri programmi. Si scrive
l'immagine sulla chiavetta (Etcher avvisa se è troppo piccola) e si avvia il PC
da lì. Parte Linux, si sceglie la lingua e la guida apre da sola la schermata di
Anathema con «Installa su un disco». Si sceglie l'SSD o il disco, e la live ci
scrive macOS 27 e il caricatore di Anathema e aggiunge la voce di avvio, come
sopra. Se è stata
preparata con `driver_intel`, ha già i driver Intel e Metal per tutte le schede
della tabella: la guida propone da sola quello del PC, senza scaricare niente.
La chiavetta resta com'è: con la stessa si può installare di nuovo.
Contiene software Apple: è solo per uso personale.

## Aggiornare Anathema in un macOS 27 già installato

Se hai installato macOS 27 con una chiavetta di prima (dalla 1.11 in poi), puoi portarlo alla versione di una chiavetta più nuova
**senza reinstallare**. File, programmi, password, impostazioni e Wi-Fi restano. Windows e gli altri sistemi sullo stesso disco
non vengono toccati.

Ti serve la **chiavetta completa** dell'ultima versione (quella con macOS 27 dentro), e devi usarla sul computer dove c'è quel
macOS 27. Prima fai una copia dei tuoi file importanti, come prima di ogni aggiornamento.

**Passo 1: i file di avvio (pochi minuti, più una prova)**

1. In macOS 27 scegli **Spegni** dal menu Apple. Poi accendi il computer dalla chiavetta.
2. Premi **F9** → «Aggiorna Anathema in un macOS 27 già installato». Nell'installatore grafico la voce è in **Strumenti**.
3. Scegli il disco. La chiavetta ti dice che versione c'è, che cosa cambia, oppure perché non si può fare.
4. Scegli «Aggiorna, con una partenza di prova». Prima viene salvata una copia sulla chiavetta.
5. Riavvia e lascia la chiavetta attaccata. Nel suo menu scegli **«Prova macOS 27 aggiornato»**. Se quella voce non c'è, fai
   partire macOS 27 dal disco.
6. Guarda se arrivi alla scrivania e se schermo, rete e audio vanno bene. Poi scegli **Riavvia** dal menu Apple, parti di nuovo
   dalla chiavetta e torna nella stessa voce.
7. Va tutto bene? Scegli «Sì, tieni la versione nuova». Qualcosa non va? Scegli «Torna alla versione di prima».

Se macOS si blocca durante la prova, tieni premuto il tasto di accensione finché il computer si spegne, e riaccendilo **senza**
chiavetta: torna da solo alla versione di prima.

**Passo 2: i file dentro macOS (5-20 minuti)**

Serve solo se quel macOS 27 viene da una versione diversa di Anathema, o se cambiano i pezzi della grafica Metal: in quel caso la
stessa voce te lo propone dopo il passo 1. Servono circa 8 GB liberi sul disco.

1. Nella stessa voce scegli «Aggiorna i file dentro macOS» e aspetta. Non spegnere e non staccare la chiavetta.
2. Riavvia, togli la chiavetta e usa macOS 27.
3. I file di prima restano da parte sul disco. Se qualcosa non va, dalla stessa voce torni indietro. Se dopo qualche giorno va tutto
   bene, scegli «Va tutto bene: libera lo spazio»: recuperi circa 6 GB, ma dopo non si torna più indietro.

**E se manca la corrente, o si stacca la chiavetta?** macOS 27 continua a partire, con i file di prima o con quelli nuovi, mai con
un miscuglio. Riparti dalla chiavetta e torna nella stessa voce: ti dice a che punto sei e continua da lì.

**Quando non si può fare:** macOS 27 installato con HackMate-Live 1.10 o prima, una versione di macOS diversa da quella della
chiavetta, un disco non spento bene (fai partire macOS, scegli Spegni e riprova), una chiavetta senza i driver di quel computer.
In tutti questi casi la chiavetta te lo dice e non scrive niente.

## Rimettere la partizione di avvio com'era

Quando F9 → «macOS 27 non parte? Torna a un processore» trova la partizione di
avvio (EFI) rovinata, prima di scrivere ne salva una copia sulla chiavetta
completa, nella cartella `copie-efi`. La copia resta lì anche a computer spento.
Per annullare la riparazione: avvia da quella chiavetta con il disco collegato,
menu **F9** → «Apri una shell di root», e scrivi

```sh
hml-rimetti-efi              # elenca le copie
hml-rimetti-efi NOME         # rimette quella, dopo una conferma
```

Scrive solo sulla partizione da cui viene la copia, dopo avere controllato che la
copia sia intatta, e alla fine rilegge. La partizione torna rovinata com'era:
serve a chi vuole provare un'altra strada. Non dare quelle copie ad altri:
possono contenere la password del Wi-Fi e file di Apple.

## Comandi per le prove (dalla shell di root)

Due comandi della live servono a raccogliere dati per le prove di macOS 27 sul
proprio PC. Si lanciano dal menu **F9** → «Apri una shell di root».

**`hml-cdclk-info`: il CDCLK e la memoria grafica (grafica Intel).** Legge, in
sola lettura, l'orologio del motore dello schermo lasciato dal BIOS (CDCLK) e la
memoria riservata alla grafica, e stampa solo numeri: niente file, niente rete.
Un monitor 4K a 60 Hz chiede almeno 594 MHz; il driver dello schermo di Apple non
alza il CDCLK e tiene quello che trova, quindi con 450 o 540 MHz il 4K si accende
a 30 Hz. Se i915 è caricato il valore è quello che usa Linux in quel momento: per
avere quello del BIOS si avvia la live con `modprobe.blacklist=i915`.

**4K a 60 Hz: l'argomento `hml-cdclk=1` (prova).** Con questo argomento di avvio
il nostro driver `HMLGraficaIntel` alza il CDCLK prima che parta il driver di
Apple (`hml-cdclk=540` per 540 MHz). Senza l'argomento non cambia niente. Nel
simulatore porta il NUC8 a 3840x2160 a 60 Hz; **su un PC vero non è mai stato
provato**: il cambio avviene con lo schermo acceso e potrebbe dare un attimo di
nero o peggio. Serve solo per il 4K a 60 Hz su DisplayPort o HDMI 2.0 (sul NUC8);
con un'uscita HDMI 1.4, come quella di molte schede madri con HD 530, il 4K resta
comunque a 30 Hz. Per provarlo **una volta sola** (alla partenza dopo il
caricatore torna da solo agli argomenti di sempre), con il disco di macOS 27
collegato e la sua partizione EFI al posto di `/dev/sdX1`:

```sh
mount /dev/sdX1 /mnt
printf '%s hml-cdclk=1\n' "$(tr '\n' ' ' < /mnt/anathema/xargs.txt)" > /mnt/anathema/xargs-try.txt
umount /mnt
```

Se va bene, lo stesso argomento si aggiunge a `xargs.txt` per renderlo fisso.

**`hml-salva-vbios`: la VBIOS di una scheda AMD, solo cifrata.** Per le prove
dei driver AMD di macOS 27 (per esempio con una RX 570 o 580) serve a volte la
VBIOS della scheda. Il comando la legge (dalla ROM della scheda, dalla copia di
amdgpu o dalla tabella ACPI VFCT), dice se macOS la accetterebbe e la salva
**solo cifrata** con una chiave personale di almeno 12 caratteri, chiesta senza
mostrarla, sulla chiavetta o sul disco che indichi:

```sh
mount /dev/sdX1 /mnt          # una chiavetta o un disco tuo
hml-salva-vbios -o /mnt
umount /mnt
```

Il comando non usa la rete: il file `PERSONALE-cifrato-vbios-....rom.aes`
resta solo dove l'hai salvato. **La VBIOS di un PC vero non va mai pubblicata né
caricata da nessuna parte**, nemmeno cifrata in un posto pubblico. Per riaprirla:
`openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in FILE.rom.aes -out vbios.rom`.

## Modalità assistita: farsi seguire a distanza

Se qualcuno di cui ti fidi ti sta aiutando, può seguire dalla sua console web
quello che succede sul tuo computer. Serve Internet.

1. Quando Internet funziona premi «Assistenza» nel passo Internet, oppure menu
   **F9** → «Modalità assistita». Se la guida chiede un indirizzo, te lo dà chi
   ti aiuta.
2. Compare un **codice** di 16 caratteri, nuovo ogni volta. Dettalo a chi ti
   aiuta e a nessun altro.
3. Quando la persona entra, la guida ti chiede se accettarla. Prima del tuo sì
   non parte nessun dato.

Chi ti assiste vede il rapporto dell'hardware, i dischi (nomi, dimensioni ed
etichette), i registri con gli errori e lo schermo di HackMate e di Stambha. Può
farti comparire un messaggio e chiederti di aprire un passo o uno strumento:
**ogni volta decidi tu**. Da sola non può scrivere su un disco, usare una shell o leggere
i tuoi documenti; cancellazioni, password e licenze restano alla tua tastiera.

**Il controllo completo** è un permesso a parte, spento finché non scrivi «ACCETTO».
Con quello chi ti assiste può eseguire **qualsiasi comando** come amministratore:
copiare i tuoi file, cambiare impostazioni, cancellare dischi. Accettalo solo se ti
fidi di quella persona e hai una copia dei tuoi dati. Un riquadro ti mostra ogni
comando con la risposta; per quelli lunghi o riconosciuti come pericolosi la guida
chiede ancora. Si spegne con «Togli il controllo completo», con F10, a fine
collegamento e quando si apre un altro passo. Un comando eseguito come amministratore
può però resistere: **da quando hai acceso il controllo completo, l'unica
interruzione sicura è spegnere il computer o staccare la rete.**

Numeri di serie, indirizzi di rete, nome del Wi-Fi e password vengono tolti dai testi
prima di spedire; i file copiati con il controllo completo partono invece come sono. **F10** interrompe il collegamento; allo spegnimento non resta nulla.

### HackMate Assistenza: aiuto a distanza da macOS 27

È la stessa assistenza, ma dentro il macOS 27 installato con Anathema: serve a capire
perché mancano grafica, audio o rete, o perché qualcosa si è chiuso, senza riavviare
dalla chiavetta.

**È spenta finché non la apri.** Non parte da sola, non lascia programmi accesi e non
apre porte verso l'esterno. Chiudendo la finestra finisce tutto.

1. Apri **Applicazioni** e fai doppio clic su **HackMate Assistenza**.
2. Premi «Collega» e detta il **codice** a chi ti aiuta. È nuovo ogni volta. Se la
   finestra chiede un indirizzo, te lo dà chi ti aiuta.
3. Quando la persona chiede di entrare, premi «Fai entrare» solo se la conosci e la
   stavi aspettando.

**Se il mouse non va**, basta la tastiera: Comando-Spazio, scrivi `HackMate Assistenza` e
premi Invio per aprirla. Nella finestra **Tab** passa da un pulsante all'altro e **Spazio**
lo preme. Pagina giù scorre un testo lungo. Per dire sì serve sempre Spazio: Invio non
accetta mai niente. **Con VoiceOver** vale la stessa strada: «Fai entrare» e «Accetta» si
premono solo con il mouse o con Tab e Spazio, non con il comando «premi» di VoiceOver; gli
altri pulsanti sì. Con VoiceOver acceso non è stato ancora provato.

**Che cosa vede chi ti aiuta.** Solo controlli in lettura da un elenco fisso: versione
di macOS, processori, driver caricati, grafica e Metal, audio, rete, USB, spazio,
programmi che si sono chiusi male e registri di sistema. Appena entra riceve un rapporto con
queste informazioni. Numeri di serie, indirizzi di rete, nomi delle reti e nome utente
vengono tolti prima. Non vede lo schermo né i tuoi documenti.

**Il controllo completo** è a parte, e si accende solo se scrivi «ACCETTO». È come dare le
chiavi del Mac: chi ti aiuta può vedere, cambiare e cancellare i tuoi file. Accetta solo
se ti fidi davvero.

- Partono senza chiedere solo i comandi di un elenco che legge e basta. Per ogni altro
  comando, e per ogni copia di file, devi dire sì. I comandi compaiono nella finestra.
- Questi avvisi aiutano contro gli sbagli, ma non fermano chi vuole fare danni.
- **Non scrivere mai la password in una finestra che compare da sola.** Scrivila solo se hai
  appena letto nella finestra dell'assistenza un comando che comincia con `sudo` e sei
  d'accordo.
- Non si accende finché per entrare in macOS usi la password proposta dalla guida, che è
  pubblica e uguale per tutti: cambiala in Impostazioni di Sistema, Utenti e gruppi. Il
  programma prova solo quella. Controlli e rapporto restano.
- Si spegne se chiudi, copri o riduci la finestra, se lo schermo si blocca, o con «Togli il
  controllo».

**Una chiavetta non compare?** Con Anathema macOS 27 non avvisa se non riesce a leggerla. Il
controllo «USB», che è anche nel rapporto, dice se è stata vista ma ha un formato che non si
legge, e quale; se è stata vista ma macOS non l'ha aperta; oppure se non è stata vista
affatto. Se macOS ti propone di inizializzarla,
non farlo: cancella tutto.

**Senza Internet** premi «Salva un rapporto»: il file finisce in
`/Utenti/Condivisa/HackMate` (in inglese `/Users/Shared/HackMate`) e puoi copiarlo su
una chiavetta.

**Se macOS 27 è già installato**, l'app si aggiunge senza reinstallare. Basta che stia
in Applicazioni:

- **Con Internet.** In macOS 27 apri Terminale e incolla questa riga, che la prende da
  questo progetto:

  ```sh
  cd /Applications && curl -fL https://github.com/secur-hub/HackMate-Live/archive/refs/tags/v1.13.tar.gz | tar -xz --strip-components 11 "*/nel-disco/assistenza/radice/Applications/HackMate Assistenza.app"
  ```

- **Con la chiavetta di HackMate-Live.** Inseriscila con macOS 27 acceso. Se si apre il disco
  `HACKMATE_LIVE`, trascina **HackMate Assistenza** in Applicazioni. Su qualche computer
  potrebbe non comparire: usa uno degli altri due modi.
- **Con un'altra chiavetta.** Avvia HackMate-Live, inserisci una seconda chiavetta FAT32 o
  exFAT, premi **F9** → «Assistenza per un macOS 27 già installato: copiala su una
  chiavetta». Poi, da macOS 27, apri la cartella `HackMate-macOS` e trascina
  **HackMate Assistenza** in Applicazioni.

## Tasti utili

| Tasto | Cosa fa |
|---|---|
| Frecce, Tab | spostarsi; ↑ ↓ scorrono il testo quando è più lungo dello schermo |
| Invio | confermare |
| **F2** | cambiare tastiera |
| **F10** | interrompe la modalità assistita |
| **F9** | menu: modalità assistita, copia dell'assistenza per macOS 27, ricomincia, lingua, avvia subito HackMate o Stambha, rapporto per Anathema, shell, riavvia, spegni |
| Ctrl+Alt+F2 | una shell di root su un'altra console (Ctrl+Alt+F1 per tornare) |

## Se qualcosa non va

- **Schermo nero dopo il menu** → riavvia e scegli «Schermo nero? Solo testo».
- **Internet non funziona** → usa un cavo; in alternativa un telefono
  Android collegato via USB con «Tethering USB» attivo. Le reti con pagina
  di accesso (hotel) e quelle aziendali con nome utente non sono supportate.
- **La chiavetta non compare nell'elenco** → prova un'altra porta USB
  (meglio una porta posteriore/USB 2.0). Le schede SD nei lettori interni
  compaiono, ma HackMate non le usa: serve una chiavetta o un lettore USB.
  Per salvare un rapporto vanno bene anche loro; una chiavetta vuota (mai
  formattata) o con solo Linux o Mac compare con il motivo: formattala
  FAT32 o exFAT da un altro computer.
- **macOS 27 (Anathema) non mostra una chiavetta o un disco USB** → con lo schermo
  bloccato macOS rifiuta le chiavette nuove: sbloccalo prima di infilarle. Se l'avevi già
  infilata, toglila e rimettila. macOS non avvisa nemmeno quando un disco non è leggibile. Apri Utility Disco → Vista → «Mostra tutti i
  dispositivi»: se c'è, è il formato che non va. Usa FAT32 o exFAT; NTFS, dischi Mac
  cifrati di vecchio tipo e partizioni Linux (anche quella di questa chiavetta) non si
  aprono. **Non premere mai «Inizializza»**: cancella tutto. Se non c'è nemmeno lì,
  prova un'altra porta, senza hub, oppure accendi il computer con la chiavetta già
  inserita in quella presa: dalla 1.13 il caricatore se la ricorda. [I
  dettagli](limitazioni.md).
- **HackMate si chiude con un errore** → la guida ricompare e propone di
  riprovare o di tornare alla versione di HackMate inclusa nella ISO.
- **Stambha non si scarica o non parte** → compare un menu: riprova
  (controlla Internet) o torna alla guida. Se l'impronta del file non
  coincide con quella pubblicata, il file non viene usato.
- **Per chi vuole indagare** → i registri sono in `/var/log/`:
  `hackmate-launcher.log`, `hml-gui.log`, `hml-guide.log`,
  `hml-hackmate.log`, `hml-stambha.log`.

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
| `hml.nofix` | non fare le correzioni automatiche della chiavetta dopo HackMate |
| `hml.noupdate` | non aggiornare HackMate all'avvio: usa la versione inclusa |
| `hml.stambha=0.6.5` | strada per macOS 27: usa questa versione di Stambha invece dell'ultima; `beta` prende l'ultima beta |
| `hml.wait=90` | secondi di attesa massima della chiavetta di avvio (predefinito 45) |
| `hml.shell` | apre una shell nell'initramfs, prima di avviare il sistema |
| `hml.serial` | shell di root sulla porta seriale `ttyS0` (collaudo in macchina virtuale) |
