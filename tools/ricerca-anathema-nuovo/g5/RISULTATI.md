# G5: la sonda hardware di Anathema contro la nostra `hwprobe`

Agente G5 della sessione G, 24/12. Confronto fra `tools/hwprobe` di Anathema (con `hwdump` del caricatore) e la nostra
`hwprobe` (`rootfs-overlay/usr/local/lib/hackmate-live/hwprobe/`, letta su `origin/prossima-versione` `7fb49b6` e su
`main`), più `tools/ricerca-latitude/raccogli.sh` di E (solo letto). Niente prove su GitHub: non servivano.
Bozza di patch con test: `proposta-hwprobe.patch` (in questa cartella). **Le modifiche alla live restano della sessione C:
qui ci sono solo proposte.**

## In breve

1. **Buco di riservatezza nostro, da chiudere per primo:** «Salva il rapporto» della guida copia sulla chiavetta
   `acpi/MSDM.aml` (la **chiave di Windows** del PC, in chiaro) e `dmi/DMI.bin` (numero di serie, UUID, asset tag). La
   nota nel rapporto parla solo di `DMI.bin`, non della chiave. Il pacchetto per la modalità assistita
   (`hmlcomandi.rapporto()`) e `raccogli.sh` di E le tolgono già; il salvataggio sulla chiavetta no.
2. **Codice 8S di Lenovo** (`4ba3b971` di Anathema): da noi il buco è più piccolo, perché il nome di una fotocamera USB
   non finisce in `facts.json` (le chiavi USB «altre» sono solo contate). Ma il produttore USB entra tale e quale nel nome
   dei dispositivi Bluetooth e di rete (che va anche nella segnalazione pubblica per Anathema), e nessun nome letto da un
   dispositivo è ripulito. La patch aggiunge una pulizia unica (`util.clean_label`).
3. **La loro sonda raccoglie in più:** tutti i dispositivi USB con `bcdDevice`, classi, interfacce, driver, controller e
   porta; le intestazioni delle tabelle ACPI; una copia ripulita di `lspci -nnvk`, `lsusb`, `lsusb -t`; tutto in un formato
   di testo (`# anathema hwprobe 1`) che il loro `anathema-drvcov` legge per dire, dispositivo per dispositivo, quale driver
   partirebbe con una certa collezione (`xkc.bin`) o **MISSING**. Codec HDA e dispositivi ACPI li abbiamo già anche noi.
4. **Nessuna delle due** raccoglie quello che chiede E per il Latitude (§ 3.8): contenuto intero del codec, I2C, HID con i
   descrittori, rfkill, stato vero delle porte PCIe (Data Link Layer Link Active), `mem_sleep`, clocksource e bit del TSC,
   retroilluminazione e alimentatori. La patch li aggiunge.
5. **Lista di compatibilità:** la nostra copia di `anathema-compat.json` (anathema-hwdb `248655e`) è **identica** a quella
   dentro l'installatore macOS di `d7a1104` e a quella in rete oggi (ramo `agent/hwdb-rust`): non c'è niente da aggiornare.
   Ma Anathema ha anche una **seconda** tabella, `crates/anathema-core/data/compat.json`, quella del controllo dei loro
   installatori Linux/Windows, **cambiata** il 23/12: dice «supportato» per Kaby Lake e Coffee Lake (anche un «NUC di 8ª
   generazione» vero) e «non supportato» per ogni Intel che il kernel di 27 non conosce. Il nostro rapporto non la usa e
   per i nostri tre PC dice ancora «processore non nel database».
6. **Licenze:** Anathema e anathema-hwdb sono MIT, HackMate-Live è MIT. Si può prendere tutto (idee, dati, codice) tenendo
   l'avviso di copyright e il testo della licenza MIT accanto a quello che si copia. Dettagli in fondo.

## Che cosa c'è nella nuova Anathema (strumenti di inventario)

| Dove | Che cosa | Da quando |
| --- | --- | --- |
| `tools/hwprobe/hwprobe.sh` | sonda POSIX `sh` per una live Linux; scrive `hwprobe.txt` | già nella beta1 `9a5310c` |
| `tools/hwprobe/hwprobe.ps1` | la stessa da Windows (non provata dagli autori su un PC vero) | beta1 |
| `crates/anathema-xboot/src/hwdump.rs` | il caricatore scrive `\anathema\hwdump.txt` se esiste `\anathema\xhwdump` sulla chiavetta: PCI, controller USB con le porte, USB visti dal firmware, SMBIOS 0-2, CPUID, intestazioni ACPI | beta1 |
| `crates/anathema-kc/src/drvcov/`, `bin/anathema-drvcov.rs` | legge l'inventario e i kext di una collezione; per ogni dispositivo la personalità IOKit vincente o MISSING | beta1 |
| `docs/driver-coverage.md` | il formato e le regole di corrispondenza (PCI, IONameMatch, USB con `bcdDevice`, ACPI) | beta1 |
| `4ba3b971` (23/12, in `d7a1104`) | toglie il codice «8S» di Lenovo (8S + numero del pezzo + numero di serie, almeno 20 caratteri) che le fotocamere mettono come produttore USB: `sed 's/8S[0-9A-Z]\{18,\}/(part code)/g'` in `one()`, e `without_part_codes()` in `hwdump.rs::clean()` | solo `main` |

Fra `8083935` (installer 0.1.0) e `a8b20fb` (0.1.2) la sonda non cambia; fra la beta1 e `8083935` nemmeno. L'unico cambio
fino a `d7a1104` è `4ba3b971`. Esempio utile per il PC con la HD 530: `docs/examples/driver-coverage-dell-xps8900-guess.md`
(Skylake H170, HD 530 `8086:1912`, xHCI `8086:a12f` con **26 porte**: la mappa USB del caricatore ne tiene 15).

**Come mascherano i dati personali:** non leggono mai `product_serial`, `product_uuid`, `board_serial`, asset tag,
`address` delle schede di rete, `serial` USB; ogni valore passa da `one()` (una riga, solo caratteri stampabili, 80 caratteri,
codici 8S tolti); dall'uscita di `lspci`/`lsusb` buttano le righe con `serial|uuid|asset` e mascherano i MAC; delle tabelle
ACPI prendono **solo i 36 byte dell'intestazione**, mai le tabelle (quindi niente MSDM). Da Windows non scrivono mai l'ID di
istanza dei dispositivi (per una chiavetta USB è il suo numero di serie).

## Il nostro codice, controllato riga per riga sulla riservatezza

| File | Che cosa fa oggi | Esito |
| --- | --- | --- |
| `report.py::write_report` + `_copy_dir` | copia **tutte** le tabelle di `/sys/firmware/acpi/tables` e `dmi/DMI.bin` così come sono | **buco**: MSDM = chiave di Windows in chiaro; DMI.bin = seriale, UUID, asset tag |
| `report.py::render_text`, nota sulla riservatezza | avvisa solo di `DMI.bin` | incompleta (manca la chiave di Windows) |
| `hmlsys.copy_report_to_stick` (guida, «Salva il rapporto») | copia tutta la cartella sulla partizione `HACKINTOSH` | porta il buco sulla chiavetta, che poi si presta o si manda |
| `hmlcomandi.rapporto` (modalità assistita) | salta `msdm*` e la cartella `dmi` | va bene |
| `raccogli.sh` (E) | toglie MSDM, SLIC, `DMI.bin`; maschera MAC, UUID, `Serial`, `Uniq=`, `HID_UNIQ=` | va bene; **non** toglie i codici 8S (nei nomi di `/proc/bus/input/devices`, `hid-uevent.txt` e `dmesg` un codice 8S passerebbe). Per il Latitude (Dell) non conta |
| `dmi.py` | non estrae seriali e UUID dalla tabella | va bene |
| `usb.py` | `name` = produttore + prodotto letti dal dispositivo, senza pulizia, per root hub, Bluetooth, rete | **piccolo buco** (8S, caratteri di controllo, lunghezza); il nome della rete USB va nella segnalazione pubblica |
| `inputdev.py` | salva il nome dei touchpad, anche quelli Bluetooth | **piccolo buco**: il nome di un Magic Trackpad lo sceglie il proprietario («Trackpad di Anna») |
| `storage.py` | modello, firmware, niente seriale | va bene |
| `devices.py` (rete) | nome, driver, stato; niente `address` | va bene |
| `igpu.py` | EDID senza numero di serie (`edid_without_serial`) | va bene. Il file `vbt.bin` finisce in `ANATHEMA_DIR` e nel pacchetto dell'assistenza: non è un dato personale, ma è una tabella di Dell da non pubblicare (regola del progetto) |
| `acpi.py` | `hid`, `ids`, `path`, `uid`, `status` | va bene |
| `anathema.py` | segnalazione con id, nomi PCI da pci.ids, nomi USB da `usb.py` | va bene, salvo il nome USB sopra |

## Proposte, in ordine

### A. Riservatezza (prima di tutto, vale per ogni PC)

1. **`report.py`**: non copiare le tabelle `MSDM*` (in `_copy_dir`, lista `_PRIVATE_TABLES`). SLIC non è personale
   (chiave pubblica del produttore, uguale per tutti i PC del modello) e può restare.
2. **`dmi.py`, funzione nuova `scrub_table(data)`** e uso in `write_report` per `dmi/DMI.bin`: sovrascrive con «0» (stessa
   lunghezza, la tabella resta valida) i numeri di serie e gli asset tag dei tipi 1, 2, 3, 4, 17, 22, 39, azzera l'UUID del
   tipo 1 e il seriale SBDS del tipo 22, e cancella anche le ripetizioni di quei valori in altre stringhe (tipo 11).
   In alternativa, se nessuno usa `DMI.bin`, non scriverlo affatto (più semplice; il test `test_bundle` di
   `tests/test_hwprobe_checks.py` oggi lo aspetta).
3. **Nota nel rapporto** (`report.py::render_text` + `i18n_en.py`): «La tabella MSDM (chiave di Windows) non viene copiata; in
   dmi/DMI.bin numeri di serie, UUID e asset tag sono cancellati. Le tabelle ACPI restano quelle del produttore: non
   pubblicarle su forum o siti pubblici.»
4. **`util.py`, funzione nuova `clean_label(text, limit=80)`**: una riga, niente caratteri di controllo, 80 caratteri, codici
   8S → `(part code)` (stessa regola di `4ba3b971`), MAC → `xx:xx:xx:xx:xx:xx`, UUID → `(uuid)`. Da usare in `usb.py`
   (produttore e prodotto), `inputdev.py` (nome; per il bus Bluetooth il nome non si salva: `(bluetooth)`), `dmi.py::clean`.
5. Per E (non è della live, solo un suggerimento): in `raccogli.sh` aggiungere alla `sed` finale
   `-e 's/8S[0-9A-Z]\{18,\}/(part code)/g'`, per quando lo script servirà su un PC Lenovo.
6. Per C, a parte: `vbt.bin` nel pacchetto della modalità assistita è giusto (lo legge chi aiuta), ma nella cartella per
   Anathema conviene un avviso «non allegarlo a una segnalazione pubblica».

### B. Dati in più, per utilità sui tre PC

| # | Dove | Che cosa | Latitude 5285 | NUC8 | HD 530 |
| --- | --- | --- | --- | --- | --- |
| 1 | `report.py::_copy_extra` (nuova) | `audio/cardN-codecM.txt`: il testo intero di `/proc/asound/card*/codec#*` (pin, connessioni, verbi) | **alta**: ALC225, coefficiente 0x10 (E4), presa combinata | media (codec del NUC, HDMI) | media |
| 2 | `report.py::_copy_extra` | `hid/*.bin`: descrittori HID di `/sys/bus/hid/devices/*/report_descriptor` | **alta**: touchpad e touchscreen I2C, tastiera della cover (E5) | bassa | bassa |
| 3 | `extra.py` (nuovo) `_i2c`, `_hid` | dispositivi I2C (nome, driver, percorso ACPI) e HID (`HID_ID`, nome pulito, driver, misura del descrittore; mai `HID_UNIQ` né `HID_PHYS`) | **alta** (INT3446, ELAN/Wacom) | bassa | bassa |
| 4 | `pci.py::parse_config` | sulle porte PCIe (radice e a valle): velocità e larghezza massime, `dll_active_reporting`, **`dll_link_active`**, e se c'è lo slot `hotplug_capable`, `presence_detect` | **alta**: dice se Wi-Fi 8265 e lettore SD dietro le porte hanno il collegamento acceso (il «nolink» di E8) | media (I219 e Wi-Fi CNVi sono sul bus 0; conta per l'NVMe dietro la porta) | media (scheda video, Ethernet dietro porta) |
| 5 | `usb.py::collect_usb` | `usb.devices`: ogni dispositivo con `bcd_device`, versione USB, classe/sottoclasse/protocollo, interfacce con driver, controller PCI; `controller` anche sui root hub | **alta**: tastiera della cover, Bluetooth 8087:0a2b (il `bcdDevice` è la versione del firmware), fotocamere, adattatore RTL8153 | alta (Bluetooth 8087:0aaa, porte) | media |
| 6 | `extra.py` `rfkill`, `sleep` | `rfkill` (tipo, blocco software e hardware) e `/sys/power/mem_sleep`, `state`, `pm_profile` | **alta**: Wi-Fi bloccata dal BIOS? solo s2idle? (E1, E7) | bassa | bassa |
| 7 | `extra.py` `clocksource`, `cpu_flags` | clocksource attuale e disponibili; bit `constant_tsc`, `nonstop_tsc`, `tsc_known_freq`, `tsc_adjust`, `tsc_reliable`, `hwp*` | media: per il TSC corretto all'avvio di Anathema (`7d2d31f9`, `ab61f5b9`) e per XCPM (E7) | media | media |
| 8 | `acpi.py::table_header` | `acpi.table_headers`: firma, OEM id, OEM table id, revisioni, creatore (36 byte, senza la tabella) | media: riconoscere il BIOS senza mandare le tabelle Dell | media | media |
| 9 | `extra.py` `backlight`, `power_supplies` | tipo e massimo della retroilluminazione; tipo, tecnologia, produttore, modello degli alimentatori (mai `serial_number`) | media (E6, AnathemaPanel) | — | — |
| 10 | `anathema.py::inventory_text` + `report.py` | `anathema-hwprobe.txt` nella cartella del rapporto, **nel loro formato** `# anathema hwprobe 1` (sezioni `[system]`, `[pci]`, `[usbhc]`, `[usb]`, `[hda]`, `[acpi]`, `[acpidev]`), scritto dai `facts` senza una seconda sonda | **alta**: B può far girare `anathema-drvcov` sulle nostre collezioni con i driver Intel e vedere che cosa resta MISSING; si allega così com'è a una segnalazione di Anathema | alta | alta |

Restano fuori dalla patch (proposte senza codice): **(a)** righe filtrate di `dmesg` per il TSC (`tsc:`, «TSC ADJUST»,
«Marking TSC unstable», «TSC synchronization ... warp»): servono a capire se un PC ha i contatori sfasati, il caso che
`7d2d31f9` corregge; leggere `/dev/kmsg` dalla sonda è delicato, meglio dalla guida con `dmesg`. **(b)** `iio` e `hwmon`
(solo tipi). **(c)** un avviso in `checks.py` quando un xHCI ha più di 15 porte (somma `maxchild` dei suoi root hub; la
HD 530 su H170 ne ha 26): con Anathema decide AnathemaUSBMap, con OpenCore serve la mappa delle porte.

### C. La lista di compatibilità (`hwprobe/anathema.py`)

- **Nessun aggiornamento da fare a `data/anathema-compat.json`:** è byte per byte uguale a
  `installers/macos/Sources/AnathemaKit/Resources/compat.json` in `9a5310c`, `8083935`, `a8b20fb` e `d7a1104`, e a quella in
  rete (`raw.githubusercontent.com/summythq/anathema-hwdb/agent/hwdb-rust/data/compat.json`, scaricata il 24/12). Il ramo
  `main` di anathema-hwdb non la ha ancora (404): `COMPAT_URL` in `anathema.py` punta lì, l'installatore macOS di Anathema
  usa invece `agent/hwdb-rust` (`Compat.swift`, `CompatSource.url`). **Proposta:** in `hmlsys.py` scaricare prima da
  `agent/hwdb-rust`, poi da `main`, come fa `Compat.swift` (l'URL da usare è scritto lì).
- **Proposta (media, nessun codice):** leggere anche la tabella del controllo dei loro installatori,
  `crates/anathema-core/data/compat.json` (5 KB, MIT, schema diverso: regole `match` per `cpu`, `storage`, `network`, `gpu`,
  `audio`, `usb`, `input`, più `not_working`; la logica è `judge()` in `crates/anathema-core/src/check.rs`: la prima regola i
  cui campi coincidono). Copia in `data/anathema-core-compat.json` con il suo `LICENSE` accanto, e in `anathema.py` una
  riga «Il controllo dell'installatore di Anathema dice: ...» per CPU, schede e portatile. Per i nostri PC direbbe: CPU
  6/142 (Latitude, NUC8) e 6/94 (HD 530) **supported**; grafica Intel «partial: funziona ma lenta»; Wi-Fi «no Wi-Fi»; I219
  del NUC8 (`8086:15be`) «partial» (AnathemaEM); audio «no sound» (vecchio: con `M27_HDA=1` AnathemaHDA c'è); portatile
  «tieni a portata una tastiera USB». Attenzione: il loro `is_laptop` accetta i tipi di chassis 8, 9, 10, 14, 31, 32 ma **non
  il 30 (Tablet)**; se il 5285 dichiara 30 la riga sul portatile non uscirebbe (da vedere nei dati veri).
- **Proposta (alta per gli amici con PC recenti, nessun codice):** in `anathema.py::verdict_cpu`, un Intel famiglia 6 con un
  modello fuori dall'elenco che il kernel di 27 conosce (0x17, 0x1a, 0x1e, 0x1f, 0x2e, 0x25, 0x2c, 0x2f, 0x2a, 0x2d, 0x3a,
  0x3e, 0x3c, 0x3f, 0x45, 0x46, 0x3d, 0x47, 0x4e, 0x55, 0x5e, 0x7d, 0x7e, 0x9f, 0x8e, 0x9e, 0xa5: test
  `an_intel_processor_the_kernel_does_not_know_is_refused` in `check.rs`) deve dire **«non supportato: il kernel si ferma
  all'avvio»**, non «non ancora provato» come oggi. Un 12º-14º generazione oggi riceve un giudizio troppo buono.
- La voce `0bda:8153` della lista (kext `AppleUSBHostMergeProperties`) resta fuorviante, come già notato da E: per la rete
  servono `M27_NET=1 M27_NET_URE=1`. Si può segnalare agli autori di anathema-hwdb.

## Formati che i loro strumenti leggono

- `anathema-drvcov` legge: il loro formato `# anathema hwprobe 1` (da `hwprobe.sh`, `hwprobe.ps1` o `\anathema\hwdump.txt`),
  oppure l'uscita di `lspci -nn` / `lspci -nnvk` così com'è (`crates/anathema-kc/src/drvcov/inventory.rs::parse`). Il nostro
  `anathema-dispositivi.txt` (`vvvv:dddd class=cccccc`) è per `hwdb check`, non per drvcov.
- I loro installatori (Linux, Windows, la GUI `tools/m27/gui/installer`) **non leggono file d'inventario**: fanno il
  controllo da soli (`check.rs::probe`, legge `/proc/cpuinfo`, `/proc/meminfo`, la variabile SecureBoot,
  `/sys/bus/pci/devices`, `chassis_type`) e lo giudicano con `crates/anathema-core/data/compat.json`. L'installatore macOS
  giudica con la tabella di anathema-hwdb (schema 1). Quindi l'unico formato utile da scrivere è quello di drvcov
  (proposta B10).

## La bozza di patch

`proposta-hwprobe.patch` (651 righe aggiunte, 19 tolte; fatta su `prossima-versione` `7fb49b6`, si applica senza modifiche
anche a `main` `00277d7`). Contiene A1-A4 e B1-B10. File: `util.py`, `usb.py`, `inputdev.py`, `dmi.py`, `pci.py`, `acpi.py`,
`extra.py` (nuovo), `collect.py`, `report.py`, `anathema.py`, `i18n_en.py`, e il test nuovo
`tests/test_hwprobe_riservatezza.py` (9 prove: codice 8S, fotocamera Lenovo finta, MSDM non copiata, DMI.bin ripulito
e ancora leggibile, nome del trackpad Bluetooth, porte PCIe con e senza collegamento, intestazione ACPI, rfkill/HID/codec,
inventario nel formato di Anathema).

- Prova: `git apply proposta-hwprobe.patch` in una copia di `prossima-versione`, poi
  `python3 -m unittest discover -s tests` (con `textual>=8,<9`): **595 test, tutti OK, 22 saltati** (prima 586, OK, 22
  saltati). I test esistenti non sono toccati.
- Provata anche su un Linux vero (una macchina virtuale): `python3 -m hwprobe --report DIR` scrive `anathema-hwprobe.txt` con
  `[system]`, `[pci]` e 13 sezioni `[acpi]`, `extra` con clocksource `tsc` e i bit del TSC, nessun errore.
- **Non provato:** che `anathema-drvcov` legga il nostro `anathema-hwprobe.txt` (non ho compilato i loro strumenti). Il
  formato segue `docs/driver-coverage.md` e i nomi delle chiavi di `inventory.rs::parse_probe`. Comando per B, su una
  copia di Anathema `d7a1104`:
  `cargo run -p anathema-kc --bin anathema-drvcov -- anathema-hwprobe.txt --kc xkc.bin --also tools/m27/kext`.
- Il nome del file e le scelte (riempire con «0», `(part code)` in inglese come loro) sono da decidere con C.

## Da provare sul PC vero

Con la patch nella live: «Salva il rapporto», poi controllare sulla chiavetta, nella cartella `HackMate-Live-Rapporto`:

    ls acpi/ | grep -i msdm          # non deve uscire niente
    strings dmi/DMI.bin | grep -i -e "$(cat /sys/class/dmi/id/product_serial)"   # dalla live: niente
    ls audio/ hid/ anathema-hwprobe.txt
    python3 -c "import json;f=json.load(open('facts.json'));print(f['extra']['rfkill'], f['extra']['sleep'])"

Sul Latitude, in più: in `facts.json` le porte PCIe (`pci[].caps.pcie.dll_link_active`) della Wi-Fi e del lettore SD
devono essere `true`; `usb.devices` deve avere la tastiera della cover e il Bluetooth 8087:0a2b con il suo `bcd_device`;
`extra.i2c` il touchpad e il touchscreen con il percorso ACPI. Senza la patch, gli stessi dati li dà già `raccogli.sh` di E
(tranne lo stato dei collegamenti PCIe, che però si legge in `lspci -nnvv`: «LnkSta: ... DLActive+»).

## Licenze: che cosa possiamo prendere

- **Anathema** (`LICENSE` in `d7a1104`): MIT, «Copyright (c) 2026 Anathema contributors». **anathema-hwdb**: MIT,
  «Copyright (c) 2026 summyt» (già in `hwprobe/data/anathema-hwdb-LICENSE`). **HackMate-Live**: MIT.
- **Idee e formati** (la regola dell'8S, il formato `# anathema hwprobe 1`, l'elenco dei modelli Intel noti al kernel):
  liberi; si cita il commit per onestà. La patch fa così: codice nostro, con il riferimento a `4ba3b971` e a
  `docs/driver-coverage.md`.
- **Dati** (le due `compat.json`): si possono copiare, purché accanto ci sia il loro avviso di copyright e il testo MIT (come
  già per anathema-hwdb). Per `crates/anathema-core/data/compat.json` serve un file `anathema-LICENSE` con l'avviso
  «Anathema contributors».
- **Codice** (anche pezzi di `hwprobe.sh` o di `drvcov`): permesso dalla MIT alle stesse condizioni (avviso e licenza
  nel file o accanto). Per regola del progetto non copiamo grossi pezzi: si riscrive e si cita.
- Attenzione a cose che **non** sono loro: `THIRD_PARTY.md` elenca codice con altre licenze (lzfse BSD-3 di Apple, ACPICA,
  azalia di OpenBSD in AnathemaHDA): non riguardano la sonda, ma se un giorno si prende codice da `tools/m27/kext/*` va
  controllata la licenza del singolo file.

## Righe per STATO

- **G5 (24/12), sonda hardware:** la `hwprobe` copia sulla chiavetta («Salva il rapporto») `acpi/MSDM.aml` (chiave di
  Windows in chiaro) e `dmi/DMI.bin` (seriale, UUID): da correggere per primo (proposta per C, patch pronta in
  `tools/ricerca-anathema-nuovo/g5/proposta-hwprobe.patch`, 595 test OK). Il codice 8S di Lenovo (Anathema `4ba3b971`) da
  noi tocca solo i nomi USB di Bluetooth e rete: `util.clean_label` nella patch.
- La patch aggiunge anche: elenco USB completo con `bcdDevice`, stato dei collegamenti PCIe (`dll_link_active`, il
  «nolink» di E8), intestazioni ACPI, rfkill, `mem_sleep`, clocksource e bit del TSC, I2C, HID con descrittori, codec
  interi, alimentatori, e `anathema-hwprobe.txt` nel formato del loro `anathema-drvcov` (non ancora provato con drvcov).
- `anathema-compat.json` è identica a quella di `d7a1104` e a quella in rete: niente da aggiornare. Da aggiungere: la tabella
  `crates/anathema-core/data/compat.json` (CPU 6/142 e 6/94 «supported») e il rifiuto degli Intel che il kernel di 27 non
  conosce (oggi «non ancora provato»). Tutto MIT, si può prendere con l'avviso di copyright.
