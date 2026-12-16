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
  - `completa`: in più scarica da Apple macOS 27.3 beta (26C5056a) e le intestazioni dell'SDK di
    macOS, esegue i passi Linux della pipeline ufficiale (05, 20, 30, 40, 50, 81, 82, 70) e avvia
    il risultato in QEMU (passo 90). Richiede `LICENZE_APPLE=AGREE`, cioè che chi la avvia abbia
    letto e accettato le licenze Apple, e circa 100 GB su `/work`.
- `m27src-b2e6c1d.Cargo.lock` — alla versione fissata il `Cargo.lock` di m27src nel codice ufficiale
  è rimasto indietro rispetto alle dipendenze di `anathema-media` (aggiornamento automatico #80) e
  la compilazione con `--locked` si ferma, anche nella loro pipeline. Questo file aggiunge solo le
  versioni richieste: 35 su 36 sono quelle già fissate nel `Cargo.lock` principale del progetto,
  l'unica in più è `autocfg 1.5.2` (usato solo durante la compilazione).

Il workflow `.github/workflows/anathema-prova.yml` esegue la fase `strumenti` a ogni modifica di
questa cartella; la fase `completa` si avvia a mano dalla scheda Actions. Vengono caricati solo i
registri di testo e gli strumenti compilati: nessun file Apple.

- `patches/` — correzioni al codice ufficiale che non sono ancora state accolte lì. Lo script le applica
  dopo aver scaricato il codice; ognuna spiega perché e da dove viene:
  - `01-udif-blocchi-giganti.patch`: `SharedSupport.dmg` di macOS 27.3 contiene un blocco non compresso
    da 13 GiB che `anathema-media` caricava tutto in memoria, così l'estrazione (passo 05) veniva uccisa
    anche con 15 GB di RAM (provato su GitHub). Da tejaskhanna989/anathema_unofficial_installer (MIT).
