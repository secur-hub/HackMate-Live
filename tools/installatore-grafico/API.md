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

**Token anche su alcune GET.** `piano`, `rete`, `wifi/reti`, `controlli`, `strade`, `chiavette`, `anathema`, `dopo`,
`processori/dischi`, `pause/dischi`, `soloefi` e `assistenza` montano partizioni in sola lettura, accendono il Wi-Fi,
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
 "dopo_strumento": ""}
```

- `modo`: `""` (non ancora scelto), `"automatico"` o `"esperti"` (resta nello stato della guida finché la live è accesa).
- `strada`: l'ultima strada scelta (`"hackmate"`, `"stambha"`, `"anathema"`, `"soloefi"` o `""`).
- `dopo_strumento`: `"hackmate"` o `"stambha"` se la pagina si apre dopo che HackMate o Stambha si sono chiusi
  (la guida in quel caso mostra «Dopo HackMate»): la pagina va al passo «Dopo l'installazione».

#### POST /api/lingua `{"lingua": "en"}` → `{"ok": true, "lingua": "en"}`

Come la scelta della lingua della guida (`set_lang`: vale anche per la guida testuale e per HackMate).

#### POST /api/tastiera `{"codice": "us"}` → `{"ok": true, "tastiera": "us"}`

`hs.set_keymap`. Codici: quelli di `tastiere`.

#### POST /api/modo `{"modo": "automatico"}` → `{"ok": true, "modo": "automatico"}`

### Il piano automatico

#### GET /api/piano

Le scelte consigliate per questo computer (`hmlpiano.piano()`), con le ragioni già nella lingua della richiesta. Nel
modo automatico la pagina le usa così come sono e chiede alla persona solo quello che c'è in `chiedi`.

```json
{"adatto": true, "esito": "ok",
 "strada": "anathema",
 "strada_perche": "macOS 27 è già pronto su questa chiavetta e questa grafica Intel ha i suoi driver.",
 "driver": {"intel": true, "metal": false, "opengl": false, "scelta": "schermo",
            "perche": "Metal è stato provato solo nel simulatore su questa grafica: si aggiunge solo nel modo per esperti."},
 "rete": {"tipo": "anawifi", "wifi": true, "wifi_driver": "anathema",
          "perche": "Wi-Fi Intel 9df0 con il driver Wi-Fi di Anathema, e la rete Intel via cavo."},
 "audio": {"driver": "ioaudiohda", "perche": "…"},
 "processori": {"valore": "tutti", "perche": "…"},
 "disco": {"dev": "/dev/nvme0n1", "modo": "libero", "inizio": 586860544, "fine": 976773134, "partizione": null,
           "deciso": false, "perche": "Ci sono due dischi adatti: scegli tu."},
 "assistenza": true,
 "chiedi": ["disco", "password", "licenze"],
 "avvisi": ["Il monitor va collegato a una DisplayPort: le prese HDMI di questa scheda madre restano spente."],
 "esperti": ["Metal (provato solo nel simulatore)", "OpenGL accelerato (sperimentale)"],
 "installa": {"disco": "/dev/nvme0n1", "modo": "libero", "inizio": 586860544, "fine": 976773134,
              "driver": {"intel": true, "metal": false, "opengl": false}, "processori": "tutti", "assistenza": true}}
```

- `esito`: `"ok"`, `"avvisi"` (si può, con qualcosa da sapere) o `"non_adatto"` (con `adatto` falso: niente
  installazione automatica; la pagina mostra `strada_perche` e propone il modo per esperti).
- `strada`: `"anathema"` (macOS 27), `"hackmate"` (fino a Tahoe 26 con OpenCore) o `""` se non adatto.
- `chiedi`: le cose che la persona deve confermare: sempre `"disco"` (il nome scritto a mano, come oggi) e
  `"password"` (utente e password di macOS 27: si può tenere quella proposta), `"licenze"` solo se i driver gratuiti
  vanno scaricati da Apple, `"chiavetta"` per la strada HackMate, `"wifi"` se nel caricatore ci sarà il Wi-Fi.
- `disco.deciso`: vero solo se c'è **un solo** disco adatto e non contiene altri sistemi. Altrimenti la pagina mostra la
  scelta dei dischi con `disco.dev` già evidenziato (se c'è) e la persona sceglie.
- `driver.pronti`: i driver scelti sono già sulla chiavetta (altrimenti in `chiedi` c'è `"licenze"` e la pagina passa da
  `POST /api/driver/prepara` con `AGREE` prima di installare). `macos_tahoe`: la versione consigliata per la strada
  HackMate (anche quando la strada consigliata è macOS 27).
- Regole (in `hmlpiano.py`): Metal da solo solo dove è stato provato su un PC vero (`METAL_SICURO`, oggi la HD 530
  8086:1912), OpenGL mai da solo; processori come `cpu_default()` della guida; rete, Wi-Fi e audio come `intel_plan()`.
- `installa`: il corpo di `POST /api/installa` già pronto (senza `nome`, `password`, `identita`, `tabella`, `wifi`, che
  aggiunge la pagina dopo le conferme). Nel modo automatico la pagina lo manda così.

### Rete e Wi-Fi

#### GET /api/rete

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
{"chiavette": [{"part": "/dev/sdc1", "label": "CHIAVETTA", "fstype": "vfat", "model": "SanDisk Ultra", "size": 15500000000}]}
```

`hs.save_targets()`: solo FAT32/exFAT, mai la chiavetta della live; non si cancella niente.

#### POST /api/rapporto/salva

```json
{"cosa": "hackmate", "part": "/dev/sdc1"}
```

`cosa`: `"hackmate"` (il rapporto hardware di HackMate-Live, cartella «HackMate-Live-Rapporto») o `"anathema"` (il
rapporto per gli sviluppatori di Anathema, cartella «Anathema-Rapporto»). → `{"ok": true, "messaggio": "Salvato…"}`.

### Quale strada

#### GET /api/strade

```json
{"consigliata": "anathema",
 "strade": [
  {"id": "hackmate", "titolo": "Fino a macOS Tahoe 26 · HackMate e OpenCore", "esito": "possibile",
   "perche": "Per questo computer consiglio macOS Tahoe 26.", "sperimentale": false},
  {"id": "anathema", "titolo": "macOS 27 · Anathema", "esito": "consigliata", "perche": "…", "sperimentale": true},
  {"id": "stambha", "titolo": "macOS 27 · Stambha", "esito": "non_adatta", "perche": "…", "sperimentale": true},
  {"id": "soloefi", "titolo": "Ho già macOS: solo la cartella EFI", "esito": "possibile", "perche": "…",
   "sperimentale": false}]}
```

`esito`: `consigliata`, `possibile`, `sperimentale`, `non_adatta`. Nel modo automatico si vedono solo la consigliata e,
più piccolo, «Scegli un'altra strada (esperti)».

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
 "scelte": [{"id": "metal", "testo": "Driver grafici Intel con Metal, la rete e l'audio (prova)", "pronta": true,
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

`start_intel` con le stesse scelte della guida (`metal`, `schermo`, `solo`). → `{"ok": true}` (avanzamento in
`/api/avanzamento`, fase «intel»), `{"ok": false, "codice": "licenze", "errore": "…", "domanda": "…"}` se servono le
licenze e manca `AGREE`, o l'errore della guida (spazio, chiavetta da aggiornare, memoria del BIOS).

#### POST /api/driver/togli `{"conferma": true}` → `{"ok": true, "messaggio": "…"}` (`remove_intel`).

### Utente e password di macOS 27

#### GET /api/accesso

```json
{"utente": "anathema", "password_proposta": "Hackmate2026!", "minimo": 8, "massimo": 64, "tastiera_italiana": true,
 "avviso": "Quella proposta è scritta in un progetto pubblico: la conoscono tutti…"}
```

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

#### POST /api/assistenza/rispondi `{"rid": "r7", "si": true}`

→ `{"ok": true, "vai": "vai-computer"}`: se la richiesta era un passo accettato, `vai` dice alla pagina dove andare
(per `hackmate`, `stambha` e `riavvia` il servizio chiude l'installatore come `POST /api/esci`).

### Richieste di F36a

(F36a scrive qui le chiamate che le servono; F36b le aggiunge.)

La pagina (`web/app.js`, ramo `prova/f36a`) usa già tutte le chiamate di sopra con queste forme (letto il contratto di
`prova/f36b` `92a5483`), con il token di `<meta name="hml-token">` in `X-HML-Token` su ogni richiesta e la lingua di
`<meta name="hml-lang">`. I dati finti
(`web/finto.js`, `?finto=1&profilo=…`) le rispondono così come sono scritte qui, comprese le richieste che seguono. Se una
chiamata manca nel servizio, la pagina non si rompe: il campo resta vuoto e la cosa non si vede (o si apre la guida
testuale con `POST /api/esci`).

1. **`GET /api/inizio`: `batteria`**, cioè `hs.on_battery()`: `{"laptop": true, "ac": false, "percent": 41}`. La pagina
   iniziale e quella del piano dicono «collega l'alimentatore», come la schermata di benvenuto della guida.
2. **`GET /api/rete`: `collegata`**, il nome (SSID) della rete Wi-Fi a cui è collegata la live, `""` se nessuna. Serve
   per scrivere «In Wi-Fi, rete «Casa»» e per segnare la rete giusta nell'elenco.
3. **La stessa rete Wi-Fi della live anche in macOS.** In `GET /api/piano`, `rete.wifi_live`: lo SSID della live quando la
   live è collegata in Wi-Fi e nel caricatore ci sarà il Wi-Fi (`rete.wifi`), altrimenti `""`. In `POST /api/installa` la
   pagina allora manda `"wifi": {"stessa_della_live": true, "nome": "Casa"}`: nome e password li prende il servizio dalla
   connessione della live (`wifi_error` come sempre), la password non passa dalla pagina. Nel modo automatico è acceso di
   base, la persona lo può spegnere e scrivere un'altra rete.
4. **`GET /api/piano`: `licenze_voci`** (facoltativo): `[{"nome": "Kit di sviluppo del kernel di macOS 26 e 27",
   "dimensione": 1100000000}, …]`, i file gratuiti che si scaricano da Apple, per l'elenco della pagina «Licenze». Il testo
   resta `driver.licenze_testo`.
5. **Licenze e driver** (allineato al contratto: `driver.pronti`). Se servono le licenze la pagina, dopo AGREE nella pagina
   «Licenze» e il nome del disco nel riepilogo, manda prima `POST /api/driver/prepara {"scelta": "metal"|"schermo",
   "opengl": …, "licenze": "AGREE"}`, segue `GET /api/avanzamento` nella pagina «Installazione» e, quando la preparazione
   è finita senza errori, manda da sola `POST /api/installa` con le stesse scelte. Il testo è `driver.licenze_testo` (o
   `licenze_testo_opengl` se l'OpenGL è acceso). Richiesta: nei `previsti` della preparazione il passo `intel-scarica`
   per il download (la pagina ha già il nome «File gratuiti di Apple per i driver»).
6. **Gli altri campi di `POST /api/installa`** che la pagina manda già: `"password"` (in chiaro, come chiede il corpo di
   `piano.installa`), `"accesso": {"utente", "password"}`, `"assistenza": true|false`, `"identita"` (il campo `identita`
   del disco in `GET /api/dischi`, se il servizio lo mette), `"percorso"`: `"auto"` o `"esperti"`. Nel modo automatico la
   pagina parte da `piano.installa` e ci aggiunge disco scritto, password, licenze e Wi-Fi.
7. **`GET /api/accesso`: `utente_modificabile`** (bool). Se è vero la pagina lascia scrivere il nome dell'utente e lo manda
   in `accesso.utente` (solo lettere minuscole e cifre, da una lettera, al massimo 31); se è falso o manca il campo è in sola
   lettura con la nota «è l'utente della copia: si cambia dopo in Impostazioni di Sistema».
8. **`GET /api/rapporto/destinazioni`: tutte le chiavette di `save_candidates()`** (ramo `prova/f34`), anche quelle che
   non si possono usare, con `ok`, `why`, `todo`, `live`: la pagina le mostra spente con il motivo e cosa fare, come
   `SaveTargetModal` della guida. Senza `ok` la pagina le considera tutte usabili.
9. **`POST /api/assistenza/copia` `{"part": "/dev/sdc1"}`** → `{"ok": true, "messaggio": "…"}`: la voce del menu F9
   «Assistenza per un macOS 27 già installato: copiala su una chiavetta» (`assist_mac`). La pagina sceglie la chiavetta
   dall'elenco di `rapporto/destinazioni` (mai quella della live).
10. **Dischi con macOS 27** (`GET /api/processori/dischi`, `GET /api/pause/dischi`): la pagina legge `{"dischi": [...]}`
    (accetta anche la lista sola) con `dev`, `model`, `size`, `cpus`, `attesa`. Per «torna a un processore» manda
    `POST /api/processori {"azione": "indietro", "dev": …, "valore": "1"}`; per le pause
    `POST /api/pause {"dev", "vuoi", "conferma": true}` dopo la propria domanda.
11. **`dopo_strumento`**: quando la pagina si riapre dopo HackMate o Stambha va al passo «Dopo» del percorso in
    `inizio.modo` (`"automatico"` → automatica, altrimenti esperti) e legge `GET /api/dopo` (`chiavetta` di
    `verify_stick`: `found`, `opencore`, `config`, `recovery`, `kexts`).
12. **Domande di chi assiste** (`assistenza.domanda`): la pagina controlla `GET /api/assistenza` ogni 3 secondi da qualunque
    pagina; una domanda nuova (`rid` mai visto) apre una finestra Sì/No e la risposta va a `POST /api/assistenza/rispondi`.
    `vai` gestiti: `vai-internet` (pagina Rete), `vai-computer` (Rapporto hardware), `vai-chiavetta`, `vai-pronti`
    (riepilogo), solo se non c'è una scrittura in corso.

Chiamate di sopra che la pagina usa così: `GET /api/inizio` all'avvio (lingua già scelta: si salta la pagina della
lingua; `tastiere` per la scelta della tastiera), `POST /api/lingua`, `POST /api/tastiera`, `POST /api/modo` alla scelta
fra automatica ed esperti, `GET /api/strade` e `POST /api/strada` (con la domanda di conferma), `GET /api/controlli` per il
rapporto (con le righe di `GET /api/hardware`), `GET /api/chiavette?strada=…` e `POST /api/chiavetta`, `POST /api/esci`
con `verso` (`guida`, `hackmate`, `stambha`, `soloefi`, `anathema`, `riavvia`, `spegni`), `GET /api/soloefi?tipo=controlla`
e `POST /api/soloefi/controlla`. Non le usa (restano nella guida testuale, che la pagina apre con `POST /api/esci`):
`/api/anathema/*` (area di lavoro, costruzione, copia), `/api/driver/togli`, il controllo
completo dell'assistenza.


## Provare la pagina, immagini dello schermo, licenze

- Con i dati finti: `python3 -m http.server -d tools/installatore-grafico/web 8765 --bind 127.0.0.1` e poi
  `http://127.0.0.1:8765/?finto=1` (anche `&tema=scuro`, `&lingua=en`, `&veloce=1`).
- `node tools/installatore-grafico/schermate.js CARTELLA` rifà le immagini di ogni passo (chiaro e scuro, italiano e
  inglese, 1920x1080 e 1024x768); `--prova` fa solo il giro e controlla la console (lo usa
  `tests/test_installatore_grafico.py`). Una scelta, ridotta a 1920x1080, è in `schermate/`.
- Caratteri: Inter (The Inter Project Authors, SIL Open Font License 1.1, testo in `web/caratteri/OFL.txt`), ridotti ai
  caratteri latini in WOFF2. Icone, marchio «H» di HackMate-Live, colori e sfondo sono nostri (SVG e CSS in `web/`):
  nessuna immagine, icona, carattere o marchio di Apple.
