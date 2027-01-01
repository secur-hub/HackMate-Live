# Anathema dentro Alpine (prova)

[Anathema](https://github.com/summythq/anathema) avvia macOS 27 sui PC con un proprio caricatore,
senza OpenCore. È un progetto di ricerca. Questa cartella serve a dimostrare che la sua costruzione
per Linux funziona dentro **Alpine**, la base di HackMate-Live, prima di portarla nella live come
strada sperimentale che lavora sul disco fisso.

- `costruisci-in-alpine.sh` — eseguito come root in un contenitore Alpine 3.25 con `/work` montato:
  - `strumenti`: compila dal codice ufficiale, a una versione fissata (`ANATHEMA_REV`),
    `anathema-media`, `anathema-kextld`, `m27aot`, `m27src` (con `liblzraven` alla versione che
    indica il progetto), il caricatore UEFI e gli oggetti di runtime del ricompilatore senza SDK
    Apple (`--sdkfree`, che il progetto dichiara identici a quelli fatti su Mac). Nessun file Apple.
  - `completa`: in più scarica da Apple macOS 27.3 (26C62, con il KDK 26C60) e le intestazioni dell'SDK di
    macOS, esegue i passi Linux della pipeline ufficiale (05, 20, 30, 40, 50, 81, 82, 70) e avvia
    il risultato in QEMU (passo 90). Richiede `LICENZE_APPLE=AGREE`, cioè che chi la avvia abbia
    letto e accettato le licenze Apple, e circa 100 GB su `/work`.
  - `intel`: rifà solo il caricatore di una copia già pronta, con i driver grafici Intel di Tahoe. Usa
    `intel/chiavetta-intel.sh`, `intel/memoria-kbl.py` e `intel/HMLGraficaIntel/`, che qui non ci sono: li copia
    `scripts/03-configure-autostart.sh` da `tools/ricerca-igpu/` quando si crea la ISO.
    Con `HML_METAL=1` prepara anche Metal (`intel/metal-pezzi.sh`: il driver di Tahoe ricostruito e
    `HMLMetalAdattatore`), che la fase `scrivi` mette nel disco scelto. La prova senza file Apple è
    `tools/ricerca-igpu/prova-metal-live/`.
    Con `HML_RETE=wifi` aggiunge `itlwm` 2.3.0 (scaricato dalla release ufficiale, sha256 fisso) e gli adattatori
    Ethernet USB. `wifi-rete.py` toglie le reti d'esempio degli autori e, nella fase `scrivi`, mette nel disco la rete di
    `HML_WIFI_SSID` e `HML_WIFI_CHIAVE`.
    Con `HML_RETE=anawifi` (strada separata, per le schede che itlwm non conosce, come la Wireless-AC 9560 dei NUC8)
    aggiunge la rete Ethernet di Anathema e il loro driver Wi-Fi `AnathemaWiFi` (`M27_NET=1 M27_WIFI=intel`): 9260,
    9560, 9462, 9461, AX200, AX201, AX101, AX203, AX210, AX211. Il firmware Intel lo scarica il passo 70 da
    linux-firmware (impronte fissate da Anathema) e la licenza di Intel va in `\anathema\LICENCE.iwlwifi_firmware`.
    Per macOS è una scheda Ethernet; `wifi-anathema.py`, nella fase `scrivi`, mette la rete di `HML_WIFI_SSID` e
    `HML_WIFI_CHIAVE` negli argomenti di avvio del disco (`anxwifi_ssid=`, `anxwifi_psk=`, con `%XX` per spazi e
    simili: `patches/VERSIONE/05-wifi-nome-con-spazi.patch`). Dopo l'avvio la rete si cambia anche dal Terminale con
    `sudo sysctl -w net.anxwifi.ssid="NOME" net.anxwifi.psk="PASSWORD"`.
    Con la piattaforma `59160000` (quella dei portatili Kaby Lake, come il Latitude 5285) accende da sola i driver da
    portatile di Anathema (`M27_LAPTOP=1`: batteria, alimentatore, coperchio, EC e, prima del loro `main` d7a1104, anche
    tastiera e touchpad I2C); `HML_PORTATILE=0` o `1` sceglie a mano. L'audio dell'ALC225 del Latitude (Dell lo chiama
    ALC3253) va con IOAudioHDA e la correzione `ioaudiohda-realtek-coef.patch` (coefficiente 0x10, bit 9, come Linux).
- `disco-intero/` — il servizio di launchd che «scrivi» mette nel volume di macOS quando il disco è più grande del
  sistema (almeno 2 GiB in più): `allarga-disco.sh` e `org.hackmate.allarga-disco.plist`. «scrivi» lascia lo spazio
  libero dopo la partizione 2 (sgdisk -e) e al primo avvio macOS allarga da solo partizione e contenitore APFS
  (`diskutil apfs resizeContainer <partizione> 0`), scrive l'esito in
  `/Library/Logs/HackMate/allarga-disco.log` e si toglie (riprova al massimo per tre avvii). Linux e Anathema non sanno
  allargare un contenitore APFS: `anathema-media apfs-edit` cambia i file, non la grandezza. `HML_DISCO_INTERO=0` lo
  spegne. Dal loro `main` d7a1104 in poi: con la lista di
  fiducia l'adattatore Metal arriva dal driver (`metal/.adattatore` = `driver`), senza `DYLD_INSERT_LIBRARIES`.
- `nel-disco/NOME/radice/` — cartelle pronte da mettere nel macOS appena scritto (`HML_NEL_DISCO="NOME ..."`, funzione
  `nel_disco`): ogni file va allo stesso percorso nel volume M27. Solo roba con il nostro nome: `/usr/local/hackmate*`,
  `/Library/Application Support/HackMate*`, `/Library/Logs/HackMate*`, `/Applications/HackMate*.app` e
  `/Library/LaunchDaemons` o `LaunchAgents` con `org.hackmate.*.plist`; mai `com.apple.*`, mai sopra un file che c'è già.
  `assistenza` non può mettere niente in `LaunchDaemons` e `LaunchAgents`: non parte mai da sola.
  `cestino` si mette sempre: un servizio di root che al primo avvio fa un collegamento, perché il Finder usi il Cestino.
- `sottomodulo.sh` — la versione fissata è **installer-v0.1.5** (`070cf06`, 28/12/2026). Da installer-v0.1.3 i driver
  non stanno più nel codice principale ma nel sottomodulo `tools/m27/kext`
  ([anathema-drivers](https://github.com/summythq/anathema-drivers), MIT con parti di altri autori sotto le loro licenze):
  questo script li scarica al commit che il codice principale fissa e controlla che per la nostra versione sia
  `8ed6c7a`. Con le versioni di prima non fa niente. Lo chiamano anche gli script di `intel/`.
- `italiano-macos.py`, `italiano/` — macOS 27 in italiano (passo `usb-italiano`, dopo la password). È il
  valore di base; `no` lascia com'è. `HML_MACOS_LINGUA=it` scrive lingua, paese e misure in `/Library/Preferences/.GlobalPreferences.plist`, e
  `HML_MACOS_TASTIERA=it` la tastiera italiana (scelta) e ABC (di riserva) in `com.apple.HIToolbox.plist` e il menu della
  tastiera nella schermata di accesso (`showInputMenu`). Sono le chiavi che scrive anche `anathema-rootapply`; quelle che
  ci sono già restano. Una sola transazione di `apfs-edit`, poi riletta. Il fuso orario è un collegamento, che `apfs-edit`
  non sa fare: lo mette al primo avvio `org.hackmate.fuso-orario`, che poi si toglie. Esito in `scritto.txt`
  (`lingua=`, `tastiera=`, `it` oppure `no`). La guida dice `no` solo se è in inglese, e per la tastiera anche se con F2 se ne sceglie un'altra.
- `accesso-macos.py` — la password per entrare in macOS (passo `usb-password`, alla fine di `scrivi`). La copia ha
  quella casuale di `gen_credentials.py`; con `HML_ACCESSO=base` o `scelta` lo script legge da stdin quella scelta nella
  guida e rifà `ShadowHashData` nel record dell'utente: stesso formato e giri di Anathema, sale nuovo a ogni disco,
  permessi e proprietario come prima, riletta e controllata. Non lo fa se in quel macOS c'è già un portachiavi. Se non
  riesce rimette il record di prima e vale la password della copia; se si interrompe, decide l'impronta riletta dal disco; se
  non si può sapere, la guida mostra tutte e due le password da provare. La password non va mai in argomenti, variabili dei programmi, registri, `scritto.txt` (che dice solo
  `accesso=base`, `scelta`, `copia` o `incerta-…`) o `hackmate-installato.json`.
- `usb-porte.py` — la mappa delle porte USB (`\anathema\usbmap.txt`, passo `usb-porte` di `scrivi`) per le schede madri in
  `SCHEDE`: MSI MS-7817 e ASUS PRIME Z270-P. Scatta solo con quella scheda e quel controllore; per le altre decide il
  caricatore. PRIME Z270-P: vista su un PC vero, due porte provate (5 e 12); il caricatore scrive «keeping 14 of 26 ports:
  1,5-12,17,21-24». Resta nelle prossime versioni della chiavetta finché serve (vedi sotto, a ogni cambio di base).
- `installato.py` — alla fine di `scrivi` mette nella EFI `\anathema\hackmate-installato.json`: versioni, scelte, i nostri
  file della EFI con grandezza e SHA-256, gli argomenti di avvio nostri (solo nomi ammessi), che cosa abbiamo messo (con SHA-256)
  o cambiato nel volume M27, l'impronta delle nostre correzioni (`patch_impronta`). Niente password, Wi-Fi,
  seriali, UUID o nomi: `xargs*.txt` (e `xkc.bin` con `itlwm`) sono solo segnati «personale»; di quella collezione c'è solo
  `sha256_senza_rete`, con il blocco della rete coperto, che non va messo in nessun rapporto. `patch` e `patch_caricatore`: le
  correzioni usate davvero (`null` se non si sa). Servirà ad aggiornare senza
  reinstallare; F9 «Processori» lo tiene aggiornato. Se non si scrive l'installazione vale lo stesso.
- `m27src-b2e6c1d.Cargo.lock` — alla versione fissata il `Cargo.lock` di m27src nel codice ufficiale
  è rimasto indietro rispetto alle dipendenze di `anathema-media` (aggiornamento automatico #80) e
  la compilazione con `--locked` si ferma, anche nella loro pipeline. Questo file aggiunge solo le
  versioni richieste: 35 su 36 sono quelle già fissate nel `Cargo.lock` principale del progetto,
  l'unica in più è `autocfg 1.5.2` (usato solo durante la compilazione).
- `m27src-9a5310c.Cargo.lock` — lo stesso per v0.1.0-beta1 (9a5310c, macOS 27.3 26C62 con il KDK 26C60): il
  `Cargo.lock` ufficiale ha ancora una riga in più (`windows-sys` fra le dipendenze di un pacchetto) e con `--locked`
  la compilazione si ferma; qui quella riga è tolta, nient'altro cambia.
- `m27src-8083935.Cargo.lock` — lo stesso per installer-v0.1.0 (8083935, stesso macOS 27.3 26C62): è la versione in uso.
- `m27src-a8b20fb.Cargo.lock` — lo stesso per installer-v0.1.2 (a8b20fb): identico a quello della 8083935 (stessa
  riga in più nell'ufficiale). `m27src-d7a1104.Cargo.lock` — per il loro `main` d7a1104: gli autori hanno tolto la riga
  (84d1791c), quindi è identico all'ufficiale e al nostro della 8083935; c'è solo per uniformità. Tutti e due provati con
  `--locked`. `m27src-070cf06.Cargo.lock` — per installer-v0.1.5: identico all'ufficiale.

Da controllare a ogni cambio di base (nuova `ANATHEMA_REV`):

- **Porte USB:** se il caricatore di Anathema sceglie da solo le porte con una presa, togliere la nostra mappa
  (`usb-porte.py`). Guardare `crates/anathema-xboot/src/usbmap.rs`: `port_of` (il numero di una porta USB 3 con `_ADR`
  calcolato), `dead` (una porta senza presa si toglie solo se il suo nodo ha `_ADR` diverso da zero) e la scala `rank` nel ciclo
  `while kept.len() > MAX_PORTS` (oggi tiene le USB 3 prima delle USB 2). In 0.1.5 non lo fa ancora.
- **Attesa della grafica:** `attesa_grafica.py` si toglie solo quando Anathema pubblica il servizio AppleMobileFileIntegrity
  con il suo metodo (un nome senza metodo può mandare in panic IOAcceleratorFamily2). Guardare se è ancora «codeless» in
  `crates/anathema-core/src/kc.rs` e nel passo 70, e che cosa registra AnathemaAMFI. In 0.1.5 non lo fa. Con un macOS diverso
  da 26C62 il punto va ricontrollato: la costruzione della chiavetta completa si ferma da sola.

Il workflow `.github/workflows/anathema-prova.yml` esegue la fase `strumenti` a ogni modifica di
questa cartella; la fase `completa` si avvia a mano dalla scheda Actions. Vengono caricati solo i
registri di testo e gli strumenti compilati: nessun file Apple.

- `attesa_grafica.py` — IOAcceleratorFamily2 aspetta fino a 10 secondi un servizio che con Anathema non c'è, e intanto lo
  schermo è fermo: succede aprendo i programmi, con ogni grafica Intel (NUC compresi). Qui il limite diventa 1 ms; la risposta
  resta «permesso non concesso». Visto su un PC vero, HD 530: da 15 blocchi in 34 minuti a 0 nei primi 5. La applica
  `chiavetta-intel.sh` alla collezione finale, l'unico posto che ne costruisce una con la grafica Intel; `stato()` la riconosce
  in una collezione già fatta, e `hackmate-installato.json` lo scrive in `attesa_grafica`. L'interruttore è uno, `ACCESA` in `attesa_grafica.py`: con
  `False` tutte le collezioni restano quelle di Apple e i controlli finali lo pretendono, senza rifare la copia.
  Anche la collezione della copia (AMD e grafica non Intel) ha lo stesso driver: `attesa_base` la corregge nella chiavetta completa
  (dove è obbligatoria) e, per una copia di prima, subito prima di scrivere il disco.
- `patches/<versione>/` — correzioni al codice ufficiale che non sono ancora state accolte lì, una cartella per
  versione (le prime 7 cifre di `ANATHEMA_REV`). Lo script le applica dopo aver scaricato il codice; ognuna spiega
  perché e da dove viene. In `9a5310c/` (v0.1.0-beta1) resta solo la 03: la 01 e la 02 sono state risolte dagli
  autori (i blocchi non compressi si leggono sul posto; il passo 20 senza Tahoe); in più la 04
  (`04-aot-senza-cryptex-app.patch`): il passo 40 salta i due programmi della cryptex App (servizi di Safari e delle
  password) che il passo 05 senza Mac non estrae, invece di fermarsi dopo tre ore. In `8083935/` (installer-v0.1.0) ci sono le
  stesse due, senza modifiche, e così in `a8b20fb/` (installer-v0.1.2). In `d7a1104/` (il loro `main` del 24/12, da
  provare) resta solo la 03, rifatta: la 04 non serve più perché il passo 05 estrae anche la cryptex App (763a7b71);
  la 03 aggiunge `DELETE_SRC_ROOT=1`, perché da quella versione il passo 81 fa la lista di fiducia (trust cache)
  leggendo l'albero 27.3, che lo script prima cancellava dopo il passo 50 (ora la cancella il passo 81 appena ha finito
  la lista). Il passo 70 di quella versione non fa una chiavetta senza `trustcache.bin` (o con `M27_TRUST_CACHE=0`):
  la copia personale «risultato» ora la contiene, e `importa` la rimette a posto. In `070cf06/` (installer-v0.1.5): la 03,
  uguale, e la 05 (Wi-Fi con gli spazi) rifatta sul sottomodulo; la 06 (Realtek 1.0.1) è già nel loro codice.
  In `070cf06/` e in `d7a1104/` anche la 08 (`08-aot-optional-a14.patch`, uguale nelle due): il problema A14 di m27aot
  (un Optional di un Optional vuoto, 1 per arm64 e 2 per il runtime Swift x86_64), per cui WeatherIntents cade sempre e
  Meteo cade nella ricerca delle città (SIGSEGV a 0xfffffffffffffff9); è la richiesta #536 di Anathema, non ancora unita.
  Cambia solo il runtime di m27aot, che è dentro ogni programma tradotto: vale per una copia di macOS fatta di nuovo.
  In `070cf06/` anche la 09 (`09-driverkit-dyld-slot.patch`): i dext (driver in spazio utente, come
  com.apple.AppleUserHIDDrivers) cadevano in dyld prima di partire perché il libdyld di DriverKit chiama la tabella di
  dyld x86_64 una voce più indietro; otto spostamenti nella cache dyld di DriverKit (passo 50), dal main di Anathema
  83c5d14c. Anche questa vale per una copia fatta di nuovo. `ripara-meteo` (dalla live della chiavetta nuova) porta in un
  macOS già installato i programmi di Meteo tradotti con la 08 e l'adattatore Metal della chiavetta.
  In `b2e6c1d/`:
  - `01-udif-blocchi-giganti.patch`: `SharedSupport.dmg` di macOS 27.3 contiene un blocco non compresso
    da 13 GiB che `anathema-media` caricava tutto in memoria, così l'estrazione (passo 05) veniva uccisa
    anche con 15 GB di RAM (provato su GitHub). Da tejaskhanna989/anathema_unofficial_installer (MIT).
