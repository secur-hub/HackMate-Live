# A41: chiavetta del PC di un amico con Safari e disco intero (27/12)

Ramo `chiavetta/amico-z270-safari` (da `chiavetta/amico-z270` `fe4dfbe`). Non unito altrove. `ANATHEMA_REV` cambiato
solo qui. Nessun file di Apple pubblicato: copie e chiavette solo negli artifact `PERSONALE-cifrato-…`.

## Cosa c'è nel ramo

- **Anathema `d7a1104`** (il loro `main` del 24/12) al posto dell'installer 0.1.0 `8083935`: `hmlanathema.py`,
  `chiavetta-completa.yml` (copia predefinita `51586887077`), `prova-igpu-macos.yml` (segue la copia) e
  `anathema-prova.yml` (predefinita). Con `d7a1104` il passo 05 estrae la cryptex App, quindi **Safari c'è**
  (`/Applications/Safari.app` → `/System/Cryptexes/App/System/Applications/Safari.app`, versione 27.3).
- **Adeguamenti di F**, uniti:
  - `anathema/main-d7a1104` (`35c0c13`): patch `d7a1104/03`, `Cargo.lock`, `root27` fino al passo 81, `trustcache.bin`
    nella copia e in `importa`;
  - `prova/f11` (F3, F4, F6, F11): lista di fiducia presa dalla collezione della copia e controllata
    (`collezione-anathema.py`, regola dei kext), `aggiungi-dylib.py`, `diritti-amfi`. **Lasciati fuori**: il simulatore
    (`tools/simulatore-igpu`, F8-F20 e le correzioni di D per EL[0]), le prove di ricerca (HMLProvaGL/Video, metal-roi,
    metal-sw…), `HML_LISTA_VOCI`/`lista_pezzi` (con `d7a1104` non serve, F15 `51770778763`), la riga HD620 di
    HMLGraficaIntel (device-id come la chiavetta che va: la HD 530 resta 0x5912);
  - da `prova/f2`: il controllo della coppia caricatore/collezione (`anx_no_trust_list` nel caricatore della copia). Non
    preso `lista-fiducia.py`: fa la stessa cosa di `collezione-anathema.py lista` + `trust-cache-info --uuid`.
- **Metal con la lista accesa**: l'adattatore arriva dal driver (`HML_ADATTATORE_NEL_DRIVER=1`, `LC_LOAD_WEAK_DYLIB`),
  senza `--inserisci` e senza `DYLD_INSERT_LIBRARIES`. La live lo sceglie da sola: copia con `trustcache.bin` → «driver»
  (`metal/.adattatore`), altrimenti come prima. È la strada provata da F11 (`51663470721`), qui sulla strada della
  chiavetta (`metal=live`).
- **Disco intero** (`anathema/disco-intero/`): se dopo la partizione di macOS restano almeno 2 GiB, «scrivi» mette nel
  volume M27 il servizio di launchd `org.hackmate.allarga-disco`. Al primo avvio (dopo che diskutil risponde, più 20 s)
  fa `diskutil apfs resizeContainer <partizione> 0`, scrive `/Library/Logs/HackMate/allarga-disco.log` e si toglie; se
  non riesce riprova ai due avvii dopo, poi si toglie lo stesso. Lo spazio libero resta subito dopo la partizione (come
  lo lascia `sgdisk -e`): diskutil allarga partizione e contenitore insieme. Anathema non sa allargare un contenitore
  APFS senza macOS (`anathema-media apfs-edit` cambia i file, non la grandezza; `docs/install.md` «Whole disk» è
  l'app di installazione dentro macOS).
  - Prima versione (partizione allungata da Linux): **non va**. diskutil risponde
    `Error: -69743: The new size must be different than the existing size` (prove `52031791669` e `52034428057`). Per i
    dischi scritti così il servizio ora riporta la partizione alla grandezza del contenitore e poi allarga.
  - `HML_DISCO_INTERO=0` spegne tutto.
- **Corredo** (`corredo_piu`): in più il caricatore del **NUC8** (`cfl||no||1|ioaudiohda`: rete Intel, IOAudioHDA),
  con il test che su un NUC8 la guida lo trovi senza Internet (`test_hwprobe_audio_m27.py`, classe `Nuc8`).
- **Audio del NUC8 (ALC235)** da `prova/f22` `bb5130a`, solo la parte di IOAudioHDA: `ioaudiohda-realtek-coef.patch`
  (coefficiente 0x10 bit 9, solo ALC235), applicata da `ioaudiohda-compila.sh`, copiata nella ISO.
- Guida, LEGGIMI della chiavetta, `docs/come-usare.md`, `docs/how-to-use.md` e `anathema/README.md` spiegano il disco
  intero. Testi nuovi della guida: vedi sotto.
- Prove: input `disco` in `prova-igpu-macos` e il servizio di controllo `controlli.sh` (righe `HMLA41`: Safari, disco,
  rete, processori; prova ad avviare Safari senza utente e guarda se resta acceso 40 s).

## Test

`python3 -m unittest discover -s tests`: **676 OK, 17 saltati**. Nuovi: `tests/test_disco_intero.py` (sgdisk vero,
servizio con un diskutil finto anche nel caso -69743, guida), `test_audio_alc235.py`, adattatore Metal in
`test_hmlanathema.py`, NUC8 in `test_hwprobe_audio_m27.py`.

## Prove (macchine AMD, copia `51586887077`, 1 CPU, 30 min, `metal=live` = la strada della chiavetta)

Configurazione del PC di un amico: skl/HD 530, chipset `a2f0`, ALC887 (`audio=ioaudiohda-realtek`), RTL8111H
(`rete=realtek`), uscita HDMI `CD` con il monitor su C, disco finto da 120 GB sparso (`disco=120`).

| Run | Prova | Esito |
| --- | --- | --- |
| `51586887077` | (di F) la copia `d7a1104` usata da tutte | — |
| `52031791669` | skl, come sopra, prima versione del disco intero (partizione allungata da Linux) | **riuscita** tranne il disco: lista «5115 programs, checksum ok», 16 programmi di piattaforma, 0 rifiutati; **Metal compone**: 82 pipeline riuscite e 0 fallite, 14.521 command buffer a 1.230 s con 0 errori, nessun panic; **Safari** in `/Applications/Safari.app` (collegamento alla cryptex App), versione 27.3, il programma parte e resta acceso 40 s; **DHCP** (en0 10.0.2.x, AnathemaRE link up 1000 Mbit/s); **audio**: tono alla presa verde e al monitor HDMI (uscita C); **disco**: `diskutil` risponde «-69743: The new size must be different than the existing size», contenitore fermo a 36,3 GB |
| `52034428057` | NUC8 (cfl, rete Intel e1000e, ALC887 finto al posto dell'ALC235), stessa versione | **riuscita** tranne il disco (stesso -69743): 83 pipeline, 17.239 command buffer a 1.390 s, 0 errori, nessun panic; AnathemaEM link up e DHCP; tono alla presa verde e all'HDMI; Safari presente e parte |
| `52040786438` → `52040805194` | skl come la prima, disco intero corretto (spazio libero dopo la partizione) | **disco allargato**: «Growing APFS Physical Store disk0s2 from 36,297,465,856 to 128,639,262,720 bytes … Finished APFS operation», `df` 120 Gi (93 Gi liberi), contenitore 128,6 GB, servizio tolto da solo; fsck_apfs dentro diskutil: tutto OK. Safari presente, versione 27.3, parte e resta acceso; DHCP; tono alla presa verde. **Ma WindowServer si ferma a 10 pipeline su 56 dopo 70 s** (14 command buffer in 1.140 s, schermo fermo, nessun panic): è il caso di A36 `51786132510` con 1 CPU sulla copia `d7a1104`. L'HDMI questa volta va all'uscita B (nessun suono al monitor), probabilmente perché WindowServer non ha acceso lo schermo |

La prima macchina di `52040786438` era Intel: la prova è ripartita da sola.

**Metal con 1 CPU sulla copia `d7a1104`, tutte le prove note:** F11 `51663470721` sì, A36 `51786132510` no (fermo a 10
pipeline), A41 `52031791669` sì, A41 `52040805194` no (fermo a 10 pipeline), A41 cfl `52034428057` sì. Quindi circa una
volta su due WindowServer si ferma presto con 1 CPU; con 4 CPU A36 ha avuto 2 su 2 senza panic. Non cambiato il numero
di CPU di base (resta 1, con il pulsante «Processori»). Non si sa se il servizio del disco, che gira nei primi minuti
(fsck e allargamento), ha pesato nella seconda prova: nella prova di A36 il servizio non c'era.

## Chiavetta

- `build-iso` `52040784647` (ramo, `98a0d2b`).
- `chiavetta-completa` **`52041708893`, riuscita** (02:02-03:20, 78 min), copia `51586887077`, `driver_intel`, audio
  `no` più `corredo_piu` di base: **26 caricatori** (i 22 di sempre, i tre del PC di un amico e quello del NUC8
  `cfl_base_no_intera_rete1_audio-ioaudiohda`), IOAudioHDA con le tre correzioni (anche l'ALC235 di F22).
  - collaudo senza rete riuscito: la guida trova senza Internet i quattro caricatori in più (anche il NUC8),
    «adattatore Metal: dal driver», `metal-iop.py --verifica` OK, e sul disco finto da 48 GB «dopo macOS restano 14 GiB
    liberi: macOS li prenderà al primo avvio», «servizio org.hackmate.allarga-disco nel volume M27»;
  - immagine da 29.929 MiB (partizione HML-MACOS27 da 29.348 MiB);
  - artifact **`PERSONALE-cifrato-chiavetta-completa`** della run `52041708893`, 12.916.022.644 byte (12,9 GB), 7z
    AES-256 con `CHIAVE_PERSONALE`, sha256 `1a1951a7f59c8a7baa8a54946617ddb618e41f9958fbbc7801985651795985c8`, fino al
    27/03/2027.
- **Da non usare:** l'artifact con lo stesso nome della run `52034354002` (prima versione del disco intero, che non
  allarga, e IOAudioHDA senza la correzione dell'ALC235). La run `52033109687` è stata annullata (mancava il NUC8).
- I programmi ricompilati (`riusa_programmi_da`) non servono a `chiavetta-completa`: parte dalla copia «risultato»
  già fatta.

## Testi nuovi della guida

- prima di installare: «… Il disco scelto viene cancellato tutto e ci vanno macOS 27 e il caricatore di Anathema.
  **Se il disco è più grande, macOS prende da solo tutto lo spazio al primo avvio.**»
- passo nell'elenco: «macOS a tutto il disco (finisce al primo avvio)»
- dopo la scrittura: «**Tutto il disco per macOS:** al primo avvio macOS si allarga da solo e prende anche i N GB rimasti
  liberi (il sistema scritto ne occupa circa 36). Ci vuole qualche minuto dopo l'accensione; poi in Impostazioni di
  Sistema → Generali → Archiviazione si vede tutto il disco. Com'è andata è scritto in
  /Library/Logs/HackMate/allarga-disco.log.»
- se non si è potuto preparare: «**macOS userà solo circa 36 GB del disco:** l'allargamento automatico non si è potuto
  preparare. macOS funziona lo stesso; per prendere il resto, in macOS apri il Terminale e scrivi «diskutil list», poi
  «sudo diskutil apfs resizeContainer diskXsY 0» con la partizione «Apple_APFS» del disco (di solito disk0s2).»
- LEGGIMI della chiavetta: «macOS usa tutto il disco: al primo avvio si allarga da solo (qualche minuto), poi in
  Impostazioni di Sistema > Generali > Archiviazione si vede tutto lo spazio. Com e andata:
  /Library/Logs/HackMate/allarga-disco.log» e «Safari c e (in Applicazioni).»

## Sul PC vero resta da vedere

- che `diskutil apfs resizeContainer` allarghi il disco di avvio anche sul PC vero (SSD SATA, AHCI);
- Safari con un utente collegato (nel simulatore solo: presente, versione 27.3, il programma parte e resta acceso);
- Metal sulla HD 530 vera con la copia `d7a1104` e la lista accesa (nel simulatore sì; sul PC vero c'è solo la prova
  con la 0.1.0);
- 1 CPU di base con `d7a1104`: nel simulatore WindowServer si ferma presto circa una volta su due (sopra). Se sul PC
  vero lo schermo resta fermo alla finestra di accesso, provare «Processori» → «Prova con tutti i processori».
  Proposta, non fatta: far partire il servizio del disco solo qualche minuto dopo l'avvio di WindowServer.
- l'audio del NUC8 vero (ALC235) con IOAudioHDA corretto: provato da F22 solo nel simulatore.
