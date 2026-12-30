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

## Provare la pagina, immagini dello schermo, licenze

- Con i dati finti: `python3 -m http.server -d tools/installatore-grafico/web 8765 --bind 127.0.0.1` e poi
  `http://127.0.0.1:8765/?finto=1` (anche `&tema=scuro`, `&lingua=en`, `&veloce=1`).
- `node tools/installatore-grafico/schermate.js CARTELLA` rifà le immagini di ogni passo (chiaro e scuro, italiano e
  inglese, 1920x1080 e 1024x768); `--prova` fa solo il giro e controlla la console (lo usa
  `tests/test_installatore_grafico.py`). Una scelta, ridotta a 1920x1080, è in `schermate/`.
- Caratteri: Inter (The Inter Project Authors, SIL Open Font License 1.1, testo in `web/caratteri/OFL.txt`), ridotti ai
  caratteri latini in WOFF2. Icone, marchio «H» di HackMate-Live, colori e sfondo sono nostri (SVG e CSS in `web/`):
  nessuna immagine, icona, carattere o marchio di Apple.
