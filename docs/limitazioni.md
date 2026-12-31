[English](limitations.md) · **Italiano**

# Limitazioni note

Questo documento elenca con franchezza cosa HackMate-Live **non** fa, cosa
non è stato possibile verificare e dove conviene fare attenzione.

## Cosa è stato verificato e cosa no

Il progetto è stato sviluppato e collaudato in un ambiente senza hardware
fisico: tutte le prove sono state fatte in **QEMU con emulazione software**
(senza KVM).

Verificato in macchina virtuale:

- build completa e ripetibile della ISO (circa 580 MB);
- avvio **UEFI** (OVMF) da CD: menu grafico di GRUB, initramfs, copia in
  RAM, OpenRC, sessione grafica (cage + foot su `simpledrm`), procedura
  guidata, sonda hardware, avvio di HackMate e ritorno alla guida;
- avvio **Legacy BIOS** (SeaBIOS): kernel, initramfs, OpenRC, ripiego
  automatico sulla console di testo quando manca un framebuffer;
- ripiego automatico da grafica a testo quando la sessione grafica non
  parte (provato davvero: nella prima build mancava `seatd`);
- sonda hardware: oltre 200 test automatici su alberi `/sys` e `/proc` simulati
  di cinque macchine di riferimento, più l'esecuzione reale nella VM;
- versione di macOS consigliata e controllo dei kext: test automatici
  sulle macchine simulate; confronto, combinazione per combinazione, tra
  l'elenco delle versioni calcolato dalla sonda e quello di HackMate; e una
  prova con kext veri, estratti dal codice di HackMate dagli archivi
  originali (Lilu, VirtualSMC, WhateverGreen, AppleALC, IntelMausi e altri):
  la guida ha riconosciuto quelli presenti e segnalato quelli il cui
  download non era riuscito. Nella macchina virtuale, dalla ISO: il
  riquadro con la versione consigliata, la riga indicata nel promemoria e
  la schermata finale con una chiavetta di prova preparata a mano (stessa
  struttura di quella di HackMate, cartelle dei kext vuote), una volta
  completa e una volta senza il kext della scheda di rete;
- strada per macOS 27: il controllo dei requisiti di Stambha e la stima
  della velocità attesa (test automatici sulle macchine simulate; la stima
  è stata vista anche nella ISO, dando alla sonda i dati di un portatile
  simulato), le schermate della guida nella
  macchina virtuale (riquadro dei requisiti, scelta della strada,
  chiavetta, promemoria, messaggio quando il download non riesce), e – su un
  sistema Alpine identico a quello della ISO, collegato a Internet – il
  download dell'ultima versione di Stambha, la verifica dell'impronta
  SHA-256 e l'avvio del suo strumento (`stambha --version`, `--help`);
- riuso della chiavetta di avvio come destinazione di Stambha: macchina
  virtuale avviata da una chiavetta USB virtuale da 16 GB, sistema in
  memoria. La guida ha proposto quella chiavetta, Stambha 0.6.5 (scaricato
  e verificato dalla guida) l'ha accettata e ha chiesto «Erase sda?»; dopo
  il sì ha cercato l'elenco delle versioni di macOS. La chiavetta è stata
  poi cancellata, ripartizionata e formattata a mano mentre il sistema
  continuava a funzionare dalla memoria, e la guida è ricomparsa
  regolarmente.

**Non** verificato, perché qui non era possibile:

- **avvio su computer reali** (schede video, tastiere, chiavette, firmware
  UEFI di marca): la scelta di `nomodeset` + `simpledrm` è la più
  conservativa possibile, ma solo l'uso reale può confermarla;
- **Wi-Fi reale**: il codice che pilota `wpa_supplicant` è stato provato
  solo nella logica (analisi dei risultati, derivazione della chiave), non
  con una scheda vera;
- **download e scrittura di HackMate** (OpenCore, kext, Recovery di macOS,
  formattazione della chiavetta): la macchina virtuale di prova non aveva
  accesso a Internet. HackMate è stato avviato fino alle prime schermate;
- **tempi di avvio reali**: in emulazione software l'avvio richiede circa
  2 minuti; su hardware reale la stima è 20-40 secondi (il kernel e la
  copia in RAM di 390 MB da una chiavetta USB 3 richiedono pochi secondi,
  OpenRC ha le dipendenze precalcolate), ma è una **stima, non una misura**;
- **letture a basso livello su hardware reale** (MSR 0xE2 per CFG Lock,
  variabili EFI, codec audio dietro driver SOF): verificate solo con file
  simulati;
- **creazione della chiavetta di Stambha e avvio di macOS 27**: qui non
  c'erano né una chiavetta vera né un computer adatto, e lo strumento di
  Stambha deve scaricare l'elenco delle versioni (api.ipsw.me) e i file da
  Apple, che dall'ambiente di prova non erano raggiungibili: Stambha
  scarica prima di cancellare, quindi si è fermato lì, a chiavetta
  intatta. Che Stambha, avviato da
  HackMate-Live, scriva una chiavetta funzionante è quindi **da
  confermare sul campo**. Lo stesso vale per il riconoscimento, a
  chiavetta finita, dei suoi file di avvio (`EFI/stela/...`): è ricavato
  dal codice di Stambha 0.6.5, non da una chiavetta vera.

## Limiti di HackMate-Live

- **Solo x86_64.** Niente ARM, niente 32 bit.
- **Memoria**: sotto i 3 GB di RAM il sistema non viene copiato in memoria
  e la chiavetta di avvio deve restare inserita (serve una seconda
  chiavetta come destinazione). Sotto i 2 GB il download di macOS (700 MB,
  tenuto in RAM) può non starci.
- **Nessuna persistenza**: tutto vive in RAM. Allo spegnimento si perde
  ogni cosa tranne ciò che è stato scritto sulla chiavetta di destinazione (e
  le copie della partizione EFI sulla chiavetta completa).
  È una scelta: nessuno stato da corrompere, nessun dato lasciato in giro.
- **Secure Boot**: la ISO non è firmata. Va disattivato nel BIOS (per
  macOS va disattivato comunque).
- **Ventoy e simili**: non garantito. L'initramfs cerca un supporto con
  etichetta `HACKMATE_LIVE`; scrivi la ISO direttamente sulla chiavetta
  (Rufus in modalità DD, balenaEtcher, `dd`).
- **Schede SD in lettori interni**: non utilizzabili come destinazione,
  perché HackMate elenca solo dispositivi con trasporto USB.
- **Wi-Fi**:
  - le schede senza driver libero (alcune Broadcom) o il cui firmware non
    è incluso non funzionano: usa il cavo o il tethering USB di un
    telefono Android;
  - reti aziendali/universitarie con nome utente (802.1X/EAP, eduroam) e
    reti con pagina di accesso (hotel) non sono supportate;
  - il tethering USB dell'iPhone non è supportato (richiederebbe
    `usbmuxd`).
- **Firmware inclusi**: solo quelli delle schede di rete più diffuse
  (Intel, Realtek, Atheros, MediaTek, Broadcom cablate). I driver video
  nativi AMD/NVIDIA sono stati tolti per contenere le dimensioni: lo
  schermo usa il framebuffer del firmware, che basta per un'interfaccia a
  caratteri. La voce «Driver video nativi» serve quindi quasi
  solo alle schede Intel.
- **Lingua**: la guida è in italiano e in inglese (scelta all'avvio);
  HackMate è in inglese (ha anche spagnolo, portoghese e cinese, ma il
  carattere incluso non contiene gli ideogrammi). La guida fornisce un
  promemoria schermata per schermata. La traduzione inglese è stata
  verificata con i test automatici e in macchina virtuale, non da un
  madrelingua.
- **Dimensione**: circa 580 MB. Più dei 150-200 MB di una Alpine minimale
  perché il terminale grafico porta con sé Mesa e LLVM (dipendenze di
  wlroots anche quando il disegno è solo software), perché sono inclusi i
  firmware Wi-Fi e, dalla 1.10, i kext e OpenCore già pronti per HackMate
  (circa 150 MB). Resta sotto il limite di 600-700 MB della specifica.

## Limiti che vengono da HackMate

HackMate-Live avvia HackMate, non lo sostituisce.

- **Compatibilità hardware con macOS**: è quella che è. Schede NVIDIA
  recenti, molti Wi-Fi, alcuni SSD (Samsung PM981/PM991, Micron 2200S) e
  parecchi portatili non funzionano o funzionano a metà. La guida lo dice
  prima di iniziare, quando riesce a riconoscerlo.
- **Versioni di macOS**: con HackMate si arriva fino a **macOS Tahoe
  (26)**, l'ultima versione che Apple ha pubblicato per processori Intel.
  macOS 27 e successivi esistono solo per i Mac con Apple Silicon: non si
  possono installare con HackMate né con altri metodi basati su OpenCore.
  Per macOS 27 c'è la strada sperimentale con Stambha (vedi sotto). Le
  versioni disponibili e i requisiti di ciascuna sono in
  [Come usare](come-usare.md#quale-versione-di-macos).
- **Aggiornamento automatico**: all'avvio HackMate viene aggiornato da
  GitHub all'ultima versione del ramo `main`. È ciò che fa anche HackMate
  da solo, e permette di usare una ISO vecchia con un HackMate recente; ma
  significa eseguire codice più nuovo di quello che era nella ISO al
  momento della build. Se la nuova versione non parte, la guida propone di
  tornare a quella inclusa; con `hml.noupdate` l'aggiornamento non avviene.
- **Kext già nella chiavetta**: i kext e OpenCore che HackMate scarica da
  GitHub sono già nella sua cache, presi al momento della build. HackMate
  prova comunque le versioni più recenti; se la rete cade o GitHub risponde
  "rate limit" (60 richieste l'ora senza account), usa quelli inclusi, che
  possono essere di qualche settimana più vecchi.
- **Kext storici (cartella `kext-extra`)**: alcuni kext che HackMate
  conosce non si scaricano più da nessuna parte (per esempio quelli di
  RehabMan, cancellati da Bitbucket). Le copie recuperate e controllate
  sono nella cartella `kext-extra` della chiavetta, con un `LEGGIMI.txt`.
  HackMate non le usa da solo: se il controllo finale della guida segnala
  che ne manca uno, la guida dice quale zip copiare a mano.
- **Correzioni automatiche**: provate su una EFI preparata da HackMate. Sul
  Dell Latitude 5285, con le stesse impostazioni messe a mano, si apre
  l'installazione di Sequoia; macOS installato, Wi-Fi, tastiera, touch,
  porte USB e accelerazione grafica sono ancora da verificare.
- **Schermate in inglese e non sempre lineari**: l'elenco delle chiavette
  di HackMate non si aggiorna da solo (per questo la guida fa scegliere la
  chiavetta *prima*), e la conferma finale richiede di scrivere una frase
  con `/`, scomoda con alcune tastiere (la guida ricorda come si scrive).
- **Dati inviati**: HackMate contatta GitHub (aggiornamenti, statistiche
  pubbliche del progetto) e i server Apple (download della Recovery).
  All'avvio chiede se condividere un riepilogo dell'hardware con il suo
  database pubblico: si può rispondere di no senza perdere nulla.
  HackMate-Live di suo non invia nulla: fa solo una connessione di prova a
  GitHub e ad Apple per verificare che Internet funzioni.
- **DNS di riserva**: oltre ai DNS del router, la live usa come riserva
  quelli pubblici di Cloudflare (1.1.1.1), Quad9 (9.9.9.9) e Google
  (8.8.8.8), fino a tre server in tutto. Così un router che risponde a
  singhiozzo non fa fallire i download ("[Errno -3] Try again"). Le stesse
  richieste di nomi possono quindi arrivare anche a questi servizi.

## Limiti della strada per macOS 27 (Stambha)

HackMate-Live scarica e avvia [Stambha](https://github.com/garvitsurana271/stambha),
non lo sostituisce e non lo modifica.

- **È sperimentale, per dichiarazione dei suoi autori**: «può non avviarsi
  sul tuo hardware ed è più lento di un vero Mac». HackMate-Live non lo
  rende né più veloce né più compatibile.
- **Non collaudato qui fino in fondo** (vedi sopra): la creazione della
  chiavetta e l'avvio di macOS 27 sono da confermare su hardware reale.
- **Il controllo dei requisiti è una fotografia di Stambha 0.6.7**
  (dicembre 2026), ricavata dalla sua documentazione e dalle tabelle del
  suo codice: schede video NVIDIA e AMD per ID PCI, grafica integrata
  «sperimentale», Wi-Fi supportati. Stambha cambia in fretta: una versione
  successiva può supportare hardware che qui risulta «non adatto», o il
  contrario. L'esito è un'indicazione, non una garanzia: «requisiti
  soddisfatti» non promette che macOS 27 si avvii. La guida lascia
  proseguire anche con esito «non adatto», dopo una conferma.
- **La velocità attesa è una stima, non una misura.** Nessuna prova di
  velocità è stata fatta: l'indicazione nasce da ciò che Stambha stesso
  dichiara (usa AVX2 quando c'è, consiglia 16 GB, la grafica integrata
  prende in prestito la RAM) e da regole generali (pochi core, disco
  meccanico). Le soglie sono una scelta di HackMate-Live, non di Stambha.
  Non tiene conto della frequenza del processore né del modello preciso
  della scheda video: due computer con la stessa indicazione possono
  andare in modo diverso.
- **Spazio non allocato**: la sonda calcola il più grande intervallo libero
  tra le partizioni di ogni disco leggendo `/sys/block`. Non vede lo
  spazio libero *dentro* una partizione (quello va liberato riducendola) e
  non è stata provata con dischi reali.
- **Serve Internet due volte**: per scaricare Stambha (circa 35 MB, da
  GitHub) e poi perché Stambha scarica i file di macOS da Apple. Senza
  rete questa strada non parte.
- **Strumento compilato per glibc**: gira su Alpine grazie a `gcompat`,
  `libgcc` e a una libreria di una funzione (`config/glibc-shim.c`).
  Provato con le versioni 0.6.5, 0.6.6, 0.6.7-beta.3 e 0.6.7; se una versione futura richiedesse altre
  funzioni di glibc non partirebbe, e HackMate-Live lo dice invece di
  proseguire («Questa versione di Stambha non parte»). In quel caso
  `hml.stambha=0.6.5` permette di tornare a una versione che funziona.
- **Solo il programma di installazione «Online»**: quello «Offline» copia
  circa 18 GB di macOS sulla chiavetta passando dalla cartella
  dell'utente, che nel sistema live è la RAM. La guida preseleziona
  «Online».
- **Nessuna copia inclusa**: se GitHub non è raggiungibile non c'è una
  versione di riserva nella ISO.
- **Wi-Fi per l'installazione**: la guida non lo configura. Con il cavo
  non serve altro; per installare via Wi-Fi la rete si sceglie nel menu di
  avvio di Stambha (tasto W).
- **Assistenza**: i problemi di avvio o di installazione di macOS 27 vanno
  segnalati a Stambha, non a HackMate o a HackMate-Live.

## Limiti del consiglio sulla versione e del controllo dei kext

- **La versione consigliata è un consiglio, non una garanzia.** Dice qual è
  la versione più recente senza limiti *noti* per l'hardware riconosciuto;
  non può sapere se quel particolare modello di portatile o di scheda madre
  ha altri problemi. I limiti applicati sono quelli documentati dalle guide
  Dortania alla data di questa versione: se la comunità trova un rimedio
  (per esempio per l'audio in Tahoe) il consiglio resta prudente finché non
  viene aggiornato.
- Il consiglio dice quale versione **non aggiunge limiti**, non che tutto
  funzioni: un componente che macOS non supporta in nessuna versione (per
  esempio un codec audio senza configurazione pronta) resta segnalato a
  parte nei controlli. Una versione più recente di quella consigliata resta
  installabile: funzionerà con il limite indicato.
- L'elenco delle versioni viene da HackMate. Se HackMate non è importabile
  la sonda usa una copia delle sue regole, che un test tiene allineata; tra
  un aggiornamento di HackMate e il successivo di HackMate-Live le due
  possono differire.
- **Il controllo dei kext dice se un file c'è, non se funziona.** Controlla
  che sulla chiavetta ci sia la cartella del kext con il suo `Info.plist`;
  non verifica che sia la versione giusta per il macOS scelto né che
  `config.plist` lo carichi nel modo corretto.
- Copre i componenti che la sonda riconosce (rete cablata, Wi-Fi e
  Bluetooth Intel e Broadcom, audio, scheda video, tastiera e touchpad dei
  portatili, batteria, NVMe, USB). Per ciò che non riconosce non segnala
  nulla: l'assenza di avvisi non prova che ci sia tutto.
- La guida **non scarica kext e non modifica la chiavetta**: quando ne
  manca uno, il rimedio è ripetere la preparazione con HackMate.
- La versione di macOS scelta viene letta dalla cronologia che HackMate
  tiene in `~/.hackmate/history`: se HackMate cambia quel formato, la guida
  smette semplicemente di mostrare quel confronto.
- Non provato con una chiavetta scritta davvero da HackMate su un PC reale.

## Limiti dell'audio sperimentale per Tahoe (IOAudioHDA)

- **IOAudioHDA è nuovo e poco provato.** Pubblicato il 13 dicembre 2026,
  provato dal suo autore su quattro computer (tre con Tahoe). Su un chip
  che non conosce l'audio può non funzionare, e un driver del kernel può
  anche impedire l'avvio: per questo c'è sempre «Rimetti AppleALC».
- **Versione fissa.** HackMate-Live scarica la 1.0.3 e ne controlla
  l'impronta; una versione successiva arriva con un aggiornamento di
  HackMate-Live, non da sola.
- **È l'unico caso in cui la guida modifica la chiavetta**, e solo dopo una
  conferma. La configurazione originale di HackMate resta salvata sulla
  chiavetta finché non la rimetti.
- **Se HackMate rifà la preparazione**, la configurazione nuova è di nuovo
  con AppleALC: la proposta ricompare.
- Verificato con test automatici (anche sulla configurazione generata dal
  codice vero di HackMate) e in macchina virtuale su una chiavetta di
  prova; **non provato su un PC reale con Tahoe**: l'audio vero non si può
  sentire qui.

## Limiti dell'interfaccia grafica e dell'installatore grafico (dalla 1.14)

- **Mai provati su un PC vero.** L'interfaccia grafica, l'installazione automatica
  e l'installatore grafico sono stati provati solo in macchina virtuale (QEMU),
  nella live vera ma con un computer finto e con la scrittura del disco finta.
  L'installazione accanto agli altri sistemi è stata provata fino alla scrivania di
  macOS 27, sempre in QEMU, su dischi Windows, macOS e Linux finti.
- **La pagina si disegna senza accelerazione** (WebKitGTK, anche con `nomodeset`):
  su un PC vecchio può essere lenta. Se non parte, si resta nella guida testuale,
  che fa tutto quello che fa la grafica.
- **Alcune cose restano nella guida testuale**: la costruzione di macOS 27 sul
  disco (quando non è già pronto sulla chiavetta), la preparazione di una
  partizione EFI nuova e il controllo completo dell'assistenza.
- **Metal acceso di base** dove la scrivania con Metal è stata vista, anche solo
  nel simulatore (per esempio la UHD 630 `3E92`): si spegne in «Impostazioni
  installazione».
- **Accanto agli altri sistemi**: solo dischi GPT; con BitLocker Windows può
  chiedere la chiave di ripristino; niente RAID/RST né dischi a settori da 4K. Un
  aggiornamento di Anathema che riscrive `\EFI\BOOT\BOOTX64.EFI` non troverebbe il
  caricatore in `\anathema\`.
- **Terminale**: è una shell di root, i comandi possono cancellare dati.
  **«Apri il disco di macOS»** usa apfs-fuse in sola lettura: mai provato con un
  macOS installato su un PC vero (volume sigillato); un disco cifrato con FileVault
  non si apre. La scrittura (con la parola SCRIVI) cambia un file alla volta e solo
  nei volumi che lo strumento accetta.
- **La voce nel menu di avvio** si chiama «macOS 27 Golden Gate» per i dischi
  installati con la 1.14; quelli installati prima restano «macOS 27 (Anathema)».
- **La ISO è più grande** (circa 665 MB invece di 610) per il motore della pagina
  grafica e per apfs-fuse.

## Limiti della costruzione di Anathema sul disco fisso

- **È ricerca.** Anathema stesso dichiara che su PC reali è arrivato alla
  scrivania solo in pochi casi; il disco USB che la live scrive è una prova di
  avvio, non un sistema da usare.
- **Il disco USB contiene il sistema già installato**, avviato da lì: non c'è
  l'installazione sul disco interno, perché l'app di installazione di Anathema
  si costruisce ancora su Mac.
- **I driver di Anathema sono compilati su Linux** (opzione `M27_KEXT_LINUX`):
  il progetto dice che non è ancora dimostrato che siano equivalenti a quelli
  fatti su Mac.
- **Due correzioni nostre al codice ufficiale**, finché non le accolgono:
  il `Cargo.lock` di m27src (rimasto indietro dopo il loro aggiornamento #80)
  e la lettura a pezzi dell'immagine Apple (senza, l'estrazione esaurisce la
  memoria anche con 15 GB). Sono nella cartella `anathema/` e spiegate lì.
- **Driver grafici Intel: due PC veri.** Su un NUC8 BE con UHD 620 (`3EA9`)
  scrivania e Metal vanno. Su un PC fisso con HD 530 (Z270)
  macOS 27 parte con il driver Intel, riconosce il monitor e dichiara Metal 3;
  che la scrivania sia davvero composta con Metal è ancora da confermare. NUC8
  con Iris Plus 655 e HD 620 dei portatili solo in un simulatore scritto da noi, anche con 32 MB di
  memoria riservata; HD 630 da fisso e portatili Skylake nemmeno lì, e lo schermo
  può restare nero. Sui portatili le uscite HDMI esterne non sono adattate.
  Metal (accelerazione grafica) è una prova: nel simulatore compone la
  scrivania sull'Iris Plus 655, sulla HD 530 e sulla HD 620 (anche con 32 MB),
  sulle altre schede mai provato.
- **Portatili Kaby Lake (Latitude 5285): solo nel simulatore.** HD 620 con
  Metal, audio ALC225, Wi-Fi Intel con itlwm, adattatori di rete USB e driver da
  portatile (`M27_LAPTOP`) sono stati provati solo nel nostro simulatore, che
  imita il Latitude: manca il Latitude vero. Non sono ancora provati il pannello
  interno (eDP), batteria e coperchio (QEMU non li ha), tastiera e touchpad I2C,
  la scheda Wi-Fi 8265 vera (nel simulatore itlwm si carica senza scheda) e una
  porta USB-C vera con il suo adattatore. Il microfono della presa combinata non
  è dichiarato dal BIOS e non c'è.
- **NUC8 della serie BE con UHD 620 (`3EA9`): provato su un PC vero, uno solo.**
  Vanno scrivania, Metal (la scheda si presenta come UHD 630, `3E9B`), rete col
  cavo (I219-V), audio (ALC233/235 con IOAudioHDA) e tutti i processori, per oltre
  15 minuti di uso. Non provati: Wi-Fi (la 9560 con il driver di Anathema solo nel
  simulatore, con una scheda finta), audio HDMI, sospensione, OpenGL, monitor 4K.
  Una chiavetta in formato Mac OS Esteso non si è letta: la causa non è ancora
  nota (vedi «Chiavette e dischi USB» qui sotto). Il driver Wi-Fi di Anathema va a
  54 Mb/s, solo con reti WPA2 o aperte, senza Bluetooth, e **non** fa funzionare
  gli adattatori di rete USB (quelli vanno solo con la scelta itlwm). La memoria
  riservata dal BIOS (DVMT) deve essere di almeno 64 MB.
- **UHD 630 dei PC fissi Coffee Lake (`3E92`, `3E98`, `3E91`): solo nel simulatore.**
  Mai provata su un PC vero; nel simulatore Metal compone la scrivania solo con la
  `3E92` e con un monitor DisplayPort. I driver non accendono le prese HDMI della
  scheda madre: il monitor va su una DisplayPort. **Un monitor HDMI attaccato a una
  DisplayPort con un adattatore è a rischio**: nel simulatore, con le informazioni di
  un monitor HDMI (colori YCbCr), il driver le rifiuta su DisplayPort e WindowServer si
  ferma. Memoria riservata dal BIOS (DVMT) di almeno 64 MB.
- **Un solo processore: WindowServer a volte si ferma.** Con la versione
  di Anathema usata fino alla 1.12 (`d7a1104`) e un solo processore WindowServer a volte si
  ferma poco dopo l'avvio e lo schermo resta fermo: nel simulatore circa una
  volta su due. Dalla 1.13 la guida propone di installare con tutti i
  processori; su un disco già installato c'è il pulsante «Processori» → «Prova
  con tutti i processori» (una sola partenza; se va bene la si rende fissa).
- **Tutti i processori: provati su pochi computer.** Su un PC vero, finora, su
  un fisso con un i5-6600 e su un NUC8 con un i7-8560U (oltre 15 minuti di uso).
  Gli autori di Anathema ci arrivano su altri Intel e su un Ryzen. Su un computer mai provato macOS 27 può bloccarsi, restare con lo
  schermo nero o riavviarsi: si torna a un processore con F9 → «macOS 27 non
  parte? Torna a un processore». Se il problema era un altro, non basta.
- **Con più processori e la grafica Intel lo schermo può fermarsi.** L'immagine resta
  ferma mentre il computer continua a lavorare. L'abbiamo visto più volte nel nostro
  simulatore, sotto carico o già aprendo i primi programmi, con e senza la nostra
  correzione delle pause di 10 secondi; la causa non è nota e su un PC vero non
  l'abbiamo confermato. Aspetta un minuto; se non si riprende, spegni tenendo premuto il
  pulsante di accensione: quello che non era salvato si perde. Se capita ancora, avvia
  dalla chiavetta e usa F9 → «macOS 27 non parte? Torna a un processore»: nel simulatore,
  con un processore, lo schermo non si è mai fermato in un'ora di carico, ma il computer
  diventa più lento e su un PC vero non è bastato (vedi «Un solo processore» qui sotto). Dopo si può
  provare F9 → «macOS 27: lo schermo si ferma? Togli o rimetti la correzione delle pause»:
  non è detto che basti, e le pause di 10 secondi tornano.
- **Safari con la grafica Intel.** Nel simulatore il computer si è riavviato da solo una
  volta mentre si usava Safari (errore nel driver grafico). Sempre nel simulatore la
  grafica 3D delle pagine (WebGL) va, ma non è provata giusta: un colore riletto era sbagliato.
- **Un solo processore serve per far partire macOS, non per usarlo a lungo.** Su
  quel NUC8, con un processore solo, la scrivania era molto lenta e lo schermo è
  caduto dopo circa 10 minuti.
- **Partizione di avvio (EFI) rovinata: si ripara solo se è certo com'era.** La
  copia di prima va sulla chiavetta completa (cartella `copie-efi`): senza quella
  chiavetta collegata, o senza posto, non si ripara. Se il posto è poco la copia
  tiene solo settori di avvio, FAT e cartella principale. [Come si
  rimette](come-usare.md#rimettere-la-partizione-di-avvio-comera).
- **Chiavette e dischi USB in macOS 27.** Per scambiare file usa **FAT32 o exFAT**.
  Provati finora:
  - **nel simulatore, con la versione di Anathema della 1.13**: FAT32, exFAT e Mac OS
    Esteso (HFS+) semplice si aprono da soli, si leggono e si scrivono. Una chiavetta
    FAT32 già inserita all'accensione però non si è aperta 2 volte su 50: si vede in
    Utility Disco ma non nel Finder, e la causa non è nota. Meglio infilarla a macOS
    acceso, con lo schermo sbloccato; se era già inserita, riavvia. Non premere
    «Inizializza»: cancella tutto;
  - **su un PC vero**: non ancora con la 1.13. Con la versione prima una chiavetta era
    vista ma non si apriva da sola (a mano sì), e una in HFS+ non si è letta. Le cause
    non sono state trovate, quindi può succedere ancora;
  - **non si aprono** (il driver manca): NTFS di Windows, i dischi Mac cifrati di
    vecchio tipo (CoreStorage) e le partizioni Linux, compresa quella della chiavetta di
    HackMate-Live, che quindi non compare sulla Scrivania. Nel simulatore una chiavetta
    NTFS non blocca niente e macOS non la modifica.
- **Prese USB che non vanno in macOS 27.** macOS usa al massimo 15 porte per ogni
  controller USB, e il computer spesso non dice quali arrivano a una presa. Dalla 1.13 il
  caricatore ricorda le prese usate: se una non va, spegni, inserisci lì il dispositivo e
  accendi con quello già inserito. Basta una volta. Se le prese usate sono più di 15 sullo
  stesso controller, le ultime imparate prendono il posto di altre. Sui computer con
  chipset Intel serie 7 e 8 le porte che il BIOS lascia al vecchio controller USB 2.0
  (EHCI) non si imparano. Provato nel simulatore, mai su un PC vero.
- **File `.dmg`: si aprono nel simulatore, non ancora provati su un PC vero.** Vale per
  un macOS 27 installato con la 1.13: su uno installato prima serve una nuova
  installazione.
- **macOS 27 non avvisa se un disco non è leggibile.** Anathema spegne quell'avviso:
  la chiavetta sembra non esserci. Guarda in Utility Disco → Vista → «Mostra tutti i
  dispositivi». **Non premere mai «Inizializza»**: cancella tutto. I dati si copiano
  da un altro computer.
- **Cestino di macOS 27.** Con Anathema il Finder propone di eliminare subito i file, senza
  passare dal Cestino. Un macOS 27 installato con la 1.13 ha già il rimedio: nel simulatore
  Scrivania, Documenti, Download, Applicazioni e cartella Inizio usano il Cestino dal primo
  avvio, anche con due account. **Su un PC vero non è ancora provato.** Resta fuori la cartella
  principale del disco: da lì un file si elimina subito, senza Cestino. Dopo un riavvio
  «Ripristina» non rimette a posto quello che era già nel Cestino, nemmeno se veniva da una
  chiavetta: il file c'è ancora, trascinalo fuori (visto nel simulatore, causa non nota).
- **Spotlight al primo avvio di macOS 27.** Nel simulatore nei primi minuti un file appena
  creato non si trova; dopo sì, a volte solo in un avvio successivo.
- **Con lo schermo bloccato macOS 27 rifiuta le chiavette nuove**: le espelle un secondo
  dopo averle viste. È una regola di Apple, non un guasto (visto nel simulatore). Sblocca
  lo schermo prima di infilarle. Se l'avevi già infilata, toglila e rimettila.
- **Dischi in un RAID del BIOS (Intel RST e simili): scollegali prima di avviare
  macOS 27.** macOS vede ogni disco per conto suo e può scriverci, così le due metà di
  un RAID non sono più uguali. Il programma di installazione di Anathema ha un driver
  che lo evita (AnathemaDriveGuard); nella copia fatta da HackMate-Live non c'è.
- **OpenGL accelerato Intel: solo nel simulatore.** Non ancora riprovato con
  la versione di Anathema della 1.13. Il driver OpenGL di Tahoe
  ricostruito crea i contesti nel simulatore, che però non disegna davvero: se
  il disegno è giusto si vedrà solo su un PC vero.
- **Anathema nuovo (0.1.5) nella 1.13: da provare su un PC vero.** Le prove su
  computer veri scritte qui sono state fatte con la versione di prima (`d7a1104`).
  Le app ora girano nel loro recinto (sandbox) e i programmi non firmati che chiedono
  permessi riservati di macOS non partono: è più sicuro, ma qualche programma che prima
  partiva può non partire più.
- **Aggiornare un macOS 27 già installato: non ancora.** Per passare alla versione
  nuova si reinstalla, e il disco si cancella: prima salva i tuoi file. La 1.13 scrive
  sul disco una scheda (`anathema/hackmate-installato.json`, senza password né dati
  personali) che servirà agli aggiornamenti futuri.
- **Versione fissata.** La live costruisce sempre la versione del codice
  provata dalla CI; una versione nuova arriva con un aggiornamento di
  HackMate-Live.
- **Provato:** su GitHub (Alpine in un contenitore, 4 processori, 15 GB)
  strumenti, intestazioni dell'SDK, kit del kernel e download di macOS 27.3;
  qui, con comandi veri, l'area di lavoro su una partizione ext4 finta, Alpine
  dentro l'area, il codice e gli strumenti. **Non ancora provato** fino in
  fondo: la costruzione completa, la scrittura del disco USB e l'avvio su un PC
  reale.

## Limiti del rapporto per Anathema

- **I giudizi sono di Anathema, non nostri.** Vengono dal loro database,
  che si basa su quale driver di Apple reclama un dispositivo e sui pochi
  risultati provati davvero. «C'è un driver» non vuol dire che funzioni:
  lo scrivono loro stessi.
- **La copia inclusa invecchia.** Il file di compatibilità non è ancora
  sul ramo principale del loro database (dicembre 2026): HackMate-Live
  include la copia del 13 dicembre 2026 (commit `248655e`) e prova a
  scaricare quella aggiornata dall'indirizzo che i loro installer useranno.
  Finché non viene pubblicata lì, si usa la copia inclusa.
- **Il rapporto non viene inviato da HackMate-Live.** La live non ha un
  browser: si salva su una chiavetta e si invia da un altro computer, con un
  proprio account GitHub.
- **Si controllano le stesse classi di dispositivi del loro installer**
  (dischi, rete, scheda video, audio, controller USB) più gli adattatori
  Bluetooth e di rete USB. L'elenco completo dei dispositivi PCI è nel file
  a parte.
- Verificato con test automatici e in macchina virtuale; il formato della
  segnalazione è quello del loro modello, ma nessuna segnalazione vera è
  stata inviata da qui.

## Limiti della modalità assistita

- **La modalità assistita della live funziona solo mentre è accesa la live.** Quando il
  computer riparte in macOS o nel suo installatore il collegamento cade; dal macOS 27
  installato con Anathema si usa HackMate Assistenza, che va aperta a mano. Riavviando la live, il controllo
  «Registri di avvio» cerca nelle partizioni EFI quelli lasciati da OpenCore, se
  in HackMate era attivo «OC file logging».
- **Dentro HackMate e Stambha l'avviso «assistenza attiva» non si vede**, e F10 non
  la interrompe: si interrompe tornando alla guida. In quei momenti chi assiste può
  solo guardare. Lo schermo si vede se l'assistenza era già accesa all'avvio dello strumento.
- **La pulizia dei dati riconosce forme note** (numeri di serie, indirizzi, nome del
  Wi-Fi...). Un dato personale scritto in altro modo, per esempio nell'etichetta di
  un disco, passa.
- **Il controllo completo dà i poteri di amministratore.** Le protezioni (riquadro
  sempre visibile, seconda domanda per i comandi pericolosi, F10) aiutano contro gli
  errori, ma non fermano chi vuole fare danni: un comando può essere scritto in modo da
  non essere riconosciuto, e un programma può sottrarsi all'interruzione o cambiare quello
  che la guida mostra. Dopo averlo acceso, l'unica interruzione sicura è spegnere il
  computer o staccare la rete. Funziona solo
  dentro la guida: non nel BIOS, non in HackMate o Stambha, non in macOS.
- **Il portalino non legge i messaggi**, che sono cifrati fra i due capi, ma chi lo
  gestisce vede gli indirizzi Internet e gli orari dei collegamenti.

## Limiti della sonda hardware (`hwprobe`)

La sonda legge direttamente CPUID, spazio di configurazione PCI, tabelle
SMBIOS e ACPI, codec HDA, variabili EFI e MSR, e corregge alcuni errori
sistematici del riconoscimento di HackMate su Linux (vedi il README). È
più precisa della lettura dell'output di `lspci`/`dmesg`, ma:

- **non è stata provata su hardware reale** (vedi sopra);
- alcune tabelle sono state compilate a memoria da fonti pubbliche e
  possono contenere errori o essere incomplete: la distinzione per
  *stepping* delle CPU Intel 06_8E/06_9E, la mappa di alcuni controller
  Ethernet (Killer E2600/E3000, 82579, 82574L) verso i kext, le eccezioni
  dei codec Realtek, l'elenco degli SSD NVMe problematici;
- sui portatili con audio SOF il codec HDA è visibile solo se il driver
  HDA classico riesce a caricarsi (la ISO lo forza con
  `snd_intel_dspcfg dsp_driver=1`, non verificato su hardware reale);
- il cavo del monitor sulle NVIDIA Turing (GTX 16, RTX 20, riga «Monitor sulla
  NVIDIA») si legge dai registri lasciati dal firmware della scheda o dalla sua
  VBIOS: mai provato su un PC vero; se non è sicuro lo dice. È solo il
  riconoscimento: nella ISO non c'è un driver NVIDIA per macOS 27;
- CFG Lock è leggibile solo su CPU Intel reali e non in macchina virtuale;
- quando la sonda e HackMate sono in disaccordo ma il dato non è certo,
  la sonda **non** corregge: lo annota nel rapporto. Le correzioni
  applicate sono elencate nella guida e nel rapporto salvato sulla
  chiavetta (`HackMate-Live-Rapporto/`), così sono sempre controllabili;
- il rapporto non contiene la chiave di Windows del PC (tabelle ACPI MSDM
  e SLIC) né la tabella SMBIOS grezza con numero di serie e UUID: quelle
  tabelle non vengono copiate. `facts.json` e il rapporto testuale non
  contengono seriali né indirizzi MAC.

## Avvertenze

- Installare macOS su hardware non Apple può violare la licenza di macOS.
  HackMate-Live è uno strumento tecnico: l'uso che ne fai è una tua
  responsabilità.
- Con Stambha macOS 27 viene installato nello **spazio non allocato**
  del disco, accanto agli altri sistemi: Stambha dichiara di non toccare
  le partizioni esistenti, ma è software sperimentale. Fai una copia dei
  tuoi dati prima.
- La chiavetta di destinazione viene **cancellata**. La guida fa di tutto
  per evitare errori (mostra marca, dimensione e contenuto, avvisa se ci
  sono altri dischi USB, scollega la chiavetta di avvio), ma la conferma
  finale in HackMate è tua: leggi il nome del dispositivo prima di
  scrivere `WRITE`.
- L'installazione di macOS (dopo, dalla chiavetta creata) cancella il
  disco che scegli in Utility Disco. Fai una copia dei tuoi dati prima.
