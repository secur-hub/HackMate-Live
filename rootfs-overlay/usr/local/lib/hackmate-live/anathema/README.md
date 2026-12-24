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
- `m27src-b2e6c1d.Cargo.lock` — alla versione fissata il `Cargo.lock` di m27src nel codice ufficiale
  è rimasto indietro rispetto alle dipendenze di `anathema-media` (aggiornamento automatico #80) e
  la compilazione con `--locked` si ferma, anche nella loro pipeline. Questo file aggiunge solo le
  versioni richieste: 35 su 36 sono quelle già fissate nel `Cargo.lock` principale del progetto,
  l'unica in più è `autocfg 1.5.2` (usato solo durante la compilazione).
- `m27src-9a5310c.Cargo.lock` — lo stesso per v0.1.0-beta1 (9a5310c, macOS 27.3 26C62 con il KDK 26C60): il
  `Cargo.lock` ufficiale ha ancora una riga in più (`windows-sys` fra le dipendenze di un pacchetto) e con `--locked`
  la compilazione si ferma; qui quella riga è tolta, nient'altro cambia.
- `m27src-8083935.Cargo.lock` — lo stesso per installer-v0.1.0 (8083935, stesso macOS 27.3 26C62): è la versione in uso.

Il workflow `.github/workflows/anathema-prova.yml` esegue la fase `strumenti` a ogni modifica di
questa cartella; la fase `completa` si avvia a mano dalla scheda Actions. Vengono caricati solo i
registri di testo e gli strumenti compilati: nessun file Apple.

- `patches/<versione>/` — correzioni al codice ufficiale che non sono ancora state accolte lì, una cartella per
  versione (le prime 7 cifre di `ANATHEMA_REV`). Lo script le applica dopo aver scaricato il codice; ognuna spiega
  perché e da dove viene. In `9a5310c/` (v0.1.0-beta1) resta solo la 03: la 01 e la 02 sono state risolte dagli
  autori (i blocchi non compressi si leggono sul posto; il passo 20 senza Tahoe); in più la 04
  (`04-aot-senza-cryptex-app.patch`): il passo 40 salta i due programmi della cryptex App (servizi di Safari e delle
  password) che il passo 05 senza Mac non estrae, invece di fermarsi dopo tre ore. In `8083935/` (installer-v0.1.0) ci sono le
  stesse due, senza modifiche. In `b2e6c1d/`:
  - `01-udif-blocchi-giganti.patch`: `SharedSupport.dmg` di macOS 27.3 contiene un blocco non compresso
    da 13 GiB che `anathema-media` caricava tutto in memoria, così l'estrazione (passo 05) veniva uccisa
    anche con 15 GB di RAM (provato su GitHub). Da tejaskhanna989/anathema_unofficial_installer (MIT).
