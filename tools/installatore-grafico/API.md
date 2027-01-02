# Installatore grafico: il contratto con il servizio locale

L'installatore grafico (`web/`) è una pagina sola (HTML, CSS e JavaScript, senza librerie e senza Internet) che parla in
JSON con un piccolo servizio della live, in ascolto **solo su 127.0.0.1**. Il servizio serve anche i file di `web/` e
chiama le funzioni di `rootfs-overlay/usr/local/lib/hackmate-live/hmlanathema.py`: la pagina non decide niente da sola su
dischi, driver o passi, mostra e chiede conferma.

Con `index.html?finto=1` la pagina usa i dati finti di `web/finto.js` (stessa forma delle risposte qui sotto): serve per
sviluppare e per le immagini dello schermo (`schermate.js`).

## Regole comuni

- Tutte le richieste hanno `?lingua=it` o `?lingua=en`: i testi che arrivano dal servizio (`why`, `esp_why`, `contents`,
  `righe`, `errore`…) sono già nella lingua scelta (`hmli18n`).
- Risposte `200` con JSON. Un errore del servizio: `500` con `{"ok": false, "errore": "testo"}`; la pagina riprova da
  sola dopo qualche secondo.
- Le `POST` hanno il corpo in JSON (`Content-Type: application/json`). Il servizio rifiuta le richieste che non vengono
  da `127.0.0.1` e quelle con un `Origin` o un `Host` diverso dal suo (niente pagine di Internet che chiamano il servizio).
- Misure sempre in **byte**, settori in unità del disco (`sector`, di solito 512).

## GET /api/stato

```json
{"fase": "pronto", "pronto": true, "dove": "chiavetta", "versione": "macOS 27.3 · Anathema 0.1.2",
 "spazio_minimo": 36507222016, "avanzamento": { "...": "come /api/avanzamento" }}
```

- `fase`: `"pronto"` (si può installare), `"costruzione"` (macOS si sta ancora preparando), `"installazione"` (una
  scrittura del disco è in corso: la pagina va subito al passo Installazione), `"finito"`, `"errore"`.
- `pronto`: c'è un macOS 27 pronto da copiare (`built()`, o la copia sulla chiavetta completa: `on_stick()`).
- `dove`: `"chiavetta"` o `"area"` (area di lavoro sul disco). `spazio_minimo`: `TARGET_BYTES`.

## GET /api/hardware

Il riepilogo di hwprobe (`hwprobe.report.summary`), più quattro righe brevi per la scheda in alto.

```json
{"tipo": "desktop", "modello": "PC fisso · scheda madre Intel H170", "processore": "Intel Core i5-6500 · 4 core · 3,2 GHz",
 "memoria": "16 GB DDR4", "grafica": "Intel HD Graphics 530",
 "righe": [["Modello", "PC fisso (scheda madre H170)"], ["Processore", "…"], ["Scheda grafica", "…"]]}
```

## GET /api/dischi

L'elenco di `install_targets()` (ramo `prova/f33a`), con in più per ogni disco usabile il campo `places`, che è
`install_places(d)` (ramo `prova/f33b`) più `sector` e `total` (settori del disco). Per i dischi con `ok` falso
`places` è `null`. La pagina accetta lo stesso oggetto anche sotto il nome `free` (se non è una lista).

```json
[{"dev": "/dev/nvme0n1", "name": "nvme0n1", "model": "Samsung SSD 970 EVO Plus 500GB", "size": 500107862016,
  "usb": false, "kind": "nvme", "contents": ["FAT32 100 MB (Windows)", "NTFS Windows 299 GB"], "windows": true,
  "macos": false, "empty": false, "boots": ["Windows"], "unknown": false, "open": [], "ok": true, "why": "",
  "places": {"gpt": true, "why": "", "table": "impronta", "sector": 512, "total": 976773168,
             "esp": {"n": 1, "dev": "/dev/nvme0n1p1", "free": 74448896}, "esp_why": "…",
             "free": [{"start": 586860544, "end": 976773134, "size": 199635927552, "ok": true, "why": ""}],
             "parts": [{"n": 3, "dev": "/dev/nvme0n1p3", "size": 299400000000, "what": "NTFS (Windows)",
                        "label": "Windows", "ok": true, "why": "", "start": 239616, "end": 584999615}],
             "need_free": 36299431936, "need_part": 36299431936, "keep": ["/dev/nvme0n1p1 FAT32 (EFI)", "…"],
             "bitlocker": false, "raid": false}},
 {"dev": "/dev/sdb", "name": "sdb", "model": "…", "ok": false,
  "why": "è la chiavetta di HackMate-Live, da cui è partito il computer", "places": null, "...": "…"}]
```

Prima i dischi usabili, poi gli altri (come `install_targets()`): anche la chiavetta della live c'è, spenta, con il
motivo. Nella pagina: «Tutto il disco» sempre; «Spazio libero» se `places.gpt` e almeno un `free` con `ok`; «Una
partizione» se almeno una `parts` con `ok`. Di base si propone lo spazio libero se c'è (non si cancella niente).

## GET /api/driver

`intel_plan()` (o `plan_without_intel()`), più i nomi leggibili delle schede e il consiglio sui processori:

```json
{"name": "Intel HD Graphics 530", "model": "skl", "metal": "desktop", "network": "wifi", "network_id": "8086:15b8",
 "network_name": "Intel I219-V", "wifi": "8086:24fd", "wifi_name": "Intel Wireless-AC 8265", "wifi_driver": "itlwm",
 "audio": "ioaudiohda", "audio_codec": "Realtek ALC887", "laptop": false, "needs_mb": 0, "opengl": true,
 "cpu": {"sockets": 1, "cores": 4, "threads": 4, "default": "tutti", "try": true, "why": ""}}
```

- `network_name`, `wifi_name`: facoltativi (dal riepilogo di hwprobe); senza, la pagina mostra l'ID.
- `cpu`: `cpu_advice()`. `{}` intero se la live non ha i driver Intel: la pagina dice «nessun driver per questa grafica».
- Colori nella pagina: grafica verde (giallo se `needs_mb`: va alzata la DVMT), Metal giallo «sperimentale» (rosso se
  `metal` è `"no"` o `"never"`), rete verde se `network` e `network_id`, Wi-Fi verde se `wifi` (grigio se manca), audio
  verde se `audio`, processori verde con `default` `"tutti"`, giallo con `"1"`.

## GET /api/utente

`disk_login()` dopo la scrittura: `{"utente": "anathema", "password": "…", "quale": "base"}`. Prima della fine la pagina
non la chiede. La password non va nei registri del servizio.

## POST /api/installa

```json
{"disco": "/dev/nvme0n1", "nome": "nvme0n1", "modo": "libero", "inizio": 586860544, "fine": 976773134,
 "tabella": "impronta", "driver": {"intel": true, "metal": true, "opengl": false},
 "wifi": {"nome": "Rete-di-casa", "password": "…"}, "processori": "tutti", "chiudi_aperte": false}
```

- `modo`: `"intero"`, `"libero"` (con `inizio` e `fine` di uno spazio di `places.free`) o `"partizione"` (con
  `partizione`: il numero `n`). `tabella`: `places.table`, lo script non scrive niente se nel frattempo è cambiata.
- `nome` è quello scritto dalla persona per confermare: il servizio controlla che sia uguale al `name` del disco.
- Il servizio rilegge `install_targets()`, controlla che il disco sia lo stesso (`disk_identity`), chiude le partizioni
  aperte se `chiudi_aperte` (`release_disk`), controlla il Wi-Fi (`wifi_error`), poi avvia la fase «scrivi» come fa la
  guida (`place_extra`, `start_intel` con Metal/OpenGL se scelti, processori con `cpu_default`/scelta).
- `wifi` è `null` se non c'è una rete; `processori` è `"tutti"` o `"1"`.
- Risposta: `{"ok": true}` oppure `{"ok": false, "errore": "testo per la persona"}`.

## GET /api/avanzamento

`progress()` più i passi previsti con i minuti stimati, per la barra e il tempo che manca:

```json
{"done": [["usb-pacchetti", "OK", 1], ["usb-controllo", "OK", 1]], "current": "usb-disco", "failed": "",
 "finished": false, "running": true, "tail": ["…"],
 "previsti": [["usb-pacchetti", 1], ["usb-controllo", 1], ["usb-gpt", 1], ["usb-disco", 9], ["usb-caricatore", 1]],
 "etichette": {"usb-disco": ["Scrittura di macOS 27 sul disco", "Writing macOS 27 to the disk"]}, "fermata": false}
```

- `previsti`: i passi che la fase «scrivi» farà con le scelte fatte, nell'ordine, con i minuti tipici (dai riepiloghi
  delle prove). `etichette` è facoltativo: senza, la pagina usa i nomi di `guide.py` (`STEP_NAMES`).
- `fermata`: vero dopo `/api/annulla`.

## POST /api/annulla

Ferma la scrittura (`stop()`): `{"ok": true}`. La pagina chiede prima una conferma.

## POST /api/riavvia, POST /api/esci (facoltativi)

Nel passo Fine: riavvia il computer (`systemctl reboot`) o chiude l'installatore e torna alla guida di HackMate-Live.
`{"ok": true}`.

## Tutto il sistema della chiavetta (F36)

Da F36 la pagina non fa più solo l'installazione di macOS 27: fa tutto quello che fa la guida testuale (`guide.py`),
con all'inizio la scelta fra **installazione automatica** e **per esperti**. Le chiamate qui sotto si aggiungono a quelle
di sopra, con le stesse regole comuni (`?lingua=`, token, Origin/Host, `200` con JSON, errori come
`{"ok": false, "errore": "…", "codice": "…"}`). Il servizio usa sempre le funzioni della guida (`hmlsys`, `hmlanathema`,
`hmlassist`, `hmlsoloefi`, `hmlpiano`): la pagina non decide niente da sola.

**Token anche su alcune GET.** `piano`, `impostazioni`, `pezzi`, `rete`, `wifi/reti`, `controlli`, `strade`, `chiavette`, `anathema`, `dopo`,
`processori/dischi`, `pause/dischi`, `aggiorna/dischi`, `soloefi` e `assistenza` montano partizioni in sola lettura, accendono il Wi-Fi,
rifanno la rilevazione o mostrano il codice dell'assistenza: vogliono il token come le POST (intestazione `X-HML-Token`
oppure il biscotto `hml_token`, che il browser manda da solo con `fetch` della stessa origine). Senza: `403` con
`"codice": "token"`.

**Conferme.** Nessuna chiamata nuova scrive su un disco senza la stessa conferma che chiede la guida: per le chiamate che
scrivono serve un campo esplicito nel corpo (`"conferma": true`, oppure il nome del disco scritto a mano, oppure
`"licenze": "AGREE"`). Senza, la risposta è `{"ok": false, "codice": "conferma", "errore": "…"}` con il testo della
domanda da mostrare (`"domanda"`), e non succede niente.

### Inizio: lingua, tastiera, automatica o esperti

#### GET /api/inizio

```json
{"lingua": "it", "lingue": [["it", "Italiano"], ["en", "English"]], "lingua_scelta": true,
 "tastiera": "it", "tastiere": [["it", "Italiana"], ["us", "Americana (US)"], ["…", "…"]],
 "modo": "", "strada": "", "prova": false, "versione": "HackMate-Live 1.14",
 "dopo_strumento": "", "batteria": {"laptop": true, "ac": false, "percent": 41}}
```

- `batteria`: `hs.on_battery()` della guida; con `laptop` vero e `ac` falso la pagina chiede di collegare l'alimentatore.

- `modo`: `""` (non ancora scelto), `"automatico"` o `"esperti"` (resta nello stato della guida finché la live è accesa).
- `strada`: l'ultima strada scelta (`"hackmate"`, `"stambha"`, `"anathema"`, `"soloefi"` o `""`).
- `dopo_strumento`: `"hackmate"` o `"stambha"` se la pagina si apre dopo che HackMate o Stambha si sono chiusi
  (la guida in quel caso mostra «Dopo HackMate»): la pagina va al passo «Dopo l'installazione».

#### POST /api/lingua `{"lingua": "en"}` → `{"ok": true, "lingua": "en"}`

Come la scelta della lingua della guida (`set_lang`: vale anche per la guida testuale e per HackMate).

#### POST /api/tastiera `{"codice": "us"}` → `{"ok": true, "tastiera": "us"}`

`hs.set_keymap`. Codici: quelli di `tastiere`.

#### POST /api/modo `{"modo": "automatico"}` → `{"ok": true, "modo": "automatico"}`

### Il piano automatico, gli interruttori, i pezzi

#### GET /api/piano

Le scelte per questo computer (`hmlpiano.piano()`), con le ragioni già nella lingua della richiesta. Nell'installazione
automatica è acceso di base **tutto quello che vale per questo PC**; la persona conferma solo il disco, la password e,
se servono, le licenze Apple (con un clic: il servizio non le dà mai per lei).

```json
{"adatto": true, "esito": "ok", "strada": "anathema", "sistema": "macOS 27 Golden Gate (Anatema)",
 "strada_perche": "macOS 27 Golden Gate (Anatema) è pronto su questa chiavetta e la grafica Intel Iris Plus 655 ha i suoi driver.",
 "driver": {"intel": true, "metal": true, "opengl": false, "scelta": "metal", "pronti": true},
 "rete": {"tipo": "anawifi", "wifi": true, "wifi_driver": "anathema", "perche": "Wi-Fi Intel 9df0 e la rete Intel via cavo.",
          "wifi_live": "Casa"},
 "audio": {"driver": "ioaudiohda", "perche": "Audio Realtek ALC233."},
 "processori": {"valore": "tutti", "perche": "Intel recente con contatore del tempo invariante: …"},
 "disco": {"dev": "/dev/nvme0n1", "modo": "intero", "deciso": true, "perche": "È l'unico disco adatto ed è vuoto.",
           "libero": null, "inizio": null, "fine": null, "partizione": null},
 "assistenza": true, "macos_tahoe": "macOS Tahoe 26", "esperti": ["macOS Tahoe 26"],
 "chiedi": ["disco", "password", "wifi"],
 "avvisi": ["Collega il monitor a una DisplayPort: …"],
 "impostazioni": [{"id": "metal", "titolo": "Metal (accelerazione grafica)", "acceso": true, "modificabile": true,
                   "info": "Accelerazione grafica: finestre, video e programmi più veloci. …"}, "…"],
 "valori": {"driver_intel": true, "metal": true, "opengl": false, "rete": true, "audio": true, "processori": true,
            "attesa": true, "assistenza": true, "disco_intero": true},
 "pezzi": [{"tipo": "grafica", "nome": "Intel Iris Plus 655", "cosa": "driver grafici con Metal", "stato": "si",
            "motivo": "", "interruttore": "driver_intel"}, "…"],
 "licenze_voci": [],
 "installa": {"disco": "/dev/nvme0n1", "modo": "intero", "processori": "tutti",
              "driver": {"intel": true, "metal": true, "opengl": false}, "rete": true, "audio": true, "attesa": true,
              "assistenza": true, "lingua_mac": true}}
```

- `rete.wifi_live` (F36c): la rete Wi-Fi a cui è collegata la live, se macOS avrà il Wi-Fi e la rete è WPA/WPA2 con
  password o aperta (`""` altrimenti). La pagina propone «Usa la stessa rete della live», acceso di base, e manda in
  `POST /api/installa` `"wifi": {"stessa_della_live": true, "nome": "Casa"}`: nome e password li prende il servizio
  (`hs.live_wifi()`, ricordati solo in memoria in `/run/hml/wifi-live.json`, 0600, quando la live si collega con la guida o
  con la pagina); la password non passa mai dalla pagina. Se la live nel frattempo è su un'altra rete:
  `codice: "wifi_live"`. La guida testuale offre la stessa scelta («La stessa rete della live»).
- `licenze_voci` (F36c): con `"licenze"` in `chiedi`, i file gratuiti che si scaricano da Apple
  (`[{"nome", "dimensione"}]`, `dimensione` 0 se non la sappiamo): intestazioni dell'SDK, KDK di macOS 27 e di Tahoe 26, i
  pezzi di Metal da Tahoe se Metal è acceso, il programma di installazione di Tahoe (1,7 GB) se OpenGL è acceso.

- `sistema`: `"macOS 27 Golden Gate (Anatema)"` (il nome scelto dal proprietario) oppure, per la strada HackMate, **la
  versione che HackMate installa davvero su questo PC** (`hmlpiano.nome_hackmate` del consiglio di hwprobe,
  `doc["macos"]["recommended"]["name"]`: «macOS Ventura 13» sui fissi di 4ª-6ª generazione, «macOS Sonoma 14», «macOS
  Sequoia 15»…; «macOS Tahoe 26» solo quando è quella) (`""` se non adatto). Lo stesso nome è in `macos_tahoe`, nei testi
  it/en del piano, nei pezzi («lo prepara HackMate per macOS Ventura 13») e nel `titolo` di `GET /api/strade`. `strada`
  resta l'id tecnico (`"anathema"`, `"hackmate"`). `esperti`: gli altri sistemi possibili, con gli stessi nomi.
- (F36c) Con la chiavetta completa (macOS 27 pronto) e la grafica Intel con i driver la proposta è macOS 27, con tutti i
  driver accesi, e la versione di HackMate è l'alternativa (`esperti`). Con la ISO semplice (macOS 27 non pronto)
  la proposta è HackMate e macOS 27 non è fra le alternative: nell'automatica la pagina non lo mostra come scelta, solo
  il collegamento «Prepara macOS 27 Golden Gate (Anatema) nella guida testuale» (`POST /api/esci {"verso": "anathema"}`).
- `esito`: `"ok"`, `"avvisi"` o `"non_adatto"` (con `adatto` falso: niente installazione automatica; la pagina mostra
  `strada_perche` e propone il modo per esperti).
- Regole (in `hmlpiano.py`, le stesse della guida): driver grafici, rete e Wi-Fi, audio come `intel_plan()`; **Metal
  acceso dove `METAL_TESTED` di hwprobe dice «desktop»** (HD 530, HD 620 dei portatili, Iris Plus 655 e UHD 620 dei NUC8,
  UHD 630 dei fissi dalla 1.14) e il processore ha AVX2, spento ma accendibile dove la guida lo offre lo stesso («never»),
  non disponibile senza AVX2; **OpenGL acceso solo dove la guida lo propone** (la live lo sa fare e c'è posto nell'area:
  sulla chiavetta completa di solito no); tutti i processori dove hwprobe non ha una prova contraria (`cpu_advice`);
  attesa della grafica accorciata; assistenza; **tutto il disco come proposta**.
- `disco.deciso`: vero solo se c'è **un solo** disco adatto, vuoto. Con più dischi, altri sistemi o dati la pagina mostra
  la scelta (con `disco.dev` evidenziato) e la conferma scritta, come sempre. `disco.libero`: lo spazio libero più grande
  (`{"inizio", "fine", "misura"}`), per chi spegne «Usa tutto il disco».
- `chiedi`: sempre `"disco"` e `"password"`; `"licenze"` se i driver (o l'OpenGL) vanno scaricati da Apple: la pagina
  mostra il testo delle licenze e chiama `POST /api/driver/prepara {"usa_impostazioni": true, "licenze": "AGREE"}` solo
  dopo il clic della persona, poi installa; `"wifi"` se ci sarà il Wi-Fi; `"posto"` se «Usa tutto il disco» è spento;
  `"chiavetta"` per macOS Tahoe 26.
- `installa`: il corpo di `POST /api/installa` già fatto dagli interruttori (senza `nome`, `password`, `identita`,
  `tabella`, `wifi`, che la pagina aggiunge dopo le conferme). Campi nuovi di `POST /api/installa`: `rete` e `audio`
  (falsi: i driver senza rete o senza audio), `attesa` (falso: senza l'attesa della grafica accorciata,
  `HML_ATTESA_GRAFICA=0`), `usa_impostazioni` (vero: driver, rete, audio, attesa, processori e assistenza vengono dagli
  interruttori salvati nel servizio, qualunque cosa mandi la pagina). Con `driver.opengl` vero l'OpenGL deve essere già nel
  caricatore (dopo `POST /api/driver/prepara`), altrimenti `codice: "driver_non_pronti"`.

#### GET /api/impostazioni e POST /api/impostazioni

La schermata «Impostazioni installazione» (solo per macOS 27; per macOS Tahoe 26 l'elenco è vuoto: le domande le fa
HackMate).

```json
{"impostazioni": [
   {"id": "driver_intel", "titolo": "Driver grafici Intel", "acceso": true, "modificabile": true, "info": "…"},
   {"id": "metal", "titolo": "Metal (accelerazione grafica)", "acceso": true, "modificabile": true, "info": "…"},
   {"id": "opengl", "titolo": "OpenGL accelerato", "acceso": false, "modificabile": false, "info": "… qui non si può aggiungere …"},
   {"id": "rete", "titolo": "Rete e Wi-Fi", "acceso": true, "modificabile": true, "info": "…"},
   {"id": "audio", "titolo": "Audio", "acceso": true, "modificabile": true, "info": "…"},
   {"id": "portatile", "titolo": "Driver del portatile", "acceso": true, "modificabile": true, "info": "…"},
   {"id": "processori", "titolo": "Tutti i processori", "acceso": true, "modificabile": true, "info": "…"},
   {"id": "attesa", "titolo": "Attesa della grafica accorciata", "acceso": true, "modificabile": true, "info": "…"},
   {"id": "lingua_mac", "titolo": "macOS in italiano", "acceso": true, "modificabile": true, "info": "…"},
   {"id": "assistenza", "titolo": "Assistenza a distanza", "acceso": true, "modificabile": true, "info": "…"},
   {"id": "disco_intero", "titolo": "Usa tutto il disco", "acceso": true, "modificabile": true, "info": "…"}],
 "installa": {"…": "come in /api/piano"}, "chiedi": ["disco", "password"]}
```

- `titolo`: breve, nella lingua della richiesta. `info`: il testo lungo per «Maggiori informazioni» (qui vanno anche gli
  avvisi: provato solo nel simulatore, mai provato, scarica da Apple…). `modificabile` falso: l'interruttore resta
  com'è (per esempio Metal senza AVX2, OpenGL senza posto). Gli interruttori che non valgono per il PC non ci sono
  (`rete` senza una scheda guidabile, `audio` senza codec, `assistenza` se manca, `portatile` su un PC fisso).
- (F36c) `portatile`: i driver di Anathema per batteria, coperchio, tastiera e touchpad, accesi con i driver Intel sui
  portatili come nella guida; spenti = la scelta «solo» della guida (`start_intel(..., laptop="0")`, `HML_PORTATILE=0`).
  `lingua_mac`: macOS in italiano (lingua, paese, fuso di Roma e, con la tastiera italiana nella live, anche quella),
  acceso di base se la guida è in italiano (`macos_italian`); spento: `HML_MACOS_LINGUA=no`, `HML_MACOS_TASTIERA=no`. In
  `POST /api/installa` arrivano come `portatile` e `lingua_mac` (booleani; senza, come la guida).
- `POST /api/impostazioni {"valori": {"metal": false, "attesa": false}}` → la stessa risposta con `"ok": true`. Un id
  sconosciuto o un valore non booleano: `codice: "interruttore"`; cambiare uno non modificabile: `codice:
  "non_modificabile"`. Lo stato resta nel servizio finché la finestra è aperta e vale per `GET /api/piano`,
  `/api/pezzi` e per `POST /api/installa` con `usa_impostazioni`.

#### GET /api/pezzi

La schermata del rapporto hardware: ogni pezzo visto e che cosa si installa o accende per lui (le stesse voci sono in
`piano.pezzi`).

```json
[{"tipo": "processore", "nome": "Intel Core i5-8259U", "cosa": "tutti i processori", "stato": "si", "motivo": "",
  "interruttore": "processori"},
 {"tipo": "grafica", "nome": "Intel Iris Plus 655", "cosa": "driver grafici con Metal", "stato": "si", "motivo": "",
  "interruttore": "driver_intel"},
 {"tipo": "rete", "nome": "Intel I219-V", "cosa": "driver di rete", "stato": "si", "motivo": "", "interruttore": "rete"},
 {"tipo": "wifi", "nome": "Intel Wireless-AC 9560", "cosa": "driver Wi-Fi", "stato": "si", "motivo": "",
  "interruttore": "rete"},
 {"tipo": "audio", "nome": "Realtek ALC233", "cosa": "driver audio", "stato": "si", "motivo": "", "interruttore": "audio"},
 {"tipo": "disco", "nome": "Samsung SSD 970 EVO Plus 500GB /dev/nvme0n1", "cosa": "si può installare qui",
  "stato": "da_scegliere", "motivo": "", "interruttore": "disco_intero"},
 {"tipo": "disco", "nome": "Chiavetta /dev/sdb", "cosa": "niente", "stato": "no",
  "motivo": "è la chiavetta di HackMate-Live, da cui è partito il computer", "interruttore": ""}]
```

- `tipo`: `processore`, `grafica`, `rete`, `wifi`, `audio`, `disco`. `nome`: dal riepilogo di hwprobe (o dall'ID).
- `stato`: `"si"` (si installa o si accende), `"no"` (con `motivo`, per esempio «macOS 27 non ha un driver per questa
  scheda Wi-Fi»), `"da_scegliere"` (dischi: li sceglie la persona). Se un interruttore è spento, il pezzo legato diventa
  `"no"` (o «un processore»). `interruttore`: l'id in `/api/impostazioni` (`""` se nessuno).
- Per macOS Tahoe 26: un pezzo per tipo con `cosa` «lo prepara HackMate per macOS Tahoe 26».

### Rete e Wi-Fi

#### GET /api/rete

(F36c) In più `"collegata": "Casa"`: il nome della rete Wi-Fi a cui è collegata adesso la live (`""` se nessuna).


```json
{"internet": {"ok": false, "stage": "nolink", "message": "Nessun cavo di rete collegato…", "clock_fixed": "", "apple": true},
 "schede": [{"name": "enp0s31f6", "wifi": false, "carrier": false, "ip": "", "driver": "e1000e"},
            {"name": "wlan0", "wifi": true, "carrier": false, "ip": "", "driver": "iwlwifi"}],
 "wifi": "wlan0", "bloccato": {"soft": false, "hard": false}}
```

`?veloce=1` salta la prova vera di Internet (`internet` è `null`). `wifi`: la prima scheda Wi-Fi (`""` se non c'è).

#### GET /api/wifi/reti?scheda=wlan0

```json
[{"ssid": "Rete-di-casa", "signal": -48, "tacche": 4, "freq": 5180, "security": "psk"}]
```

Accende il Wi-Fi se è bloccato via software (`rfkill_unblock`, `wifi_start`), come la guida. `security`: `psk`,
`sae`, `open`, `owe`, `wep`, `eap` (non supportata: la pagina lo dice).

#### POST /api/wifi/collega

```json
{"scheda": "wlan0", "ssid": "Rete-di-casa", "password": "…", "security": "psk"}
```

→ `{"ok": true, "messaggio": "…"}` o `{"ok": false, "errore": "…"}` (`hs.wifi_connect`). La password non va nel registro.

### Il computer: controlli, rapporto, salvataggio

#### GET /api/hardware (già c'è) e GET /api/controlli

```json
{"errore": "", "esito": "warn",
 "controlli": [{"level": "warn", "title": "Secure Boot è acceso", "detail": "…", "fix": "Spegnilo nel BIOS."}],
 "macos": {"status": "ok", "recommended": {"name": "macOS Tahoe 26"}, "reasons": [], "notes": [], "available": ["…"]},
 "stambha": {"verdict": "no", "version": "…", "items": ["…"]},
 "correzioni": 2}
```

Dal rapporto di hwprobe (lo stesso della guida, `cached_hardware()` o `probe_hardware()`). `esito`: `ok`, `warn`, `block`.

#### POST /api/controlli/rifai `{}` → `{"ok": true}`

Rifà la rilevazione (come «Rileva di nuovo»).

#### GET /api/rapporto/destinazioni

```json
{"chiavette": [{"part": "/dev/sdc1", "disk": "sdc", "label": "CHIAVETTA", "fstype": "vfat", "model": "SanDisk Ultra",
                "size": 15500000000, "ok": true, "why": "", "todo": "", "live": false},
               {"part": "", "disk": "sdd", "label": "", "fstype": "", "model": "Verbatim", "size": 16008609792,
                "ok": false, "why": "ha solo partizioni Linux (ext4)", "todo": "Usa un'altra chiavetta …", "live": false}]}
```

(F36c) `hs.save_candidates()` della guida (F34): ogni chiavetta collegata; quelle che non vanno con `ok` falso, il motivo
(`why`) e che cosa fare (`todo`); FAT32, exFAT e NTFS, anche sul disco intero; della chiavetta della live (`live`) solo
uno spazio dati vero con il sistema in memoria. Non si formatta né si cancella niente. `POST /api/rapporto/salva` e
`POST /api/assistenza/copia` accettano solo le voci con `ok` vero (altrimenti `codice: "chiavetta"`).

#### POST /api/rapporto/salva

```json
{"cosa": "hackmate", "part": "/dev/sdc1"}
```

`cosa`: `"hackmate"` (il rapporto hardware di HackMate-Live, cartella «HackMate-Live-Rapporto») o `"anathema"` (il
rapporto per gli sviluppatori di Anathema, cartella «Anathema-Rapporto»). → `{"ok": true, "messaggio": "Salvato…"}`.

### Quale strada

#### GET /api/strade

```json
{"consigliata": "anathema", "sistema": "macOS 27 Golden Gate (Anatema)",
 "strade": [
  {"id": "hackmate", "titolo": "macOS Tahoe 26", "sottotitolo": "con OpenCore, su una chiavetta", "esito": "possibile",
   "perche": "Per questo computer HackMate propone macOS Tahoe 26.", "info": "…"},
  {"id": "anathema", "titolo": "macOS 27 Golden Gate (Anatema)", "sottotitolo": "su un disco di questo computer", "esito": "consigliata",
   "perche": "…", "info": "Usa Anathema, un progetto di ricerca: … Alcuni driver sono stati provati solo in un simulatore."},
  {"id": "stambha", "titolo": "macOS 27", "sottotitolo": "su una chiavetta, altro metodo di avvio", "esito": "non_adatta",
   "perche": "Questo computer non ha i requisiti.", "info": "Usa Stambha: …"},
  {"id": "soloefi", "titolo": "Solo la cartella EFI", "sottotitolo": "ho già macOS su questo computer",
   "esito": "possibile", "perche": "…", "info": "…"}]}
```

Nomi dei sistemi: «macOS Tahoe 26» e «macOS 27 Golden Gate (Anatema)» (Stambha resta «macOS 27», con il suo
sottotitolo). Avvisi e altre parole (ricerca, sperimentale, simulatore) stanno solo in `info` («Maggiori informazioni»). `esito`: `consigliata`, `possibile`, `non_adatta`. Nel modo automatico
si vede solo la consigliata e, più piccolo, «Scegli un altro sistema (esperti)».

#### POST /api/strada `{"strada": "stambha", "anche_se_non_adatta": false}`

→ `{"ok": true}`, oppure `{"ok": false, "codice": "conferma", "domanda": "Stambha qui non si avvierebbe…"}` se la strada
non è adatta e manca `anche_se_non_adatta: true` (la stessa domanda della guida).

### Strada HackMate (fino a Tahoe 26) o Stambha: la chiavetta

#### GET /api/chiavette?strada=hackmate

```json
{"live": "ram", "spiegazione": "HackMate-Live sta funzionando dalla memoria…",
 "chiavette": [{"name": "sdc", "dev": "/dev/sdc", "model": "SanDisk Ultra", "size": 15500000000, "boot": false,
                "contenuto": "FAT32 «CHIAVETTA» 15,5 GB", "ok": true, "why": ""},
               {"name": "sdb", "dev": "/dev/sdb", "model": "…", "boot": true, "ok": true,
                "why": "", "avviso": "Se la scegli, HackMate-Live verrà cancellato dalla chiavetta…"}]}
```

Come il passo «Chiavetta» della guida (`hs.usb_disks`, minimo 4 GB per HackMate, 8 per Stambha).

#### POST /api/chiavetta

```json
{"dev": "/dev/sdc", "conferma": true}
```

→ `{"ok": true, "altri_usb": ["/dev/sdd"]}`. Come «Sì, usa questa»: segna la chiavetta per HackMate/Stambha (si cancella
solo quando la persona dà la conferma finale **dentro** HackMate o Stambha). Senza `conferma` risponde con la domanda.
`altri_usb`: altri dischi USB collegati, da scollegare (la pagina lo dice prima di confermare).

#### POST /api/esci `{"verso": "hackmate"}`

Chiude l'installatore e passa a: `"guida"` (la guida testuale, com'era), `"hackmate"` o `"stambha"` (avvia lo strumento
con la chiavetta scelta, come «Avvia HackMate»), `"soloefi"` (la guida apre «Solo la cartella EFI»), `"anathema"` (la
guida apre la schermata di macOS 27), `"riavvia"`, `"spegni"` (con la domanda della guida). → `{"ok": true}` e la
finestra si chiude; una destinazione sconosciuta → `{"ok": false, "codice": "verso"}` e resta aperta. Senza corpo vale
`"guida"`. Come funziona: il servizio scrive la destinazione in `/run/hml/installatore-uscita`, la guida la legge una
volta sola quando la finestra si chiude (`guide.graphic_request`) e la fa (`apply_graphic_request`); vale sia per il
pulsante della guida, sia per la voce «Grafica completa» del menu F9, sia per la voce di avvio `hml.installatore`.

### Strada macOS 27 (Anathema): preparazione

Le chiamate di sopra (`stato`, `dischi`, `driver`, `installa`, `avanzamento`, `utente`) restano. In più:

#### GET /api/anathema

```json
{"pronto": true, "chiavetta_completa": true, "area_aperta": true, "in_corso": false, "messaggio": "",
 "requisiti": [{"id": "ram", "ok": true, "text": "Memoria: 16 GB…"}, {"id": "uefi", "ok": true, "text": "…"}],
 "aree": [{"dev": "/dev/sda2", "fstype": "ntfs", "label": "Dati", "model": "…", "size": 1000000000000,
           "free": 300000000000, "ok": true, "why": "", "has_area": false, "usb": false}],
 "copie": [{"path": "/run/hml/anathema-copia/…", "kind": "risultato", "size": 9000000000, "name": "…"}]}
```

`requisiti` senza la prova di Internet (`?internet=1` per farla). `aree` e `copie` solo con `?tutto=1` (aprono un momento
le partizioni in sola lettura).

#### POST /api/anathema/area `{"dev": "/dev/sda2", "fstype": "ntfs", "conferma": true}`

Prepara l'area di lavoro (`open_area`, poi `bootstrap` e `source` in sottofondo): crea solo una cartella con un file,
non cancella niente. Senza `conferma` risponde con la domanda della guida. Avanzamento in `GET /api/anathema`
(`messaggio`).

#### POST /api/anathema/costruisci `{"licenze": "AGREE"}`

La costruzione completa (ore), `start("completa", licenses=True)`. Senza `"licenze": "AGREE"` non parte. Avanzamento in
`GET /api/avanzamento`.

#### POST /api/anathema/importa `{"percorso": "…", "chiave": "…"}` oppure `{"url": "https://…", "chiave": "…"}`

Una copia personale cifrata (`start_import`, `start_import_url`). La chiave non va nel registro.

#### POST /api/annulla (già c'è): ferma anche la costruzione e l'importazione.

### Driver Intel, Metal, OpenGL e licenze

#### GET /api/driver (già c'è), in più:

```json
{"…": "come prima",
 "scelte": [{"id": "metal", "testo": "Driver grafici Intel con Metal, la rete e l'audio", "pronta": true,
             "licenze": false, "spazio": ""},
            {"id": "schermo", "testo": "…senza Metal", "pronta": true, "licenze": false, "spazio": ""},
            {"id": "solo", "testo": "Solo i driver grafici Intel", "pronta": false, "licenze": true, "spazio": ""}],
 "opengl_possibile": true, "opengl_spazio": "",
 "note": ["Su questo modello sono stati provati solo in un simulatore…", "Il monitor va collegato…"],
 "licenze_testo": "I driver arrivano dai kit di sviluppo del kernel di macOS 26 e 27… scrivi AGREE.",
 "licenze_testo_opengl": "… in più il programma di installazione di macOS 26 per l'OpenGL… scrivi AGREE.",
 "hdmi_spente": "BCD"}
```

- `pronta`: i driver di quella scelta sono già sulla chiavetta (niente Internet, niente licenze).
- `licenze`: vanno scaricati da Apple: serve `"licenze": "AGREE"` in `POST /api/driver/prepara`.
- `hdmi_spente`: per la UHD 630 dei PC fissi, le prese solo HDMI che restano spente (il monitor va su una DisplayPort).

#### POST /api/driver/prepara

```json
{"scelta": "metal", "opengl": false, "licenze": "AGREE"}
```

Oppure `{"usa_impostazioni": true, "licenze": "AGREE"}`: driver, Metal, OpenGL, rete e audio dagli interruttori
(installazione automatica). `"licenze": "AGREE"` la pagina lo manda solo dopo il clic della persona sul testo delle
licenze.

`start_intel` con le stesse scelte della guida (`metal`, `schermo`, `solo`). → `{"ok": true}` (avanzamento in
`/api/avanzamento`, fase «intel»), `{"ok": false, "codice": "licenze", "errore": "…", "domanda": "…"}` se servono le
licenze e manca `AGREE`, o l'errore della guida (spazio, chiavetta da aggiornare, memoria del BIOS).

(F36c) Dopo il via, `GET /api/avanzamento` ha in `previsti` i passi della preparazione: con le licenze prima
`["intel-scarica", 6]` (i file gratuiti di Apple: nello script è la prima parte di `intel-driver`, e il servizio lo dà per
finito quando nel registro compare il primo titolo dopo quello dei KDK), poi `intel-driver`, `metal-pezzi`,
`intel-opengl` se scelti.

#### POST /api/driver/togli `{"conferma": true}` → `{"ok": true, "messaggio": "…"}` (`remove_intel`).

### Utente e password di macOS 27

#### GET /api/accesso

```json
{"utente": "anathema", "utente_modificabile": false, "password_proposta": "Hackmate2026!", "minimo": 8, "massimo": 64,
 "tastiera_italiana": true, "avviso": "Quella proposta è scritta in un progetto pubblico: la conoscono tutti…"}
```

`utente_modificabile` (F36c) è sempre falso: lo script cambia solo la password, il nome è quello della copia di macOS
(si cambia dopo, in Impostazioni di Sistema). La pagina mostra il campo in sola lettura.

#### POST /api/accesso/controlla `{"password": "…"}`

```json
{"ok": true, "errore": "", "tasti_spostati": "| <", "avviso": "Nella schermata di accesso questi segni possono stare su altri tasti: | <"}
```

(`login_error`, `login_moving_keys`). Non salva niente: la password si manda poi con `POST /api/installa`.

### Dopo l'installazione

#### GET /api/dopo

```json
{"strada": "anathema",
 "anathema": {"utente": {"utente": "anathema", "password": "…", "quale": "scelta"}, "disco_intero": {"…": "…"},
              "accanto": {"apfs": "4", "esp": "1", "caricatore": "\\anathema\\"}, "driver": {"metal": "1", "…": "…"}},
 "chiavetta": {"found": true, "part": "/dev/sdc1", "opencore": true, "config": true, "recovery": true,
               "kexts": ["Lilu.kext"], "audio": null}}
```

`chiavetta` solo per le strade HackMate (`verify_stick`) e Stambha (`verify_stambha_stick`), in sola lettura.

#### GET /api/processori/dischi e POST /api/processori

```json
{"dischi": [{"dev": "/dev/nvme0n1p1", "model": "…", "size": 500107862016, "usb": false, "cpus": "1", "try": null,
             "tried": null}],
 "danneggiati": []}
```

```json
{"azione": "prova", "dev": "/dev/nvme0n1p1", "valore": "tutti"}
```

`azione`: `"prova"` (al prossimo avvio prova con tutti, se non parte torna da sola a uno: `cpu_try`), `"mantieni"`
(`cpu_keep`), `"annulla"` (`cpu_cancel`), `"indietro"` (torna a uno: `cpu_back`). Cambiano solo un file di testo nella
EFI di macOS 27, come il menu della guida. → `{"ok": true, "messaggio": "…"}`. `danneggiati`: `cpu_damaged()` (EFI di
macOS 27 che non si aprono nemmeno in sola lettura: la pagina rimanda alla guida testuale, menu F9).

#### GET /api/pause/dischi e POST /api/pause `{"dev": "/dev/nvme0n1p1", "vuoi": "originale", "conferma": true}`

La correzione delle pause dello schermo (`wait_disks`, `wait_set`). `vuoi`: `"originale"` o `"corretta"`.

#### GET /api/aggiorna/dischi, POST /api/aggiorna `{"dev": "/dev/sda1", "azione": "guarda"}` e GET /api/aggiorna

«Aggiorna Anathema» in un macOS 27 già installato (`hmlaggiorna`). `dischi` → `[{"dev", "model", "size", "usb", "installato": "1.13",
"stato": "normale", "volume": ""}]`. `azione`: `"guarda"` (che cosa si può fare, non scrive) oppure una delle scelte che ha dato
(`prova`, `subito`, `tieni`, `indietro`, `volume`, `volume-indietro`, `volume-pulisci`), con `"conferma": true`. La risposta arriva
subito (`{"ok": true}`) e il lavoro va avanti da solo: `GET /api/aggiorna` → `{"corso": true, "testo": "Copio i file nuovi: …",
"fine": null}`, e alla fine `{"corso": false, "fine": {"ok": true, "testo": "…", "scelte": [{"k": "prova", "testo": "…"}]}}`.

### Solo la cartella EFI (chi ha già macOS)

#### GET /api/soloefi?tipo=controlla

Le partizioni EFI da controllare (`check_targets()`; con `tipo=scrivi` quelle dove si può scrivere: `write_targets`),
ognuna con `descrizione` (`describe`): `[{"part": "/dev/nvme0n1p1", "fstype": "vfat", "usb": false, "esp": true,
"size": 104857600, "descrizione": "Disco interno …"}]`.

#### POST /api/soloefi/controlla `{"part": "/dev/nvme0n1p1"}`

Controllo in sola lettura di una EFI esistente (`check_existing`). La preparazione di una EFI nuova passa ancora da
HackMate e si fa dalla guida testuale: `POST /api/esci {"verso": "soloefi"}`.

### Assistenza da remoto

#### GET /api/assistenza

```json
{"attiva": true, "fase": "attesa", "codice": "ABCD-EFGH-JKLM-NPQR", "chi": "", "errore": "", "indirizzo": "https://…",
 "messaggi": [{"n": 1, "testo": "…"}], "fatti": ["…"],
 "domanda": {"rid": "r7", "tipo": "accesso", "chi": "Assistente", "testo": "Si presenta come «Assistente» e conosce il tuo codice…"},
 "controllo_completo": false}
```

`domanda`: la richiesta di chi assiste che aspetta una risposta (`null` se nessuna). `tipo`: `"accesso"` o `"passo"`
(con `passo`: `vai-internet`, `vai-computer`, `vai-chiavetta`, `vai-pronti`, `schermata-anathema`, `hackmate`,
`stambha`, `riavvia`). Il controllo completo (`comandi`, `comando`, con `"solo_guida": true`) dalla pagina non si
concede: la pagina dice di usare la guida testuale, e se la persona risponde lo stesso il servizio manda un no.

#### POST /api/assistenza `{"azione": "avvia"}` / `{"azione": "ferma"}` / `{"azione": "indirizzo", "indirizzo": "https://…"}`

#### POST /api/assistenza/copia `{"part": "/dev/sdc1"}` → `{"ok": true, "messaggio": "…"}` (F36c)

HackMate Assistenza su una chiavetta, per un macOS 27 già installato (`hana.copy_assist`, come «Assistenza per macOS 27»
del menu F9 della guida): va nella cartella dell'assistenza, da macOS la si trascina in Applicazioni. Sulla chiavetta non
si cancella niente, i dischi con macOS non si toccano. Nella modalità di prova non si scrive.

#### POST /api/assistenza/rispondi `{"rid": "r7", "si": true}`

→ `{"ok": true, "vai": "vai-computer"}`: se la richiesta era un passo accettato, `vai` dice alla pagina dove andare
(per `hackmate`, `stambha` e `riavvia` il servizio chiude l'installatore come `POST /api/esci`).

### Terminale di root e disco di macOS (F36d)

Strumenti → «Terminale di root» apre una finestra sopra la pagina (fuori da `#corpo`, che si ridisegna) con l'emulatore
nostro `web/terminale.js` (niente librerie, niente Internet): colori ANSI 16/256/veri, schermo alternativo (vi, nano,
htop, less), copia e incolla (Ctrl+Maiusc+C/V, Maiusc+Ins, pulsanti), Ctrl+C, misura che segue la finestra, tema chiaro
o scuro della pagina, fino a 4 schede. Dietro c'è `hmlterminale.py`: `bash -l` (o `sh -l` se manca bash) come root in uno
pseudo-terminale, avviato con `setsid -c` (sessione nuova, il pty come terminale di controllo). Ogni chiamata vuole il
token, anche le letture; Origin, Host e Sec-Fetch-Site si controllano come per le POST; queste chiamate non passano da
`API_LOCK`, così una lettura lunga non ferma le altre. I tasti non vanno nel registro.

#### POST /api/terminale/apri `{"righe": 30, "colonne": 120}` → `{"ok": true, "id": "…", "righe", "colonne"}`
Al massimo 4 insieme (429 `troppi`).

#### GET /api/terminale/leggi?id=…&da=N[&attesa=S] → `{"da", "fino", "dati", "perso", "chiuso", "codice"}`
Lettura lunga: aspetta fino a 20 s che arrivi uscita dopo la posizione `da`. `dati` in base64 (byte del pty), `fino` è
la posizione da chiedere dopo. Il servizio tiene l'ultimo MB per terminale: se `da` è più indietro, `perso` è vero.
`chiuso` con `codice` quando la shell è finita. 404 `terminale` per un id che non c'è (più).

#### POST /api/terminale/scrivi `{"id", "dati": "testo"}`, /misura `{"id", "righe", "colonne"}`, /chiudi `{"id"}`
`dati` sono i tasti già tradotti in sequenze (UTF-8, al più 64 KB). `chiudi`: SIGHUP al gruppo, SIGKILL dopo 1 s,
processo raccolto. Quando il servizio esce (anche con SIGTERM dalla finestra) si chiudono tutti e il disco di macOS si
smonta.

#### POST /api/macos/apri `{"id": "terminale"}` → `{"ok", "trovato", "volumi": [...], "cartella", "messaggio", "problemi", "spiegazione"}`
`hmlmacosdisco.py`: cerca le partizioni APFS (e HFS+) dei dischi, tranne quello della live, e le apre IN SOLA LETTURA in
`/mnt/macos/PARTIZIONE/Sistema` e `/Dati` (macOS 27 di HackMate: un volume solo, «Sistema», con dentro gli Utenti):
APFS con `apfs-fuse -o ro,allow_other` (pacchetto di Alpine), HFS+ con il kernel. I volumi senza `System` né `Users`
(Preboot, Recovery, VM) non si aprono; un volume cifrato (FileVault) è detto in `problemi` con il comando per aprirlo
con la password. Con `id` il servizio scrive nel terminale ` cd -- 'CARTELLA' && cat /run/hml/macos-disco.txt && ls`
(dove sono Sistema, Dati e Utenti; i programmi di macOS non si eseguono da Linux, niente chroot). Nessuna partizione:
`ok` falso e «Nessun macOS trovato sui dischi».

#### POST /api/macos/scrittura `{"conferma": "SCRIVI", "id"}`, POST /api/macos/chiudi `{"id"}`, GET /api/macos
Linux non scrive APFS in modo sicuro: la scrittura non rimonta il disco, accende il comando `hml-macos-scrivi`
(`copia FILE DEST`, `cartella DEST`, `togli DEST`, `permessi 644 DEST`), che cambia un file alla volta con
`anathema-media apfs-edit` (serve la chiavetta completa o l'area di Anathema), una transazione per comando, solo nei
volumi che apfs-edit dà come `editable` (non cifrati, non sigillati, senza istantanee); prima chiude la vista in sola
lettura di quel volume e dopo la riapre. Senza la parola `SCRIVI` o nella modalità di prova: `ok` falso. `chiudi` porta
la shell in `/root` e smonta. Nel menu F9 della guida testuale c'è «Apri il disco di macOS in sola lettura (poi la
shell di root)».

### Richieste di F36a

(F36a scrive qui le chiamate che le servono; F36b le aggiunge.)

Stato al contratto di `prova/f36b` `c53ad3f`. La pagina (`web/app.js`, ramo `prova/f36a`) usa le chiamate di sopra con
queste forme, con il token di `<meta name="hml-token">` in `X-HML-Token` su ogni richiesta e la lingua di
`<meta name="hml-lang">`. I dati finti (`web/finto.js`, `?finto=1&profilo=…`) rispondono così, comprese le richieste che
seguono. Se una chiamata manca, la pagina non si rompe: la cosa non si vede o si apre la guida testuale (`POST /api/esci`).

**Già allineato.** Automatica: Il tuo computer (`GET /api/pezzi`: ogni pezzo → che cosa si installa, o perché no; il
rapporto dettagliato e il salvataggio dietro un pulsante) → Sistema (solo «macOS 27 Golden Gate (Anatema)» e
«macOS Tahoe 26», scelta della persona, il consigliato segnato) → Disco (tutto il disco come proposta) → Utente e
password → Impostazioni installazione (`GET/POST /api/impostazioni`, interruttori accesi di base con «Maggiori
informazioni» = `info`; licenze Apple con un clic; conferma scritta del nome del disco) → `POST /api/driver/prepara
{"usa_impostazioni": true, "licenze": "AGREE"}` solo se `chiedi` ha `"licenze"` e dopo il clic → `POST /api/installa`
con `usa_impostazioni: true`. Esperti: le pagine di sempre, licenze con un clic nel riepilogo, `POST /api/driver/prepara`
con `scelta`. L'installatore semplice di F35a resta invariato in `web/semplice.html` (+ `semplice.js`).

**Fatte in F36c** (ramo `prova/f36c`, servizio e piano, con i test in `tests/test_installatore_sistema.py`,
`tests/test_hmlpiano.py`, `tests/test_hmlsys.py`, `tests/test_guide.py`): tutte e nove.

1. `GET /api/inizio`: `batteria` (`hs.on_battery()`).
2. `GET /api/rete`: `collegata`, lo SSID della live (`hs.wifi_current`, `""` se nessuno).
3. La stessa rete Wi-Fi della live in macOS: `rete.wifi_live` nel piano e `"wifi": {"stessa_della_live": true}` in
   `POST /api/installa`; nome e password dalla connessione della live (`hs.live_wifi()`), mai dalla pagina. Anche nella
   guida testuale.
4. `licenze_voci` nel piano e il passo `intel-scarica` nei `previsti` della preparazione dei driver.
5. `utente_modificabile` in `GET /api/accesso` (sempre falso: lo script cambia solo la password).
6. `GET /api/rapporto/destinazioni`: tutte le chiavette di `save_candidates()` (F34 unito in questo ramo).
7. `POST /api/assistenza/copia`.
8. Interruttori `portatile` (solo sui portatili) e `lingua_mac`.
9. In `POST /api/installa` il servizio usa ora anche `portatile` e `lingua_mac`; `accesso`, `identita`, `percorso`,
   `interruttori`, `rete_audio` restano informativi.

La pagina non rifà più le regole del piano quando manca `/api/piano` (servizio di F35b) e propone la rete della live solo
se la dà il servizio (`rete.wifi_live`). L'installatore semplice si apre dalla pagina iniziale («Installazione
semplice»), da Strumenti, dal menu F9 della guida («Installatore semplice di macOS 27 Golden Gate (Anatema)») e con
`hml.installatore=semplice` sulla riga di avvio.

Domande di chi assiste (`assistenza.domanda`): la pagina controlla `GET /api/assistenza` ogni 3 secondi da ogni pagina e
apre una finestra Sì/No per un `rid` nuovo; `vai` gestiti: `vai-internet`, `vai-computer` (rapporto), `vai-chiavetta`,
`vai-pronti`. Non usate dalla pagina (restano nella guida testuale, aperta con `POST /api/esci`): `/api/anathema/*`,
`/api/driver/togli`, il controllo completo dell'assistenza, la preparazione di una EFI nuova.

## Provare la pagina, immagini dello schermo, licenze

- Con i dati finti: `python3 -m http.server -d tools/installatore-grafico/web 8765 --bind 127.0.0.1` e poi
  `http://127.0.0.1:8765/?finto=1` (anche `&tema=scuro`, `&lingua=en`, `&veloce=1`).
- `node tools/installatore-grafico/schermate.js CARTELLA` rifà le immagini di ogni passo (chiaro e scuro, italiano e
  inglese, 1920x1080 e 1024x768); `--prova` fa solo il giro e controlla la console (lo usa
  `tests/test_installatore_grafico.py`). Una scelta, ridotta a 1920x1080, è in `schermate/`.
- Caratteri: Inter (The Inter Project Authors, SIL Open Font License 1.1, testo in `web/caratteri/OFL.txt`), ridotti ai
  caratteri latini in WOFF2. Icone, marchio «H» di HackMate-Live, colori e sfondo sono nostri (SVG e CSS in `web/`):
  nessuna immagine, icona, carattere o marchio di Apple.
