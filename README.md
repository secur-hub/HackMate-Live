[English](README.en.md) · **Italiano**

# HackMate-Live

Una chiavetta USB avviabile, leggerissima, che accende il computer e porta
dritto dentro [HackMate](https://github.com/hackmatelabs/hackmate) – lo
strumento che prepara la chiavetta di installazione di macOS (OpenCore) su
misura per un PC – senza installare nulla, senza login, senza comandi.

- **Base**: Alpine Linux (ramo stabile corrente), kernel `linux-lts`, OpenRC.
- **Vive in RAM**: squashfs + overlay su tmpfs; con 3 GB o più di RAM la
  chiavetta di avvio si può togliere (o riusare come destinazione).
- **Avvio**: UEFI e Legacy BIOS dalla stessa ISO, da chiavetta o da CD.
- **Rete**: DHCP automatico via cavo; Wi-Fi configurabile dalla guida.
- **Interfaccia**: una procedura guidata **in italiano o in inglese** (si
  sceglie nella primissima schermata) che dice subito cosa serve,
  controlla Internet, riconosce l'hardware, fa scegliere la chiavetta
  giusta e solo dopo lancia HackMate.
- **Riconoscimento hardware a basso livello**: una sonda (`hwprobe`) legge
  direttamente CPUID, PCI, SMBIOS, ACPI, codec audio, variabili EFI e MSR,
  corregge gli errori del riconoscimento standard e avvisa *prima* di ciò
  che non funzionerà.
- **macOS 27, in via sperimentale**: dopo il riconoscimento la guida dice
  se il computer rispetta i requisiti di
  [Stambha](https://github.com/garvitsurana271/stambha) e, se lo vuoi,
  prepara la sua chiavetta al posto di quella di HackMate.
- **Dimensione**: ISO di circa 580 MB (con i kext e OpenCore già pronti per
  HackMate).

```
 accensione ─► menu di avvio ─► [1 Benvenuto] ─► [2 Internet] ─► [3 Il tuo computer]
                                                                        │
   spegni/riavvia ◄─ [Cosa fare adesso] ◄─ HackMate ◄─ [5 Si parte] ◄─ [4 Chiavetta]
                                          (o Stambha, per macOS 27)
```

> **Stato del collaudo.** Tutto è stato provato in macchina virtuale (QEMU,
> UEFI e BIOS). Non è stato possibile provare su computer reali, né il
> download/scrittura finale di HackMate (la VM di prova non aveva
> Internet). Della strada per macOS 27 sono stati provati il controllo dei
> requisiti, la guida e il download verificato di Stambha; **non** la
> creazione della sua chiavetta né l'avvio di macOS 27. I dettagli, senza
> sconti, sono in [docs/limitazioni.md](docs/limitazioni.md).

## Novità della 1.14.1

Correzioni per macOS 27 sui PC con grafica Intel e Metal acceso. Sono provate nel
simulatore con un'installazione da zero, **non** ancora su un PC vero.

- **La grafica non cade più aprendo Suono.** Su alcuni PC con grafica Intel (per
  esempio i NUC8) la grafica di macOS si riavviava aprendo le
  impostazioni di Suono o con «Inverti colori smart». Ora non succede più.
- **Meteo non si chiude più nella ricerca delle città**, e il suo widget non cade
  più a ogni avvio. La copia di macOS che la chiavetta prepara ha la correzione.
- **`ripara-meteo` per chi ha già installato.** Se hai installato macOS 27 con la
  1.12, la 1.13 o la 1.14, non serve reinstallare: fai la chiavetta con la 1.14.1,
  avviala, apri la shell (F9) e scrivi `ripara-meteo`. Porta nel macOS installato
  le due correzioni qui sopra; documenti, impostazioni e utenti restano.
  `ripara-meteo stato` dice che cosa c'è, `ripara-meteo ripristina` torna a prima.

## Novità della 1.14

Prima di installare macOS 27 leggi [i limiti](docs/limitazioni.md): l'interfaccia
nuova non è ancora stata provata su un PC vero.

- **Interfaccia grafica nuova per tutta la live, con l'installazione automatica.**
  Dopo lingua e tastiera scegli **Automatica** o **Per esperti**. Con l'automatica
  la live guarda il computer e propone le scelte giuste; tu confermi solo il disco
  e la password. Rete e Wi-Fi, rapporto hardware, assistenza da remoto e strumenti
  sono nella stessa grafica, in chiaro o scuro, in italiano o in inglese. La guida
  testuale resta sempre a un clic.
- **«Il tuo computer».** Una pagina mostra ogni pezzo del computer (processore,
  grafica, rete, Wi-Fi, audio, dischi) e che cosa riceve: driver, e se va bene o
  no. Poi scegli il sistema: **macOS 27 Golden Gate (Anatema)** o **macOS Tahoe 26**.
- **«Impostazioni installazione».** Gli interruttori sono già accesi come
  consigliato (driver Intel, Metal dove è stato visto andare, rete, audio,
  processori); ognuno ha «Maggiori informazioni». Le licenze di Apple si accettano
  con un clic e prima di cancellare un disco si scrive il suo nome.
- **Installatore grafico di macOS 27.** Tutto il disco, **lo spazio libero** di un
  disco oppure **una partizione** che c'è già: Windows, Linux o un altro macOS
  restano e si sceglie all'accensione (doppio avvio). La tabella delle partizioni
  di prima viene salvata. Nel menu di avvio del PC la voce si chiama
  **«macOS 27 Golden Gate»**.
- **Dischi che non comparivano.** Dischi vuoti, appena formattati, di un Mac o con
  una partizione aperta ora compaiono, o dicono perché non si possono usare. Anche
  le chiavette inserite dopo l'avvio si vedono, per salvare il rapporto.
- **Terminale e disco di macOS.** In Strumenti c'è un **terminale** (fino a 4
  schede). Il pulsante **«Apri il disco di macOS»** apre il macOS installato **in
  sola lettura**, per prendere file o guardare i registri senza avviarlo; si può
  scrivere solo con una conferma esplicita.
- **UHD 630 dei PC fissi Coffee Lake (`3E92`, `3E98`, `3E91`)**, per esempio
  i mini PC per ufficio come l'HP EliteDesk 800 G4 Mini: driver grafici Intel e
  caricatore pronto nella chiavetta completa. Metal compone la scrivania nel
  simulatore (`3E92`), mai provato su un PC vero. Il monitor va collegato a una
  presa **DisplayPort**: le prese HDMI della scheda madre questi driver non le
  accendono, e la guida lo ricorda.
- **Cavo del monitor sulle NVIDIA (GTX 16, RTX 20).** Il rapporto hardware dice se
  il monitor è collegato alla scheda NVIDIA con un cavo HDMI o DisplayPort (riga
  «Monitor sulla NVIDIA»). È solo il riconoscimento: nella ISO non c'è un driver
  NVIDIA per macOS 27.
- **Correzioni.** Le scelte dell'automatica mettono «Resta com'è» giusto accanto a
  Windows; se la pagina grafica non parte resta la guida testuale. Restano tutte le correzioni della 1.13: attesa
  della grafica accorciata, tutti i processori, prese USB ricordate, chiavette e
  `.dmg`, Cestino, macOS su tutto il disco, Safari, audio IOAudioHDA, rete Realtek
  (AnathemaRE 1.0.1), avvisi sui driver.
- **Chiavette complete da rifare.** I caricatori pronti di una chiavetta fatta
  con la 1.13 non valgono più (ci sono quelli nuovi della UHD 630): la chiavetta
  completa va rifatta con questa versione.

## Novità della 1.13

Come per la 1.12, tutto riguarda la strada sperimentale con Anathema ed è una
**prova**: leggi [docs/limitazioni.md](docs/limitazioni.md) prima di usarla.

- **Tutti i processori dal primo avvio.** Quando installi macOS 27 la guida
  propone di farlo partire con tutti i processori, ti dice se su quel modello non
  è mai stato provato e ti avvisa che può bloccarsi. Ne propone uno solo dove si è già visto
  un blocco, o dove il contatore del tempo del processore non è costante.
- **«macOS 27 non parte? Torna a un processore».** Nuova voce del menu F9:
  riporta il disco a un processore solo, senza reinstallare e senza Internet. Se
  il blocco ha rovinato la partizione di avvio (EFI) di quel disco, te lo dice,
  ne salva una copia sulla chiavetta e la ripara; se non è certo com'era, si
  ferma e lo spiega. Va anche sui dischi installati con la 1.12.
- **NUC8 BE con UHD 620 (`3EA9`): provato su un PC vero.** Vanno scrivania, Metal,
  rete col cavo, audio e tutti i processori, per oltre 15 minuti di uso. Non
  ancora provati: Wi-Fi, audio HDMI, sospensione e OpenGL. Una chiavetta in
  formato Mac OS Esteso, con la versione di Anathema della 1.12, non si è letta: la
  causa non è ancora nota.
- **Anathema 0.1.5.** macOS 27 si costruisce con la versione appena uscita, che
  corregge diversi problemi di sicurezza: app nel loro recinto (sandbox), download
  controllati, Wi-Fi. Non ancora provata su un PC vero. Chi ha già installato
  macOS 27 può continuare a usarlo; per passare alla nuova si reinstalla.
- **Chiavette, prese USB e file `.dmg` in macOS 27: per ora solo nel simulatore.** Le
  chiavette FAT32, exFAT e Mac OS Esteso si aprono da sole e i `.dmg` si aprono. Una
  presa USB che non va si può far ricordare: accendi una volta con il dispositivo già
  inserito lì. Su un PC vero sono ancora da provare:
  [i limiti](docs/limitazioni.md).
- **PC fissi senza grafica Intel** (per esempio con una scheda AMD). La guida
  aggiunge la rete e l'audio senza accendere i driver grafici Intel. La scrivania
  va, ma senza accelerazione: niente Metal.
- **Rete Realtek.** Driver corretto (AnathemaRE 1.0.1): provato finora solo con
  i test automatici.
- **Driver mai dimenticati in silenzio.** Prima di installare la guida dice
  sempre che cosa mancherà (Metal, rete, audio) e alla fine che cosa c'è davvero
  sul disco. Se la chiavetta è stata preparata per un altro computer lo dice.
- **Perché i driver non si possono aggiungere.** Poca memoria riservata alla
  grafica dal BIOS, o poco spazio per prepararli: la guida lo spiega prima di
  chiedere di accettare le licenze, e dice che cosa cambiare.
- **Dischi più al sicuro.** Prima di cancellare un disco la guida avvisa se da lì
  si avviano Windows (anche con BitLocker) o OpenCore, e subito prima di scrivere
  ricontrolla che sia ancora il disco scelto.
- **HackMate Assistenza: aiuto a distanza anche da macOS 27.** Se qualcosa non va
  dopo l'installazione, chi ti aiuta può cercare la causa senza farti riavviare
  dalla chiavetta. La guida la mette in Applicazioni: è **spenta finché non la
  apri**, dà un codice nuovo ogni volta e all'inizio permette solo di leggere. Si
  aggiunge anche a un macOS 27 già installato:
  [come si usa](docs/come-usare.md#hackmate-assistenza-aiuto-a-distanza-da-macos-27).
- **Chiavette complete da rifare.** I caricatori pronti di una chiavetta fatta
  con la 1.12 non valgono più: la chiavetta completa va rifatta con questa
  versione.

## Novità della 1.12

Come per la 1.11, tutto riguarda la strada sperimentale con Anathema ed è una
**prova**: leggi [docs/limitazioni.md](docs/limitazioni.md) prima di usarla.

- **Portatili Kaby Lake (come il Latitude 5285).** La live prepara i driver
  Intel anche per i portatili con HD 620 (`5916`), con Metal e con la correzione
  dei 32 MB riservati; il caricatore del Latitude è anche nella chiavetta
  completa e si aggiunge senza Internet.
- **Audio dei portatili.** L'audio Realtek ALC225 (Dell lo chiama ALC3253) va con
  IOAudioHDA, corretto come l'ALC235 del NUC8: suona dagli altoparlanti interni.
- **Wi-Fi Intel (sperimentale).** Con una scheda Wi-Fi Intel fra la 7260 e la
  8265 la guida può aggiungere [itlwm](https://github.com/OpenIntelWireless/itlwm):
  chiede nome e password della rete prima di installare e li
  scrive, in chiaro, solo sul disco di macOS 27.
- **Adattatori di rete USB.** La stessa scelta fa funzionare gli adattatori da
  USB (anche USB-C) a Ethernet con chip Realtek RTL8153 o RTL8156 o ASIX AX88179:
  utile sui portatili senza presa di rete.
- **Driver da portatile.** Sui portatili Kaby Lake la live accende da sola i
  driver da portatile di Anathema (`M27_LAPTOP`): tastiera e touchpad, batteria,
  alimentatore e coperchio.
- **NUC8 con UHD 620 (`3EA9`).** I NUC8 della serie BE con la UHD 620 usano gli
  stessi driver Intel del NUC8 con Iris Plus 655: la scheda si presenta come UHD
  630 (`3E9B`). Metal provato nel simulatore: compone la scrivania. Il caricatore
  è già nella chiavetta completa.
- **Wi-Fi Intel 9560 con il driver di Anathema (sperimentale).** Con una Wi-Fi
  Intel 9260, 9560 (quella dei NUC8), AX200, AX201, AX210 o AX211 la guida
  aggiunge il driver Wi-Fi di Anathema insieme alla rete via cavo Intel; nome e
  password si scelgono prima di installare. Nel simulatore si collega a una rete
  WPA2 e naviga. Anche questo caricatore (NUC8 con il Wi-Fi) è nella chiavetta
  completa.
- **Audio ALC233.** La correzione di IOAudioHDA dell'ALC235 vale anche per
  l'ALC233 (Linux chiama «ALC233» anche l'ALC235).
- **Problema noto (resta dalla 1.11).** Con un solo processore WindowServer a
  volte si ferma poco dopo l'avvio; la via d'uscita è «Processori» → «Prova con
  tutti i processori».
- **Provato solo nel simulatore.** Tutto questo è stato provato solo nel nostro
  simulatore, non su un Latitude vero né su un NUC8 della serie BE vero: vedi le
  limitazioni.

## Novità della 1.11

Tutte le novità per macOS 27 riguardano la strada sperimentale con Anathema
(«macOS 27 con Anathema» nella guida) e sono **prove**: leggi
[docs/limitazioni.md](docs/limitazioni.md) prima di usarle.

- **Anathema più nuovo, con Safari.** La live costruisce macOS 27 con una versione
  più recente di Anathema (`d7a1104`), che controlla i programmi di sistema con la
  sua lista di fiducia. In macOS 27 c'è Safari.
- **macOS prende tutto il disco.** Al primo avvio macOS si allarga da solo nello
  spazio libero del disco scelto, invece di restare a circa 36 GB.
- **Driver Intel con Metal.** Nel pulsante «Driver Intel» la live aggiunge il
  driver Metal di macOS 26, adattato: i programmi e la scrivania possono usare
  l'accelerazione grafica. Nel simulatore funziona sull'Iris Plus 655 (NUC8) e
  sulla HD 530; Metal provato nel simulatore anche sulla HD 620 (portatili Kaby
  Lake), anche con 32 MB riservati. Sulle altre grafiche Intel della tabella, come
  la UHD 630, usa lo stesso driver ma non è ancora stato provato.
- **Il primo PC vero.** Su un PC fisso con HD 530 macOS 27 parte con il driver
  Intel, riconosce il monitor e dichiara «Metal 3». Che la scrivania sia composta
  davvero con Metal è ancora da confermare.
- **Rete e audio scelti da soli.** La guida riconosce la scheda di rete via cavo
  (Intel, Realtek o Killer) e l'audio della scheda madre, e li aggiunge insieme ai
  driver Intel senza domande in più. L'audio usa IOAudioHDA, che fa le prese
  della scheda madre e l'HDMI del monitor.
- **NUC8: rete e audio.** Sul NUC8 la guida aggiunge da sola la rete Intel
  (I219-V) e l'audio Realtek ALC235 (cuffie, con IOAudioHDA corretto), provati
  nel simulatore; il caricatore del NUC8 è anche nella chiavetta completa.
- **Processori.** Di base macOS 27 parte con un solo processore. Il pulsante
  «Processori» prova una partenza con tutti e, se va bene, la rende fissa.
- **Problema noto.** Con un solo processore, con questa versione di Anathema,
  WindowServer (lo schermo di macOS) a volte si ferma poco dopo l'avvio: nel
  simulatore circa una volta su due. La via d'uscita è «Processori» → «Prova con
  tutti i processori».
- **Chiavetta completa con i driver pronti.** La chiavetta con macOS 27 già
  costruito contiene anche i driver Intel per ogni grafica riconosciuta: si
  aggiungono senza Internet.
- **Correzione dei 32 MB.** Sui portatili che riservano alla grafica solo 32 MB
  (per esempio i Kaby Lake con HD 620) la live adatta il driver da sola; dove la
  memoria non basta lo dice prima.
- **OpenGL accelerato (facoltativo).** Dopo la scelta dei driver si può
  aggiungere il driver OpenGL Intel di macOS 26: i programmi che usano OpenGL
  disegnano con la grafica invece che con il processore. Provato solo nel
  simulatore.
- **Modo «solo EFI».** Per chi ha già macOS installato: HackMate prepara solo la
  cartella EFI, su una chiavetta FAT32 o in una cartella, senza Recovery e senza
  formattare nulla. «Controlla una EFI» la verifica senza scrivere.
- **Schede AMD nel rapporto hardware.** La guida avvisa se la scheda è una RX 580
  2048SP o una RX 550 «Lexa», che macOS non riconosce da solo, spiega perché la
  grafica integrata resta senza schermo accanto a una scheda AMD e perché HackMate
  propone al massimo Ventura sui PC fissi Intel dalla 4ª alla 6ª generazione.
- **Comandi per le prove.** `hml-cdclk-info` legge l'orologio dello schermo e la
  memoria grafica di un PC Intel; l'argomento `hml-cdclk=1` (prova, mai provato su
  un PC vero) serve al 4K a 60 Hz; `hml-salva-vbios` salva la VBIOS di una scheda
  AMD solo cifrata, sulla tua chiavetta o sul tuo disco e mai in rete. Con 32 MB di
  memoria grafica la guida spiega fin dove arriva un monitor esterno (2560x1440).
- **Stambha 0.6.7.** Requisiti e testi aggiornati all'ultima versione (tra le
  novità: Radeon RX 6000, 7000 e 9000 e il Wi-Fi MT7921).
- **Correzioni automatiche più sicure.** Sulle chiavette FAT32 la copia dei kext
  non si ferma più per i permessi dei file. HackMate si scarica dal suo nuovo
  indirizzo, [hackmatelabs/hackmate](https://github.com/hackmatelabs/hackmate).

## Uso in tre passi

1. **Procurati la ISO**: scaricala dalla pagina [Releases](../../releases)
   del repository
   (la costruisce GitHub Actions a ogni versione), oppure costruiscila
   (Linux x86_64, root):
   ```sh
   sudo ./build.sh
   ```
2. **Scrivila su una chiavetta** in modalità immagine (Rufus «DD»,
   balenaEtcher, oppure):
   ```sh
   sudo dd if=iso/hackmate-live-1.11-x86_64.iso of=/dev/sdX bs=4M conv=fsync status=progress
   ```
3. **Avvia il computer dalla chiavetta** e segui la guida.

**Quale macOS?** Ci sono due strade; la guida le propone dopo aver
riconosciuto il computer:

- **fino a macOS Tahoe (26)**, con HackMate e OpenCore: è la strada
  collaudata. Tahoe è l'ultima versione pubblicata da Apple per processori
  Intel; per i computer meno recenti ci sono le precedenti (Sequoia,
  Sonoma, Ventura, Monterey...);
- **macOS 27**, in via **sperimentale**, con
  [Stambha](https://github.com/garvitsurana271/stambha). macOS 27 esiste
  solo per Apple Silicon e con OpenCore non si può installare: Stambha
  avvia quel macOS su un PC traducendone il codice al volo. HackMate-Live
  controlla i requisiti, scarica lo strumento di Stambha e lo avvia sulla
  chiavetta scelta. Gli autori di Stambha lo dichiarano sperimentale: più
  lento di un vero Mac, e l'avvio non è garantito su ogni computer.

Vedi [quale versione di macOS](docs/come-usare.md#quale-versione-di-macos)
e [macOS 27 con Stambha](docs/come-usare.md#macos-27-con-stambha-strada-sperimentale).

Documentazione:

- [docs/come-usare.md](docs/come-usare.md) – per chi usa la chiavetta;
- [docs/come-costruire.md](docs/come-costruire.md) – build, opzioni, prove;
- [docs/limitazioni.md](docs/limitazioni.md) – cosa non fa e cosa non è
  stato verificato.

## Cosa vede l'utente

1. **Menu di avvio** (grafico, in italiano e inglese, parte da solo dopo
   6 secondi) con le alternative per i casi difficili: solo testo, driver
   video nativi, senza copia in memoria.
2. **Lingua** – Italiano o English: è la prima domanda, e si può cambiare
   in ogni momento (pulsante nella schermata di benvenuto o menu F9). Chi
   sceglie l'inglese con la tastiera ancora italiana riceve subito la
   domanda sulla tastiera.
3. **Benvenuto** – "cosa ti serve" con lo stato dal vivo: Internet,
   chiavetta, alimentazione del portatile, tempo necessario. Dice
   esplicitamente se serve una **seconda chiavetta** o se si può riusare
   quella di avvio.
4. **Internet** – con il cavo è automatico. Altrimenti: elenco delle reti
   Wi-Fi, password, collegamento. La verifica è una vera connessione TLS a
   GitHub; se l'orologio del PC è sbagliato (batteria della scheda madre
   scarica) viene corretto, perché altrimenti i download sicuri fallirebbero.
5. **Il tuo computer** – riepilogo dell'hardware e avvisi a tre livelli
   (blocco / attenzione / nota), ognuno con «Cosa fare». Poi **quale macOS
   scegliere**: la versione consigliata per l'hardware riconosciuto e, se
   non è la più recente, il motivo (per esempio: in Tahoe 26 l'audio
   integrato resta muto). In fondo, il
   riquadro **macOS 27 con Stambha**: requisiti soddisfatti, sperimentale o
   non adatto, con il motivo, e la velocità attesa (una stima dai
   componenti). Con «Avanti» la guida chiede **quale macOS**
   installare: fino a Tahoe 26 con HackMate (predefinito) oppure macOS 27
   con Stambha.
6. **Chiavetta** – elenco che si aggiorna da solo, con marca, dimensione e
   contenuto di ogni chiavetta; avviso se sono collegati altri dischi USB;
   la chiavetta di avvio, se non serve più, viene scollegata via software
   così non può essere scelta per errore.
7. **Si parte** – promemoria delle schermate (in inglese) di HackMate,
   personalizzato con il nome della chiavetta scelta e con la riga della
   versione di macOS consigliata.
8. **HackMate** (oppure **Stambha**: viene scaricato, verificato e avviato
   sulla chiavetta scelta).
9. **Cosa fare adesso** – la guida controlla che la chiavetta contenga
   davvero OpenCore, `config.plist` e la Recovery, e che tra i **driver
   (kext)** non manchi quello di un componente riconosciuto (rete, scheda
   video, tastiera del portatile, Wi-Fi…): se manca lo dice, senza toccare
   la chiavetta. Confronta anche la versione di macOS scelta con quella
   consigliata; poi spiega BIOS, avvio e
   installazione, e può salvare sulla chiavetta il rapporto hardware. Per
   Stambha controlla i file di avvio e spiega i suoi passi (spazio non
   allocato sul disco, «Install macOS»).

Tasti: frecce e Invio; **F2** tastiera; **F9** menu (lingua, avvio diretto
di HackMate o di Stambha, rapporto hardware per Anathema, shell, riavvia,
spegni). Su `Ctrl+Alt+F2` c'è sempre una shell di root.

Schermate reali, catturate dalla ISO avviata in QEMU:

| | |
|---|---|
| ![Menu di avvio](docs/img/1-menu-avvio.png) | ![Benvenuto](docs/img/2-benvenuto.png) |
| ![Il tuo computer](docs/img/3-il-tuo-computer.png) | ![Chiavetta](docs/img/4-chiavetta.png) |
| ![Si parte](docs/img/5-si-parte.png) | ![Scelta della lingua](docs/img/0-lingua.png) |
| ![La guida in inglese](docs/img/2-welcome-english.png) | ![Riconoscimento hardware in inglese](docs/img/3-your-computer-english.png) |
| ![Requisiti di Stambha per macOS 27](docs/img/6-macos27-stambha.png) | ![Quale macOS vuoi installare?](docs/img/7-quale-macos.png) |
| ![La versione di macOS consigliata per questo computer](docs/img/9-macos-consigliato.png) | ![Il controllo dei kext sulla chiavetta](docs/img/10-controllo-kext.png) |

(Nella macchina virtuale di prova l'esito per Stambha è «non adatto»: la
scheda video è virtuale e il disco è da 40 GB. L'ultima schermata è stata
ottenuta con una chiavetta di prova da cui il kext della scheda di rete era
stato tolto apposta.)

## Struttura del repository

```
build.sh                      script principale: produce la ISO
config/
  build.conf                  valori predefiniti (versioni, repository, etichetta)
  packages.txt                pacchetti del sistema live, commentati
  alpine-keys/                chiavi pubbliche Alpine per verificare apk.static
  initramfs-init              init dell'initramfs (trova il supporto, toram, overlay)
  mkinitfs-features/          moduli e file da includere nell'initramfs
  grub.cfg, grub-theme/       menu di avvio
  hackmate.initd              servizio OpenRC  -> /etc/init.d/hackmate
  hackmate-launcher.sh        launcher         -> /usr/local/bin/hackmate-launcher
  local.d-hackmate.start      metodo alternativo di avvio automatico (disattivato)
  glibc-shim.c                libreria di compatibilità (una funzione) per Stambha
  interfaces, inittab         rete di base e console
rootfs-overlay/               file copiati tali e quali nel sistema live
  usr/local/bin/hackmate            wrapper: avvia HackMate da /opt/hackmate
  usr/local/bin/hml-session         ciclo guida -> HackMate o Stambha -> guida
  usr/local/bin/hml-run-hackmate    aggiorna e avvia HackMate, gestisce gli errori
  usr/local/bin/hml-run-stambha     scarica, verifica e avvia Stambha (macOS 27)
  usr/local/lib/hackmate-live/
    guide.py                  procedura guidata (Textual)
    hmli18n.py, i18n.sh       lingua (italiano/inglese) per Python e per la shell
    hmlsys.py                 rete, Wi-Fi, chiavette, orologio: senza interfaccia
    hmlaudio.py               audio sperimentale per Tahoe: IOAudioHDA al posto di AppleALC
    hmlcorrezioni.py          difetti noti corretti sulla chiavetta dopo HackMate, schede dei computer riconosciuti
    hmlanathema.py            Anathema costruito dalla live su un'area di lavoro nel disco fisso
    anathema/                 script di costruzione in Alpine (lo stesso della CI) e correzioni
    hwprobe/                  sonda hardware a basso livello
    hwprobe/stambha.py        requisiti di Stambha confrontati con i fatti rilevati
    hwprobe/macos.py          quale versione di macOS conviene a questo computer
    hwprobe/kexts.py          quali kext deve avere la chiavetta di HackMate
    hwprobe/anathema.py       rapporto hardware nel formato di Anathema (anathema-hwdb)
    check_deps.py             verifica le dipendenze Python di HackMate
  etc/hackmate-live/foot.ini  aspetto del terminale grafico
  etc/modprobe.d/, etc/profile.d/
scripts/
  lib.sh                      funzioni comuni
  01-install-packages.sh      rootfs + pacchetti
  02-install-hackmate.sh      HackMate in /opt/hackmate (+ SSDTTime)
  03-configure-autostart.sh   overlay, servizi, avvio automatico
  04-cleanup.sh               alleggerimento
  05-make-iso.sh              initramfs, squashfs, GRUB, ISO
tests/
  qemu-boot.sh                avvia la ISO in QEMU
  test_guide.py               la guida pilotata come farebbe un utente (anche in inglese)
  test_hmlsys.py              rete, Wi-Fi, chiavette
  test_hmlaudio.py            IOAudioHDA: download, config.plist, ripristino
  test_hmlcorrezioni.py       correzioni automatiche: cosa cambia, copia di riserva, ripristino
  test_hmlanathema.py         Anathema: area di lavoro, avvio della costruzione, avanzamento
  test_hwprobe_*.py           la sonda hardware su macchine simulate
.github/workflows/            build della ISO e Release automatiche su GitHub
docs/                         come costruire, come usare, limitazioni (it/en)
iso/                          qui finisce la ISO (non versionata)
```

## Scelte tecniche, e perché

Il criterio, come chiede la specifica, è stato "semplice e robusto":
quando c'erano due strade si è scelta quella con meno parti in movimento,
e dove qualcosa può fallire c'è sempre un ripiego.

### Sistema di base

| Scelta | Perché |
|---|---|
| **Alpine Linux `latest-stable`** (oggi v3.25) | Piccola, musl + busybox, pacchetti aggiornati. Il ramo stabile corrente ha già `py3-textual` 8.x, la versione richiesta da HackMate. `--alpine-branch` permette di fissarne uno. |
| **`linux-lts`** | Il kernel con il supporto hardware più ampio tra quelli Alpine; con i moduli non necessari rimossi (multimedia, InfiniBand, file system di rete...). |
| **OpenRC** | L'init nativo di Alpine: nessun motivo per cambiarlo. |
| **eudev** (non mdev) | HackMate e la sonda usano `lsblk`, `/dev/disk/by-*`, proprietà dei dispositivi: con udev sono affidabili. |
| **`gcompat`** | Alcuni strumenti scaricati da HackMate sono compilati per glibc, e così lo strumento di Stambha. |

### Build

| Scelta | Perché |
|---|---|
| **`apk.static` firmato, non una ISO o un minirootfs di partenza** | Un solo file da scaricare, la cui **firma viene verificata** con le chiavi Alpine incluse nel repository. Da lì in poi tutto arriva dai repository firmati di Alpine. |
| **Ambiente di build Alpine in chroot** (`work/builder`) | L'host non deve avere xorriso, GRUB, squashfs-tools...: bastano `tar`, `openssl`, `chroot`. La build è identica su qualsiasi distribuzione. |
| **Cinque script numerati** | Uno per fase, leggibili dall'inizio alla fine. La specifica ne prevedeva quattro: il quinto (`05-make-iso.sh`) separa la creazione della ISO dalla pulizia. |
| **`--resume`** | Rifà solo configurazione e ISO in circa un minuto: comodo quando si lavora sulla guida. |
| **squashfs zstd -19, blocchi da 1 MB** | Decompressione molto più rapida di xz (avvio più veloce) con una ISO praticamente uguale: 422 MB contro i 411 MB misurati con `--comp xz`. |

### Avvio

| Scelta | Perché |
|---|---|
| **GRUB con `grub-mkrescue`** | Un solo strumento produce una ISO ibrida BIOS + UEFI, valida sia come CD sia scritta su chiavetta. Niente combinazione syslinux + GRUB da mantenere. |
| **initramfs con init proprio** (via `mkinitfs`) | L'init standard di Alpine è pensato per installazioni "diskless" con apkovl; qui serve una cosa sola: trovare il supporto con etichetta `HACKMATE_LIVE`, montare lo squashfs, mettere sopra un overlay tmpfs. Sono 200 righe di shell commentate, con una schermata d'emergenza in italiano e inglese se il supporto non si trova. |
| **`toram` automatico da 3 GB di RAM** | Con il sistema in memoria la chiavetta di avvio è libera: si può togliere o riusare come destinazione ("basta una chiavetta"). Sotto soglia si resta sul supporto, senza rischiare di esaurire la RAM. |
| **`nomodeset` + `gfxpayload=keep` come predefinito** | Lo schermo resta quello preparato dal firmware e il kernel lo usa tramite `simpledrm`: funziona con qualsiasi scheda video senza driver né firmware (che infatti non sono inclusi). Le alternative sono nel menu. |
| **Dipendenze OpenRC precalcolate** | OpenRC a ogni avvio ricostruirebbe la mappa delle dipendenze: su un sistema live è sempre la stessa, quindi si calcola in fase di build. |
| **`log_buf_len=4M`** | HackMate cerca informazioni sull'hardware in `dmesg`: il buffer più grande evita che le prime righe vadano perse. |

### Avvio automatico di HackMate

| Scelta | Perché |
|---|---|
| **Servizio OpenRC `hackmate` con `supervise-daemon`** | È il metodo principale indicato dalla specifica. Il supervisore rilancia l'interfaccia se si chiude, quindi l'utente non resta mai davanti a uno schermo vuoto. |
| **`use net` invece di `need net`** | Differenza voluta rispetto alla specifica. Con `need net` un cavo scollegato impedirebbe al servizio di partire: schermo nero senza spiegazioni. Così l'interfaccia parte sempre ed è la guida a dire, in chiaro, che manca Internet e come rimediare. |
| **`dhcpcd` in background** | Non blocca l'avvio in attesa di un indirizzo e gestisce da solo cavo, Wi-Fi e tethering USB appena compaiono. |
| **Launcher con ripiego** | Prova la modalità grafica; se non compare entro pochi secondi passa alla console di testo e se lo ricorda. Lo stesso programma funziona in entrambe. |
| **`/etc/local.d/hackmate.start`** | Il metodo alternativo previsto dalla specifica è incluso ma non eseguibile, per non avviare due interfacce. |
| **Nessun login** | Il sistema è monoutente (root) e non offre servizi di rete: non c'è niente da proteggere con una password, e chiederla sarebbe solo un ostacolo. Le console 2 e 3 offrono una shell a chi sa cosa farne. |

### Interfaccia

| Scelta | Perché |
|---|---|
| **cage + foot** (Wayland in modalità chiosco, disegno software `pixman`) | La console di Linux ha 16 colori, pochi simboli e caratteri piccoli sugli schermi ad alta risoluzione. Un terminale grafico a tutto schermo dà colori veri, caratteri dimensionati sulla risoluzione e mouse. Il costo sono circa 60 MB di ISO (Mesa/LLVM sono dipendenze di wlroots anche se non usate). |
| **`seatd-launch`** | Concede a cage l'accesso a schermo e tastiera senza logind/elogind. |
| **Guida in Python + Textual** | Sono già nella ISO perché servono a HackMate: nessuna dipendenza in più. |
| **Guida *prima* di HackMate, non modifiche a HackMate** | HackMate viene aggiornato spesso: modificarlo vorrebbe dire rincorrerlo. La guida gli sta intorno e gli passa solo un file (`--spec`), che HackMate già prevede. |
| **Solo ASCII in modalità testo** | La console non ha i simboli grafici: la guida usa `[OK]`, `[!!]`, `->` e funziona fino a 80×25. |
| **Due lingue, testi affiancati nel codice** (`L("Avanti", "Next")`) | Con due sole lingue un catalogo di traduzioni separato è solo un file in più che resta indietro: così chi cambia una frase vede subito anche l'altra. La scelta sta in `/run/hml/lang`, letta anche dagli script di shell; `hml.lang=it\|en` al boot salta la domanda. Menu di avvio e messaggi dell'initramfs, che vengono *prima* della scelta, sono scritti in entrambe le lingue. |
| **Tastiera italiana predefinita, F2 per cambiarla** | La conferma finale di HackMate richiede di scrivere `/`: con la tastiera sbagliata sarebbe un rompicapo. |

### HackMate

| Scelta | Perché |
|---|---|
| **`git clone` in `/opt/hackmate`, solo `src/`** | Come da specifica; il clone "sparse" evita documentazione e file non necessari. |
| **`py3-textual` da Alpine, niente `pip` in build** | La versione di Alpine soddisfa il vincolo di HackMate (`textual>=8,<9`): niente virtualenv, niente compilazioni. `pip` resta nel sistema solo per il caso in cui un aggiornamento di HackMate chieda una dipendenza nuova. |
| **Aggiornamento all'avvio con `git`** | HackMate si aggiornerebbe comunque da solo, chiedendo conferma in inglese. Lo fa `hml-run-hackmate` prima, in silenzio, con un limite di tempo; se la nuova versione non parte si può tornare a quella inclusa. `hml.noupdate` lo disattiva. |
| **SSDTTime già incluso, con `iasl` di Alpine** | HackMate scarica SSDTTime e un `iasl` compilato per glibc che su Alpine non funzionerebbe: la build li prepara in anticipo collegando l'`iasl` nativo. |
| **Cache della Recovery disattivata con poca RAM** | HackMate tiene una seconda copia della Recovery come cache: utile su un PC, inutile in un sistema che vive in RAM. Sotto i 6 GB disponibili viene evitata. |

### macOS 27 con Stambha

| Scelta | Perché |
|---|---|
| **Una seconda strada, non una sostituzione** | macOS 27 non esiste per x86: HackMate e OpenCore non possono installarlo. [Stambha](https://github.com/garvitsurana271/stambha) (GPL-2.0, costruito su [Stela](https://github.com/tylertms/Stela)) fa un'altra cosa: avvia il macOS per Apple Silicon traducendolo. La guida chiede quale strada seguire dopo il riconoscimento dell'hardware; HackMate resta la scelta predefinita. |
| **Controllo dei requisiti nella sonda** (`hwprobe/stambha.py`) | Gli stessi fatti letti a basso livello (CPUID, PCI, SMBIOS, variabili EFI, partizioni in `/sys/block`) vengono confrontati con i requisiti pubblicati da Stambha 0.6.7: CPU x86-64-v2, memoria, UEFI, Secure Boot, scheda video (per ID PCI), disco NVMe o AHCI con 60 GB non allocati, rete. L'esito si vede *prima* di cancellare una chiavetta. |
| **Stambha scaricato al momento, non incluso nella ISO** | Viene aggiornato spesso e pesa 100 MB: una copia inclusa sarebbe presto vecchia. `hml-run-stambha` prende l'ultima versione pubblicata dai suoi autori e ne confronta l'impronta SHA-256 con quella pubblicata accanto al file; se non coincide non lo avvia. |
| **`gcompat` + `libgcc` + una libreria di una funzione** | Lo strumento è compilato per glibc. Su Alpine gira con gcompat, tranne che per un simbolo che gcompat non ha (`__res_init`): lo fornisce `config/glibc-shim.c`, caricata solo per Stambha. |
| **Programma di installazione «Online» preselezionato** | Quello «Offline» scaricherebbe circa 18 GB di macOS nella cartella dell'utente, che in un sistema live è la RAM. «Online» scarica solo i file di avvio (circa 0,5 GB); il resto arriva durante l'installazione. |
| **Nessuna modifica a Stambha** | Come per HackMate, la guida gli sta intorno: niente copie modificate da rincorrere, e meriti e segnalazioni restano ai suoi autori. |

### Riconoscimento hardware (`hwprobe`)

Su Linux HackMate riconosce l'hardware leggendo l'output testuale di
`lspci`, `/proc/cpuinfo` e `dmesg`. Funziona nei casi comuni ma ha errori
sistematici. La sonda di HackMate-Live legge le stesse informazioni alla
fonte e corregge il profilo che HackMate userà:

| Fonte | Cosa se ne ricava |
|---|---|
| CPUID (`/dev/cpu/*/cpuid`, `/proc/cpuinfo`) | famiglia/modello/stepping reali → generazione e piattaforma anche quando il nome commerciale inganna (Pentium, Celeron, "Core 7 150U", Comet Lake scambiato per Ice Lake) |
| Spazio di configurazione PCI (`/sys/bus/pci`) | classe, ID, sottosistema e **percorso completo attraverso i bridge** di GPU, audio, rete, NVMe, Thunderbolt, USB4, VMD/RST |
| Codec HDA (`/sys/class/sound`, `/proc/asound`) | il codec analogico vero (non quello HDMI), con i nomi OEM Dell/HP/Lenovo ricondotti al modello Realtek |
| SMBIOS/DMI grezzo | modello, tipo di chassis (portatile o fisso senza indovinare dalla batteria), memoria, BIOS |
| ACPI (`/sys/firmware/acpi`) | touchpad I2C vero o PS/2, tabelle presenti |
| Variabili EFI, MSR 0xE2 | Secure Boot, modalità UEFI/Legacy, CFG Lock |

Errori di HackMate su Linux che vengono corretti (riscontrati leggendo
`hardware.py`):

1. il produttore della CPU resta `genuineintel`/`authenticamd` mentre il
   resto del programma confronta con `intel`/`amd` (saltano SSDT e quirk);
2. l'indirizzo PCI viene letto senza il numero di bus: i dispositivi
   dietro un bridge risultano sul bridge principale;
3. alcune CPU di 10ª generazione vengono trattate come Ice Lake;
4. Pentium, Celeron, Core m e i nuovi "Core 7" risultano di generazione 0;
5. viene letto solo il primo codec audio (spesso quello HDMI);
6. qualsiasi "i2c" nei messaggi del kernel fa scegliere il driver I2C per
   il touchpad, anche quando è PS/2;
7. il tipo di macchina dipende dalla sola presenza di una batteria.

Le correzioni vengono passate a HackMate con la sua opzione `--spec`, solo
se servono; ognuna è elencata con la motivazione nella guida e nel
rapporto. Dove il dato non è certo la sonda **non** corregge e lo annota.
Dai fatti rilevati nascono anche i controlli preventivi: Secure Boot
attivo, avvio Legacy, SATA in modalità RAID/RST, VMD, SSD incompatibili,
GPU non supportate, e così via.

Dagli stessi fatti nascono altre due risposte, entrambe solo informative:

- **quale macOS scegliere** (`hwprobe/macos.py`). L'elenco delle versioni
  possibili viene chiesto a HackMate stesso (`recovery.compatible_versions`),
  così coincide con quello che l'utente vedrà; da lì la sonda scende alla
  versione più recente che non aggiunge limiti all'hardware rilevato,
  applicando quelli documentati dalle
  guide Dortania (AVX2, SSE4.2, driver delle grafiche Intel e AMD più
  vecchie, audio analogico assente in Tahoe). Ogni limite compare con la
  sua spiegazione;
- **quali kext deve avere la chiavetta** (`hwprobe/kexts.py`). A lavoro
  finito la guida legge `EFI/OC/Kexts` e segnala se manca il driver di un
  componente riconosciuto. Non scarica e non aggiunge nulla: aggiungere un
  kext vuol dire anche scriverlo in `config.plist` nell'ordine giusto, ed è
  il mestiere di HackMate. Un test confronta le regole con la selezione di
  HackMate, così il controllo non dà falsi allarmi quando HackMate cambia;
- **un rapporto hardware per Anathema** (`hwprobe/anathema.py`), progetto
  di ricerca per macOS 27 senza OpenCore. I giudizi vengono dal loro
  database ([anathema-hwdb](https://github.com/summythq/anathema-hwdb),
  licenza MIT): la sonda usa lo stesso ordine di ricerca della loro
  libreria (identificativo con sottosistema, identificativo, regola di
  classe più specifica) e prepara la segnalazione nel loro modello. I test
  ripetono, sulla copia inclusa, quelli della loro libreria.

## Differenze rispetto alla specifica

| Specifica | Realizzazione | Motivo |
|---|---|---|
| partire da una ISO/minirootfs Alpine | `apk.static` firmato + repository | un solo file verificato, niente archivi da estrarre |
| `need net` nel servizio | `use net` | l'interfaccia deve partire anche senza rete, per poterlo spiegare |
| quattro script in `scripts/` | cinque (+ `lib.sh`) | la creazione della ISO ha uno script suo |
| HackMate avviato direttamente | procedura guidata, poi HackMate | richiesta successiva: interfaccia chiara, passi guidati |
| dipendenze con `pip`/venv | pacchetto `py3-textual` di Alpine | stessa versione, meno parti |
| console di testo | terminale grafico con ripiego sulla console | leggibilità; il ripiego garantisce la robustezza |
| – | sonda hardware `hwprobe` | richiesta successiva: riconoscimento più preciso, a basso livello |
| – | scelta della lingua, italiano o inglese | richiesta successiva |
| – | seconda strada: macOS 27 con Stambha | richiesta successiva; macOS 27 non è installabile con HackMate |

Criteri di completamento della specifica:

| Criterio | Stato |
|---|---|
| `build.sh` produce una ISO avviabile | sì, verificato |
| UEFI e Legacy BIOS | sì, verificati entrambi in QEMU |
| avvio in RAM, rete via DHCP | sì, verificati in QEMU |
| HackMate parte da solo, come root, senza login | sì, verificato (preceduto dalla guida) |
| ISO sotto i 600-700 MB | sì: circa 580 MB |
| HackMate entro 30-40 secondi | **stimato, non misurato**: senza KVM l'emulazione è 10-20 volte più lenta dell'hardware reale (circa 2 minuti nella VM di prova) |
| errori gestiti in modo comprensibile | sì: ripiego grafico → testo, guida per la rete, menu di recupero se HackMate o la guida si chiudono male |
| limitazioni documentate | [docs/limitazioni.md](docs/limitazioni.md) |

## Sicurezza e riservatezza

- La build verifica la firma di `apk.static` e usa solo repository Alpine
  firmati; HackMate e SSDTTime vengono clonati via HTTPS da GitHub.
- Il sistema live non ha servizi in ascolto sulla rete, non ha password e
  non salva nulla sul computer: allo spegnimento sparisce.
- HackMate-Live non invia dati. Per verificare la connessione apre una
  connessione a `github.com` e a `osrecovery.apple.com`, gli stessi server
  da cui HackMate scaricherà.
- HackMate, a sua volta, contatta GitHub e Apple e chiede il consenso
  prima di condividere un riepilogo dell'hardware.
- Stambha viene scaricato da GitHub solo se scegli la strada per macOS 27;
  l'impronta SHA-256 del file viene confrontata con quella pubblicata dagli
  autori. Poi è Stambha a scaricare macOS dai server Apple.
- Il rapporto hardware salvato sulla chiavetta non contiene la chiave di
  Windows del PC (tabelle ACPI MSDM e SLIC) né la tabella SMBIOS grezza con
  numero di serie e UUID: quelle tabelle non vengono copiate.

## Licenza

Gli script e i file di questo repository sono distribuiti con licenza MIT
(vedi [LICENSE](LICENSE)). La ISO contiene software di terzi con le
rispettive licenze: Alpine Linux, kernel Linux, firmware, HackMate (MIT),
SSDTTime. [Anathema](https://github.com/summythq/anathema) e i suoi
[driver](https://github.com/summythq/anathema-drivers) (MIT, con parti di altri
autori sotto le loro licenze) si scaricano quando si costruisce macOS 27: nella ISO
ci sono solo le nostre correzioni. Stambha (GPL-2.0) **non** è nella ISO: viene scaricato dal suo
repository quando lo si usa, senza modifiche. macOS è software Apple: installarlo su hardware non Apple può
violarne la licenza.
