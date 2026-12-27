# Modo «solo EFI» della guida: risultati

Ramo `guida/solo-efi` (da `prossima-versione`), da unire nella live. Chiesto dal proprietario: chi ha già
un hackintosh funzionante, per esempio un portatile con Tahoe, deve poter preparare solo la cartella EFI di
OpenCore per il suo PC, senza la Recovery di macOS e senza cancellare una chiavetta intera; e controllare in
sola lettura una EFI già esistente.

## Cosa sa già fare HackMate

Letto il codice di HackMate al commit `e9d1cd3` (26/12/2026).

- **Il progetto si è spostato** su `github.com/hackmatelabs/hackmate`. Il vecchio indirizzo
  (`riftaway7-code/hackmate`, quello di `config/build.conf`) funziona ancora: `git ls-remote` dà lo stesso
  commit. Anche l'aggiornamento interno di HackMate (`src/updater.py`) usa già `hackmatelabs/hackmate`.
  Proposta per C: aggiornare `HACKMATE_REPO` e i link nei testi quando conviene (non l'ho toccato).
- **Opzioni da riga di comando**: `--doctor [percorso]`, `--spec`, `--save-spec`, `--explain`, `--ocvalidate`
  e `--demo`. Nessuna opzione per la sola EFI.
- **La sola EFI c'è, nell'interfaccia**: nella schermata «Select Target USB Drive» il pulsante «Don't have
  USB» (`NoUSBPathScreen`) chiede una cartella e la costruzione parte con il dispositivo `"local"`. In
  questo modo HackMate non formatta niente, non scarica la Recovery e scrive in `<cartella>/EFI` OpenCore,
  `config.plist`, i kext, le ACPI e `HackMate-Extras`.
- **La stessa costruzione c'è anche senza schermate.** `src/bridge.py` è il server JSON-RPC (una riga JSON
  per messaggio su stdin e stdout) con cui l'interfaccia Flutter di HackMate fa lavorare il motore.
  `src/build_runner.py` è dichiarato «identico passo per passo» alla costruzione della TUI. Il metodo
  `build.run`, con `device: "local"`, `local_output_path` e `confirm_phrase: "WRITE local"`, è
  proprio la modalità «Don't have USB».
- Cosa non va bene così com'è, per chi ha già una EFI:
  - in modalità `"local"` HackMate scrive dentro la cartella che trova: kext e SSDT vecchi restano
    mescolati con i nuovi;
  - genera sempre un numero di serie nuovo;
  - la «Repair EFI», che tiene il numero di serie, vuole una chiavetta intera e salva la copia della EFI
    in `~/HackMate/backups`, che nella live sta in memoria e sparisce allo spegnimento.

## La scelta e il motivo

**HackMate viene chiamato attraverso `src/bridge.py`**, come fa la sua interfaccia Flutter:

1. `hardware.load_spec`, con lo `spec.json` corretto dalla sonda se la guida l'ha preparato e non è
   spento, come fa `hml-run-hackmate`; altrimenti `hardware.scan`;
2. `recovery.compatible_versions` e `hardware.needs_dgpu_prompt`, per fare le stesse domande di HackMate;
3. `build.run` con:
   - `device: "local"` e `local_output_path` = `/run/hml/solo-efi/nuova`;
   - le risposte della persona (`wifi_kext_mode`, `disable_dgpu`, `dual_boot`);
   - `hackmate_core: false`: il menu di avvio di testo, come «Use the classic text picker» di HackMate.
     Quello grafico su un PC vero ha lasciato lo schermo nero (vedi `hmlcorrezioni`).

Le notifiche `progress` e `log` diventano la barra e le ultime righe nella schermata della guida.

Perché questa strada:

- **È un'interfaccia pubblica di HackMate**, fatta apposta per un'interfaccia esterna. Non si importa
  `hackmate.py`: per farlo andrebbero neutralizzati l'aggiornamento automatico al momento dell'import
  (`check_and_update`, che può rilanciare il processo) e `require_admin`, e andrebbero sostituite le
  schermate.
- **Non si copia la logica di costruzione**, che cambia quasi ogni giorno: le correzioni di HackMate
  arrivano da sole.
- **Un'immagine finta in memoria non serve**: HackMate sa già scrivere in una cartella.

Se un giorno `bridge.py` cambiasse protocollo, la guida mostrerebbe l'errore («HackMate non risponde: …») e
non toccherebbe la chiavetta.

**HackMate scrive sempre in una cartella vuota in memoria, mai sulla chiavetta.** Così:

- la EFI vecchia non si mescola con la nuova;
- un download fallito a metà non lascia sulla chiavetta una EFI rotta;
- solo una EFI completa (`BOOT/BOOTx64.efi`, `OC/OpenCore.efi`, `OC/config.plist`) viene copiata.

Prima della copia, sulla EFI in memoria:

- se la EFI di prima era per **lo stesso modello di Mac**, la nuova ne tiene il numero di serie, l'MLB,
  l'UUID e la ROM (come la «Repair EFI»). Con un modello diverso si tiene quello nuovo e la guida lo dice;
- le **correzioni automatiche della guida** (`hmlcorrezioni.correggi_cartella`), le stesse della chiavetta
  completa (spente con `hml.nofix`).

La copia (`hmlsoloefi.install`), con la destinazione `efi`:

1. controlla lo spazio libero (cluster FAT compresi, più un margine di 2 MB) e il tipo di filesystem letto
   ora con `blkid`, non quello di un elenco vecchio;
2. copia accanto, in `EFI.nuova-HackMate`, e confronta nomi e dimensioni di tutti i file;
3. rinomina la EFI che c'era in `EFI.prima-di-HackMate-AAAAMMGG` (`-2`, `-3`… lo stesso giorno). Su FAT
   non conta il maiuscolo: anche `efi` viene trovata;
4. rinomina la nuova in `EFI`. Se non ci riesce, rimette la vecchia al suo posto;
5. scrive `HackMate-Live-solo-EFI.txt` accanto, con cosa è stato fatto e come tornare indietro.

La copia non porta permessi né date. `shutil.copytree` li copia, e su FAT32 il kernel rifiuta di cambiarli
(EPERM con vfat, ENOSYS con fusefat): l'ho visto nella prima prova.

Con la destinazione `folder`, la EFI va in `HackMate-EFI-AAAAMMGG/EFI`, su FAT32 o exFAT, accanto al resto.

Il disco interno non è mai una destinazione: la EFI si prova prima dalla chiavetta. Per la stessa ragione
nella live non c'è un modo per scrivere nella partizione EFI del disco interno: quel passo si fa da macOS,
come spiega la guida.

Dopo la scrittura, sulla EFI appena scritta si fanno il controllo dei kext della live (`hs.check_kexts`,
come in «Il controllo dei driver (kext)») e `python3 src/hackmate.py --doctor <EFI>`.

**«Controlla una EFI»** (`hmlsoloefi.check_existing`):

1. elenca le partizioni FAT32 di tutti i dischi, prima le partizioni EFI dei dischi interni;
2. controlla con `blkid` che sia FAT32;
3. la monta con `-o ro,nodev,nosuid,noexec,utf8`;
4. lancia `hackmate.py --doctor` e il controllo dei kext;
5. smonta, senza `sync`.

Non scrive nulla: lo dicono i test (`CheckExisting.test_reads_only`) e la prova pratica (impronta SHA-256
del dispositivo uguale prima e dopo).

## Cosa cambia nella live

- `rootfs-overlay/usr/local/lib/hackmate-live/hmlsoloefi.py` (nuovo): partizioni, scrittura con la copia
  di sicurezza, numero di serie, client di `bridge.py`, `--doctor`, controllo in sola lettura.
- `guide.py`:
  - schermata `SoloEfiScreen`;
  - quarta voce nella scelta della strada, al passo «Il tuo computer»;
  - voce in fondo al menu F9;
  - due righe di CSS.
- `hml-run-hackmate --update-only`: aggiorna HackMate (come sempre: `git fetch` e `reset`, più le
  dipendenze) senza avviarlo. La guida lo chiama prima di aprire `bridge.py`.
- `docs/come-usare.md`, `docs/how-to-use.md`: sezione «Solo la cartella EFI (per chi ha già macOS)».
- `tests/test_hmlsoloefi.py` (39 test).
- `tools/solo-efi/prova-loop.sh`, `prova-loop.py`, `.github/workflows/prova-solo-efi.yml`: la prova pratica.

## Le schermate

Dal passo «Il tuo computer», **Avanti**, la scelta della strada ha una quarta voce:
«Ho già macOS qui: solo la cartella EFI di OpenCore, oppure controlla una EFI». Si arriva anche dal menu
F9: «Solo la cartella EFI di OpenCore, o controlla una EFI (per chi ha già macOS)».

La schermata «Solo la cartella EFI di OpenCore» spiega cosa fa e ha tre pulsanti: «← Torna alla guida»,
**«Prepara la EFI»** e «Controlla una EFI».

«Prepara la EFI» fa queste domande, in finestre con le frecce e Invio (Esc annulla):

1. «Dove metto la EFI?»:
   - «Nella cartella principale di una chiavetta FAT32: si avvia, per provarla (consigliato)»;
   - «In una cartella nuova su una chiavetta FAT32 o exFAT: solo da copiare, non si avvia».
2. «Su quale chiavetta?»: righe come «Chiavetta SanDisk Ultra 31 GB, partizione EFI di sistema FAT32 da
   200 MB (/dev/sdb1)».
3. «Per quale macOS?»: le versioni di HackMate, con «- consigliato qui» su quella della sonda.
4. «Wi-Fi / Bluetooth», solo se c'è un Wi-Fi riconosciuto:
   - «Standard: itlwm con HeliPort (va con tutte le versioni, Tahoe compreso)»;
   - «Nativo: AirportItlwm (solo fino a Sonoma)»;
   - «Nessuno: non toccare il Wi-Fi integrato».
5. «Due schede video», solo se HackMate lo chiederebbe.
6. «Sullo stesso computer c'è anche Windows o Linux?».
7. «Preparo la EFI?», con il riepilogo, il nome della copia di sicurezza, «Non formatto e non tocco gli
   altri file».

Poi c'è la barra con le ultime righe di HackMate, e alla fine:

- **COSA HO FATTO**: i kext, le tabelle ACPI e «Niente Recovery», la EFI di prima rinominata, il numero di
  serie tenuto o nuovo, le correzioni automatiche, le SSDT da aggiungere a mano;
- **CONTROLLI SULLA EFI SCRITTA**: il controllo dei kext e il controllo di HackMate (conteggi in italiano,
  voci in inglese);
- **COME PROVARLA SENZA RISCHI**, **SE VA TUTTO BENE: METTERLA NEL DISCO DEL COMPUTER**, **COME TORNARE
  INDIETRO**;
- **DA SAPERE**: la mappa USB automatica, `HackMate-Extras` da non copiare nel disco interno, le SSDT
  valide solo per questo PC, il confronto dei `config.plist` se la EFI vecchia era fatta a mano.

«Controlla una EFI» chiede «Quale EFI controllo?», con la nota «Leggo soltanto: la partizione si apre in
sola lettura e non scrivo niente, neanche sul disco interno.». Il risultato mostra un riquadro verde, giallo
o rosso, il modello di Mac configurato, le altre cartelle della EFI, i kext, il `--doctor` e, sempre, «Non
ho scritto nulla su /dev/…».

## Test

- `tests/test_hmlsoloefi.py`, 39 test:
  - **scelta della destinazione**: niente disco di avvio, solo USB per scrivere, partizioni EFI interne
    per il controllo, NTFS escluso;
  - **copia di sicurezza della EFI esistente**: contenuto identico byte per byte, secondo giro con `-2`,
    `efi` minuscolo, cartella nuova;
  - **errori**:
    - partizione non FAT32, sia controllata prima di montare sia rifiutata;
    - exFAT solo per la cartella;
    - spazio insufficiente, senza scrivere nulla;
    - copia rovinata: la EFI vecchia resta;
    - rinomina fallita: la EFI vecchia torna al suo posto;
    - `chmod` e `utime` che falliscono come su FAT32;
    - mount fallito;
  - **nessuna scrittura nel controllo**: impronta e data di ogni file uguali, montaggio `ro`, nessun `rw`
    né `sync`, smontaggio;
  - **numero di serie**: stesso modello, modello diverso, numero finto;
  - **client di `bridge.py`**, con un bridge finto: `spec.json` sì o no, i parametri di `build.run`
    (`device local`, niente Recovery), notifiche di un'altra richiesta ignorate, errori, processo chiuso;
  - **la schermata, con Textual**: dalla scelta della strada, il percorso intero fino al risultato, nessuna
    chiavetta, il controllo, l'inglese;
  - **`--doctor` vero** di HackMate, con `HACKMATE_SRC`.
- Tutta la serie `tests/`, con `HACKMATE_SRC` impostato: **633 passati, 1 saltato** (PHP, Node e zstd
  c'erano). Anche `python3 -m unittest discover -s tests`, come fa build-iso, passa per
  `test_hmlsoloefi` e `test_guide`.

## Prove pratiche

### 1. Qui, nel contenitore (`prova-loop.sh`)

Il kernel non ha il modulo vfat: ho usato fusefat dietro un finto `mount`.

- HackMate vero (`bridge.py`, `build.run` `"local"`) ha costruito la EFI, ma senza kext: in questo
  contenitore l'API di GitHub è bloccata.
- È venuto fuori il problema di `shutil.copytree` su FAT32, corretto.
- fusefat 0.1a perde il contenuto delle cartelle rinominate (provato a parte, con `mv` di una cartella
  piena). Quindi qui la rinomina non si può provare: la prova vera è la 2.

### 2. GitHub, run `52028931403` (workflow `prova-solo-efi`, ramo `guida/solo-efi`, ubuntu-24.04, kernel con vfat): **riuscita**

1. **I test.** I 39 test passano, compreso il `--doctor` vero.
2. **La chiavetta finta.** Immagine FAT32 da 256 MB su `/dev/loop0`, con dentro una «EFI vecchia» finta
   (MacBookPro15,2, numero di serie `C02PROVA0001`) e una cartella `Documenti/appunti.txt`.
3. **La costruzione.** Profilo di un portatile Kaby Lake R, cioè l'`spec.json` che la sonda passa a
   HackMate: i5-8250U, UHD 620, Wi-Fi Intel 8265, ALC256, NVMe, touchpad I2C. Scelto macOS Tahoe (26).
   HackMate `e9d1cd3`:
   - ha scaricato 25 kext su 26 e OpenCore 1.0.8;
   - ha fatto 4 SSDT; SSDT-PLUG va aggiunta a mano (sulla macchina di GitHub serve SSDT-PLUG-ALT);
   - nel suo controllo dice «43 checks passed»;
   - Recovery non scaricata.
4. **La scrittura:**
   - `EFI` nuova completa: `BOOT/BOOTx64.efi`, `OC/OpenCore.efi`, `OC/config.plist`, `OC/ACPI` (4 SSDT),
     `OC/Drivers`, `OC/Kexts` (25 kext), `HackMate-Extras` (HeliPort, USBToolBox);
   - la EFI vecchia è diventata `EFI.prima-di-HackMate-20261227`, con tutti i suoi file;
   - `Documenti/appunti.txt` è rimasto com'era;
   - c'è la nota `HackMate-Live-solo-EFI.txt`;
   - il numero di serie è stato tenuto (stesso modello);
   - le correzioni automatiche hanno fatto: itlwm, tastiera, touch;
   - il controllo dei kext della live dice: 25 kext, nessun mancante.
5. **Il controllo in sola lettura** della chiavetta appena scritta: OpenCore trovato, modello MacBookPro15,2,
   kext a posto. Impronta SHA-256 del dispositivo **uguale prima e dopo**
   (`315ce6d9…91c4`).

Il `--doctor` di HackMate sulla EFI che HackMate stesso ha appena fatto dà:

- 1 grave: «Orphaned ACPI rename: OSID to XSID». La rinomina di SSDT-XOSI resta senza la tabella che
  definisce XSID;
- 1 avviso: «USB ports are not mapped». Sulla macchina di GitHub la mappa automatica non si fa: «iasl
  unavailable», «could not extract usbdump.exe»;
- 1 nota: «Verbose boot is on».

L'`ocvalidate` di HackMate segnala 3 volte «Missing key HideVerbose». Sono difetti del costruttore di
HackMate su questa macchina virtuale; la guida li mostra come sono. Su un PC vero le SSDT e la mappa USB
vengono dalle tabelle di quel PC.

## Limiti

- **Mappa USB**: è quella automatica di HackMate (UTBMap). Su alcuni PC non si fa: senza mappa macOS vede
  solo le prime 15 porte. Per una mappa precisa: USBToolBox da Windows.
- **SSDT**: fatte da SSDTTime sulle tabelle del PC su cui gira la live, quindi valide solo lì. Quelle che
  non riescono sono elencate in `EFI/OC/ACPI/README_MANUAL_SSDTS.txt` e nella schermata finale.
- **Una EFI fatta a mano** può contenere correzioni (proprietà della grafica, patch ACPI particolari) che
  HackMate non conosce. La guida tiene la EFI vecchia accanto e consiglia di confrontare i `config.plist`;
  non li unisce da sola.
- **Numero di serie**: viene tenuto solo se la EFI vecchia è sulla stessa chiavetta e per lo stesso modello
  di Mac. La EFI del disco interno non viene letta per questo.
- **Dimensione**: con `HackMate-Extras` e la copia dei kext prima delle correzioni la EFI arriva a qualche
  decina di MB. Va bene su una chiavetta. Sul disco interno `HackMate-Extras` non va copiata (lo dicono
  schermata e documentazione).
- **Spazio libero**: se il filesystem non lo dichiara (alcuni FUSE), il controllo dello spazio viene
  saltato. Con il vfat del kernel c'è sempre.
- **Lingua**: le voci del `--doctor` restano in inglese, come le scrive HackMate; i conteggi e il resto sono
  in italiano.

## Da verificare (per C, fuori da questo ramo)

`hmlcorrezioni.correggi_cartella`, quando corregge una chiavetta (`PostScreen`), copia i kext con
`shutil.copytree`. Sul vfat del kernel `copystat` può fallire con EPERM: con le opzioni di mount
predefinite i file appaiono 0755 e un `chmod` a 0644 viene rifiutato. Siccome la correzione è «tutto o
niente», la sostituzione di itlwm potrebbe fallire e annullare tutte le correzioni. Nel modo «solo EFI» le
correzioni si fanno nella cartella in memoria, quindi lì non succede. La prova di `prova-correzioni` lavora
su una cartella, non su una partizione FAT32: conviene provarlo su una chiavetta vera o con un loop device.
