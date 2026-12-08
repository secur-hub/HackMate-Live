[English](limitations.md) · **Italiano**

# Limitazioni note

Questo documento elenca con franchezza cosa HackMate-Live **non** fa, cosa
non è stato possibile verificare e dove conviene fare attenzione.

## Cosa è stato verificato e cosa no

Il progetto è stato sviluppato e collaudato in un ambiente senza hardware
fisico: tutte le prove sono state fatte in **QEMU con emulazione software**
(senza KVM).

Verificato in macchina virtuale:

- build completa e ripetibile della ISO (circa 425 MB);
- avvio **UEFI** (OVMF) da CD: menu grafico di GRUB, initramfs, copia in
  RAM, OpenRC, sessione grafica (cage + foot su `simpledrm`), procedura
  guidata, sonda hardware, avvio di HackMate e ritorno alla guida;
- avvio **Legacy BIOS** (SeaBIOS): kernel, initramfs, OpenRC, ripiego
  automatico sulla console di testo quando manca un framebuffer;
- ripiego automatico da grafica a testo quando la sessione grafica non
  parte (provato davvero: nella prima build mancava `seatd`);
- sonda hardware: oltre 200 test automatici su alberi `/sys` e `/proc` simulati
  di cinque macchine di riferimento, più l'esecuzione reale nella VM.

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
  simulati.

## Limiti di HackMate-Live

- **Solo x86_64.** Niente ARM, niente 32 bit.
- **Memoria**: sotto i 3 GB di RAM il sistema non viene copiato in memoria
  e la chiavetta di avvio deve restare inserita (serve una seconda
  chiavetta come destinazione). Sotto i 2 GB il download di macOS (700 MB,
  tenuto in RAM) può non starci.
- **Nessuna persistenza**: tutto vive in RAM. Allo spegnimento si perde
  ogni cosa tranne ciò che è stato scritto sulla chiavetta di destinazione.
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
- **Dimensione**: circa 425 MB. Più dei 150-200 MB di una Alpine minimale
  perché il terminale grafico porta con sé Mesa e LLVM (dipendenze di
  wlroots anche quando il disegno è solo software) e perché sono inclusi i
  firmware Wi-Fi. Resta sotto il limite di 600-700 MB della specifica.

## Limiti che vengono da HackMate

HackMate-Live avvia HackMate, non lo sostituisce.

- **Compatibilità hardware con macOS**: è quella che è. Schede NVIDIA
  recenti, molti Wi-Fi, alcuni SSD (Samsung PM981/PM991, Micron 2200S) e
  parecchi portatili non funzionano o funzionano a metà. La guida lo dice
  prima di iniziare, quando riesce a riconoscerlo.
- **Versioni di macOS**: si arriva fino a **macOS Tahoe (26)**, l'ultima
  versione che Apple ha pubblicato per processori Intel. macOS 27 e
  successivi esistono solo per i Mac con Apple Silicon: non si possono
  installare con HackMate né con altri metodi basati su OpenCore (i
  progetti sperimentali che traducono il codice Apple Silicon, come Stela
  e Stambha, sono un'altra cosa e non sono supportati). Le versioni disponibili e i
  requisiti di ciascuna sono in
  [Come usare](come-usare.md#quale-versione-di-macos).
- **Aggiornamento automatico**: all'avvio HackMate viene aggiornato da
  GitHub all'ultima versione del ramo `main`. È ciò che fa anche HackMate
  da solo, e permette di usare una ISO vecchia con un HackMate recente; ma
  significa eseguire codice più nuovo di quello che era nella ISO al
  momento della build. Se la nuova versione non parte, la guida propone di
  tornare a quella inclusa; con `hml.noupdate` l'aggiornamento non avviene.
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
- CFG Lock è leggibile solo su CPU Intel reali e non in macchina virtuale;
- quando la sonda e HackMate sono in disaccordo ma il dato non è certo,
  la sonda **non** corregge: lo annota nel rapporto. Le correzioni
  applicate sono elencate nella guida e nel rapporto salvato sulla
  chiavetta (`HackMate-Live-Rapporto/`), così sono sempre controllabili;
- il rapporto contiene, nel file `dmi/DMI.bin`, numero di serie e UUID
  della macchina: tienine conto prima di condividerlo. `facts.json` e il
  rapporto testuale non contengono seriali né indirizzi MAC.

## Avvertenze

- Installare macOS su hardware non Apple può violare la licenza di macOS.
  HackMate-Live è uno strumento tecnico: l'uso che ne fai è una tua
  responsabilità.
- La chiavetta di destinazione viene **cancellata**. La guida fa di tutto
  per evitare errori (mostra marca, dimensione e contenuto, avvisa se ci
  sono altri dischi USB, scollega la chiavetta di avvio), ma la conferma
  finale in HackMate è tua: leggi il nome del dispositivo prima di
  scrivere `WRITE`.
- L'installazione di macOS (dopo, dalla chiavetta creata) cancella il
  disco che scegli in Utility Disco. Fai una copia dei tuoi dati prima.
