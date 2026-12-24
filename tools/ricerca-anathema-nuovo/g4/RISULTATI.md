# G4: l'installatore di Anathema 0.1.1 e 0.1.2 rispetto alla 0.1.0 che usiamo

Letto il 24/12 a tavolino, senza run di GitHub. Versioni di Anathema (licenza MIT, `LICENSE` del loro repository):

| nome | commit | data |
| --- | --- | --- |
| `installer-v0.1.0` (la nostra, sul ramo `prossima-versione`) | `8083935` | 22/12 |
| `installer-v0.1.1` | `791efbf` | 22/12 |
| `installer-v0.1.2` | `a8b20fb` | 23/12 |

I tag sono «leggeri»: non hanno note di rilascio, e nel repository non c'è un CHANGELOG. Le note qui sotto vengono
dai 105 commit (145 con le unioni) di `git log 8083935..a8b20fb` e dai file cambiati (159).

Confronto fatto con il ramo `origin/prossima-versione` (`7fb49b6`), letto con `git show`, e con i rami non uniti
`guida/metal-intel` (`d4863e1`) e `guida/opengl-intel` (`43df89c`), che toccano gli stessi file.

## 1. In breve

- **Quasi tutta la 0.1.1 e la 0.1.2 riguarda strade che noi non usiamo:** l'installatore grafico
  (`tools/m27/gui/installer`), il nuovo menu di avvio (`tools/m27/gui/chooser`), lo scrittore di chiavette
  (`crates/anathema-flash`) e le app per Windows, Mac e Linux (`installers/`). Noi usiamo la pipeline portatile
  (passi 05, 20, 30, 40, 50, 81, 82, 70) e poi scriviamo il disco già pronto con `costruisci-in-alpine.sh scrivi`.
- **I passi che usiamo non cambiano:** `70-stick-portable.sh`, `81-install-host.sh`, `82-disk-host.sh`,
  `05-src-portable.sh`, `40-aot-portable.sh`, `builds.conf` sono identici. Stessi nomi dei risultati
  (`deb/pipe273.target.qcow2`, `stick/stick.img`, `target_uuid`, `credentials/`), stessa ESP a LBA 40, stesso
  `cpus=1` (si toglie sempre con `M27_CPUS=0`). Nessun kext, nessuna collezione, nessun ricompilatore cambiato.
- **Quello che ci arriverebbe spostando `ANATHEMA_REV` alla 0.1.2** è poco e tutto in meglio (§ 4): il caricatore
  che non spegne più il PC quando va in panic ma lo scrive in `\anathema\boot.log` e torna al firmware, le voci a zero
  delle tabelle ACPI saltate, il salvaschermo «Hello» nella sessione, lo sfondo fisso anche per gli account nuovi.
- **Le patch si applicano ancora** (prova con `git apply --check` su un export, § 5): la 03, la 04 e
  `anathema-media-x86.patch` vanno senza modifiche su `791efbf` e `a8b20fb`. Il `Cargo.lock` di m27src è identico.
- **Da imitare nella nostra installazione sul disco** (§ 3): come mettono la voce nel menu di avvio del PC (mai
  prima di un altro sistema, in fondo all'ordine, con BootNext per il primo avvio, senza voci doppie), il rifiuto dei
  dischi con settori da 4096 byte con il motivo, l'avviso se il portatile va a batteria, il tasto del menu di avvio per
  marca (Dell: F12).
- **Non serve copiare il loro menu di avvio:** il nostro passo cancella tutto il disco scelto, quindi non mette mai
  macOS accanto a un altro sistema sullo stesso disco. Serve invece non rubare l'avvio a un Windows che sta su
  **un altro** disco (§ 3.1).
- **Correzione per lo STATO (§ 3.5c):** l'avviso «su un portatile può servire una tastiera USB» **non è nuovo della
  0.1.1/0.1.2** e non è nell'installatore: è una frase dei loro appunti per gli sviluppatori
  (`tools/m27/drivers/handoff/laptop.md`, già prima della 0.1.0) e delle note di `tools/m27/r273/RELEASE-NOTES.md`
  («PS/2 non ha driver, usate tastiera e mouse USB»). Il testo per noi è comunque utile (§ 6.3).

## 2. Cosa c'è nella 0.1.1 e nella 0.1.2 (con i commit)

### 2.1 Il menu di avvio che prende il posto del caricatore (solo nell'installatore grafico)

`tools/m27/gui/chooser/` (nuovo, «anathema-start-menu»), `tools/m27/gui/installer/src/efi.rs`, `bootmove.rs`.

- Quando l'installatore grafico mette macOS su un disco interno e nel PC c'è un altro sistema (su un altro disco),
  il programma all'indirizzo «di riserva» `\EFI\BOOT\BOOTX64.EFI` della partizione EFI di macOS non è più il
  caricatore ma un piccolo menu: 5 secondi, poi parte il sistema scelto come predefinito. Il caricatore vero va in
  `\EFI\Anathema\BOOTX64.EFI` (dove lo cerca il loro aggiornatore), le impostazioni in `\anathema\start.cfg`
  (`ab9b81c6`, `17756201`, `1a64786c`). Se il firmware rifiuta le voci (memoria delle variabili piena o bloccata) il
  menu prende comunque il posto del caricatore (`b62515b0`).
- L'installatore **chiede quale sistema parte per primo** e lo si può cambiare dopo (`17756201`). Con macOS primo
  dice cosa fare se il PC avvia lo stesso l'altro sistema (`8c4aa84c`); accanto a un sistema che parte per primo dice
  che macOS va scelto nel menu (`f7d8e91b`, `7c381bc2`).
- Il menu **ricrea la voce dell'altro sistema** quando il PC l'ha persa (dopo un reset o un aggiornamento del BIOS) e la
  mette in fondo all'ordine, perché alcune schede ignorano BootNext per una voce fuori dall'ordine e altre la
  cancellano (`08a472c0`). Non crea mai voci doppie: riusa quella che c'è (`chooser/src/lib.rs`, `find_entry`).
- **Si ferma dopo 8 avvii veloci di fila** (`6ab82791`, `QUICK_LIMIT = 8` in `chooser/src/lib.rs`): se il firmware
  non fa quello che chiede BootNext, il menu ripartirebbe all'infinito. Lo capisce da BootNext ancora impostato, dal
  contatore di avvii e dall'orologio, in quest'ordine (`bcfdf561`, `69ace482`, `bc4b684b`, `dcffe272`); senza un
  orologio affidabile si ferma dopo 10 (`BLIND_LIMIT`). Fermarsi vuol dire aspettare una scelta, non spegnere.
- Con più sistemi installati resta predefinito quello che il PC avvia adesso (Windows e Ubuntu con GRUB primo: prima
  prendeva Windows perché era il primo dell'elenco, `bebb801a`). OpenCore è riconosciuto e lasciato decidere, nascosto
  dal suo elenco con `.contentVisibility` (`9bc9010a`, `1a64786c`). Le voci di sistemi cancellati sono ignorate.
- Dischi che non si possono leggere, vecchi dischi MBR, Linux avviato in modo BIOS da un disco GPT: il menu aspetta a
  ogni avvio invece di dire «nessun altro sistema» (`eb8eede9`, `fe798d12`, `ff61cc95`, `95a2720f`, `9486ae48`,
  `88aa382c`).
- Il menu disegna senza prendersi lo schermo in esclusiva (`03620fa7`) e non spegne più il PC se la console di testo
  manca o dà errore (`397162fc`). È la correzione principale della 0.1.2 (`a8b20fb`: «macOS from the start menu shows
  a picture on PCs whose text console failed»).
- Per provarlo hanno scritto un simulatore di firmware (`tools/m27/fwsim/`, con casi di schede vere: HP che avvia solo
  i percorsi Microsoft e di riserva, un BIOS AMI di un portatile ASUS che cancella le voci che non ha fatto lui, ecc.).
  Nei commit c'è spesso «Untested: not run in a vm yet».

### 2.2 Dischi con settori da 4096 byte

- Lo scrittore di chiavette rifiuta **sempre** una chiavetta con settori logici diversi da 512 byte, con il motivo
  («A PC can't start the installer from this drive, because it has sectors of N bytes. Use another USB drive.»);
  prima la rifiutava solo se si aggiungeva la copia di macOS (`623108d2`, `crates/anathema-flash/src/safety.rs`).
- L'installatore grafico rifiutava già nella 0.1.0 un disco di destinazione da 4096 byte
  (`Refusal::Sector`, «This drive uses a sector size the installer can't write.»). Nuovo: un **altro** disco da 4096
  byte non viene più letto e conta come «non chiaro» (il menu aspetta), mai come «nessun sistema» (`892e9b68`).

### 2.3 La rete che va e torna (installatore grafico)

`9cd19405`: il download aspetta, richiede da solo e si arrende solo dopo 10 minuti senza risposta. `82877f2a`: una rete
che torna (indirizzo arrivato tardi, Wi-Fi, impostazioni a mano) viene usata di nuovo. `2a4400ba`: niente tempo
stimato mentre Internet manca. `8b4548d0`: dice che quello già scaricato resta.

### 2.4 Altro nell'installatore grafico

- Avviso se il **portatile va a batteria**, prima e durante l'installazione (`2c96b00a`, `screens.rs` righe 595 e 1100).
- Il tasto del menu di avvio per marca (`model.rs`, `boot_menu_key`: Dell F12, Lenovo F12, HP Esc poi F9, ASUS F8 o
  Esc sui portatili, Acer F12, MSI F11, ASRock F11, Gigabyte F12, Intel F10).
- Avviso se un altro disco ha lo stesso identificativo (una copia, o metà di uno specchio) (`90888a21`); mai offerti
  dischi parte di un RAID, di una cache o di un volume su più dischi, né quelli di RAIDXpert2 di AMD (`572ed5d2`,
  `6ddcfcd0`).
- macOS parte con la **disposizione di tastiera scelta** (`e6169dd1`, `crates/anathema-rootapply/data/keyboards.tsv`:
  `it` → «Italian - Pro») e con il nome completo della persona (`ef156088`, `46b0d343`).
- Processori: testi presi dai rapporti veri, avviso per gli Intel a basso consumo (`56df82c8`,
  `crates/anathema-core/data/compat.json`: «Haswell to Comet Lake … on real PCs with a 4th generation Dell, an 8th
  generation NUC and an i9-10900»).
- **Salvaschermo** (`a60c8a3a`, poi `5acb6563` e `cbdca534`): «Hello» di Apple come salvaschermo predefinito; nella
  sessione resta acceso perché è l'unico blocco per inattività; spento solo alla finestra di login (lì il salvaschermo
  di Apple è un video che tiene occupati due processori senza scheda grafica).

### 2.5 Cosa cambia nei pezzi che usiamo noi

Elenco completo dei file cambiati che finiscono nella nostra costruzione:

| file | commit | effetto per noi |
| --- | --- | --- |
| `crates/anathema-xboot/src/main.rs`, `Cargo.toml` | `1af96436` | una riga di testo che non si scrive non ferma più l'avvio; un panic del caricatore va in `\anathema\boot.log` e sulla seriale, aspetta 10 s e **torna al firmware** invece di spegnere il PC (prima il gestore di serie del pacchetto `uefi` spegneva) |
| `crates/anathema-xboot/src/acpi.rs`, `main.rs` | `e6abbae8` | le voci a zero della XSDT si saltano dappertutto (prima solo in un punto su tre; utile con firmware veri che lasciano voci vuote) |
| `tools/m27/r273/pipeline/guest/anathema-bootfix.sh` (dentro `m27-apply`) | `e6abbae8` | sospensione e spegnimento dello schermo tolti solo al primo avvio: le scelte fatte dopo in Impostazioni restano |
| `crates/anathema-media/src/m27_apply.rs` (passo 81) | `e43ac0d9`, `46b0d343` | sfondo fisso anche per gli account creati dopo; nome completo se c'è `creds/fullname` (noi non lo scriviamo: resta il nome utente) |
| `tools/m27/r273/pipeline/gen_wallpaper_index.py` (passo 50) | `5acb6563` | salvaschermo «Hello» come scelta per l'inattività |
| `crates/anathema-rootapply` | `e6169dd1`, `cbdca534` | **non** ci riguarda: la tastiera e lo spegnimento del salvaschermo alla finestra di login sono solo nell'installatore grafico (`root-apply`), non in `m27-apply` che usiamo noi |
| `tools/m27/r273/pipeline/45-companion.sh` | `e6abbae8` | non lo eseguiamo |

## 3. La nostra installazione sul disco: cosa va adeguato

Oggi (`costruisci-in-alpine.sh`, fase `scrivi`; `hmlanathema.install_targets`; `guide.py`, `AnathemaScreen._ask_write`):
il disco scelto viene **cancellato tutto** con `qemu-img convert` (GPT a settori da 512 byte, ESP a LBA 40, cioè
byte 20480), poi i file del caricatore nella ESP con mtools, poi, solo per un disco interno e se la live è partita in
UEFI, `efibootmgr -c -d "$DEV" -p 1 -L "macOS 27 (Anathema)" -l '\EFI\BOOT\BOOTX64.EFI'`.

### 3.1 La voce nel menu di avvio del PC (NVRAM)

**Cosa succede oggi:** `efibootmgr -c` mette la voce nuova **in testa** a BootOrder. Quindi:

1. Con Windows (o Linux) su **un altro disco**, il PC da quel momento avvia sempre macOS 27. Siccome è ricerca e su PC
   veri spesso si ferma, chi non conosce il menu del firmware resta senza Windows a ogni accensione. È esattamente il
   problema che il loro menu di avvio risolve; la loro regola per la voce è scritta in testa a
   `tools/m27/gui/installer/src/efi.rs`: la voce nuova va **in fondo** all'ordine, si usa **BootNext** per il primo
   avvio, nessun'altra voce viene spostata o riscritta.
2. **Voci doppie:** ogni «Installa su un altro disco» o reinstallazione aggiunge un'altra «macOS 27 (Anathema)». Loro
   riusano la voce che c'è (stessa etichetta e stessa partizione) e scelgono un numero che non sia citato da BootOrder
   o BootNext (`8a8b7d91`, `aa5e11f8`, `24f34ca0`, `efi.rs` `new_number`): un numero lasciato libero da una voce
   cancellata ma ancora nell'ordine farebbe finire la nostra al suo posto, forse il primo.
3. Con un solo disco (il caso del Latitude: Windows sull'unico SSD, cancellato), la voce di Windows resta nella NVRAM
   ma punta a una partizione che non c'è più; la nostra in testa va bene.

**Doppio caricatore:** non c'è. Noi non mettiamo mai il nostro caricatore accanto a un altro sullo stesso disco: il
disco scelto è solo nostro e ha `\EFI\BOOT\BOOTX64.EFI` = caricatore di Anathema. Resta un rischio che descrivono
anche loro (`efi.rs`, righe 14-17): dopo un reset del BIOS il firmware può avviare da solo il percorso di riserva di un
disco qualsiasi, e se sceglie il nostro parte macOS invece di Windows. Si risolve dal menu del firmware; va detto nel
testo (§ 6.2). Il loro menu non serve a noi finché non installiamo accanto a un altro sistema sullo stesso disco.

**Proposta per `costruisci-in-alpine.sh`, fase `scrivi`** (al posto del blocco `efibootmgr -c` attuale; da adattare
ai rami `guida/metal-intel` e `guida/opengl-intel`, che aggiungono passi dopo `usb-disco` ma non toccano questo blocco):

```sh
		lab="macOS 27 (Anathema)"
		nostra=$(lsblk -lnpo PARTUUID "$DEV" | sed -n 2p)        # la partizione EFI appena scritta (p1)
		altre=$(lsblk -lnpo PARTUUID | grep -v -x -F -e "$nostra" -e '' || true)   # partizioni di altri dischi
		v=$(efibootmgr -v 2>/dev/null || true)
		# 1. via le nostre voci rimaste da un'installazione precedente su questa partizione (mai voci di altri)
		printf '%s\n' "$v" | grep -i "^Boot[0-9A-F]\{4\}\*\? $lab.*$nostra" | cut -c5-8 | while read -r n; do
			efibootmgr -q -b "$n" -B || true
		done
		# 2. un numero mai citato: né da una voce né da BootOrder o BootNext
		v=$(efibootmgr -v 2>/dev/null || true)
		usati=$(printf '%s\n' "$v" | sed -n 's/^Boot\([0-9A-Fa-f]\{4\}\).*/\1/p; s/^Boot\(Order\|Next\): *//p' | tr ',' '\n' | tr a-f A-F)
		n=0; while printf '%s\n' "$usati" | grep -q -x "$(printf %04X $n)"; do n=$((n + 1)); done; num=$(printf %04X $n)
		# 3. c'è un altro sistema avviabile? una voce che avvia un file su una partizione di un altro disco ancora collegato
		altro=""
		for g in $(printf '%s\n' "$v" | grep -o 'HD([0-9]*,GPT,[0-9a-fA-F-]*,' | cut -d, -f3); do
			printf '%s\n' "$altre" | grep -q -i -x "$g" && altro=1
		done
		if efibootmgr -q -c -b "$num" -d "$DEV" -p 1 -L "$lab" -l '\EFI\BOOT\BOOTX64.EFI'; then
			if [ -n "$altro" ]; then
				# la nostra in fondo all'ordine e solo il prossimo avvio: l'altro sistema resta quello predefinito
				ordine=$(efibootmgr | sed -n 's/^BootOrder: *//p' | tr ',' '\n' | grep -v -x "$num" | paste -sd,)
				efibootmgr -q -o "${ordine:+$ordine,}$num" && efibootmgr -q -n "$num" || true
				echo "voce=fondo" >"$M/voce.txt"
			else
				echo "voce=prima" >"$M/voce.txt"
			fi
			log "voce di avvio «$lab» ($num) aggiunta"
		else
			log "voce di avvio non aggiunta: si sceglie il disco dal menu di avvio del PC"
		fi
```

(Il formato di `efibootmgr -v` cambia un po' tra le versioni, `File(\EFI\…)` oppure solo il percorso: per questo si
cerca solo `HD(n,GPT,identificativo,`. `voce.txt` serve alla guida per scegliere il testo giusto, § 6.2; va cancellato insieme a `intel.txt` quando si
rifà il caricatore o si importa una copia.) Test da aggiornare: `tests/test_hmlanathema.py`,
`test_resume_points_in_script` controlla la stringa esatta `efibootmgr -c -d "$DEV" -p 1 -L "macOS 27 (Anathema)"`: va
cambiata nelle nuove (`-c -b "$num"`, `-o`, `-n`, e che il blocco resti dopo `!= usb ]`). Conviene aggiungere un test
con un `efibootmgr` finto nel `PATH` (tre casi: nessun altro sistema; Windows su un altro disco; voce nostra vecchia da
togliere).

Nota: la prova automatica non può verificare cosa fa il firmware vero (alcune schede cancellano le voci che non hanno
fatto loro o ignorano BootOrder, come raccolto nel loro `tools/m27/fwsim/`). Se la voce sparisce, il disco resta
avviabile dal menu di avvio del firmware: la guida lo dice già.

### 3.2 Settori da 4096 byte: oggi non li controlliamo

Il nostro disco è fatto per settori da 512 byte (GPT al byte 512, ESP al byte 20480, `mcopy -i "$DEV@@20480"`). Su un
disco con settori logici da 4096 byte (alcuni NVMe e dischi esterni «4Kn») il firmware cerca la GPT al byte 4096 e non
trova niente: il disco non si avvia, dopo aver cancellato tutto. Né `install_targets` né `scrivi` lo controllano.

**Proposta, `hmlanathema.py`, `install_targets`** (dopo il controllo della dimensione):

```python
        sector = hs.read(f"/sys/block/{name}/queue/logical_block_size").strip()
        ...
        elif sector not in ("", "512"):
            why = L(f"ha settori da {sector} byte: nessun PC si avvierebbe da qui (il disco di macOS 27 è fatto per "
                    "settori da 512 byte)",
                    f"it has {sector}-byte sectors: no PC would start from it (the macOS 27 disk is made for "
                    "512-byte sectors)")
```

**E in `costruisci-in-alpine.sh`, `scrivi`**, prima di `qemu-img convert` (per chi lo lancia a mano):

```sh
	ss=$(blockdev --getss "$DEV")
	[ "$ss" = 512 ] || { echo "$DEV ha settori da $ss byte: il disco di macOS 27 è fatto per settori da 512 byte e non si avvierebbe"; exit 2; }
```

Test: in `tests/test_hmlanathema.py` un disco finto con `logical_block_size` 4096 deve avere `ok=False` e il motivo.
La «chiavetta completa» (`tools/chiavetta-completa.sh`) non cambia: è un'immagine per balenaEtcher, e su una chiavetta
da 4096 byte non partirebbe neanche la live.

### 3.3 Più sistemi installati

- **Sullo stesso disco: no**, e va bene così per ora: il passo cancella tutto il disco e lo dice (due conferme per un
  disco interno). Mettere macOS 27 accanto a Windows sullo stesso disco vorrebbe dire scrivere a mano la GPT, l'APFS
  e la ESP, e allora servirebbe anche il loro menu di avvio: non lo proponiamo.
- **Su dischi diversi: in parte.** Gli altri dischi non vengono toccati, ma la voce in testa all'ordine ruba l'avvio
  (§ 3.1). Con la proposta del § 3.1 Windows resta predefinito.
- **Due dischi scritti con la stessa copia** («Installa su un altro disco»): sono copie esatte (stessi identificativi
  della GPT e dello stesso contenitore APFS, perché `qemu-img convert` copia l'immagine così com'è). Il caricatore di
  Anathema, già nella 0.1.0, **si ferma prima di macOS** se trova la copia esatta di un disco collegata
  (`crates/anathema-xboot/src/main.rs`, `check_copies`: schermata con l'elenco, si va avanti premendo C, o con
  `anxtwin=1`). Anche l'installatore 0.1.1 avvisa per i dischi con lo stesso identificativo (`90888a21`). Oggi la
  guida non lo dice. Testo proposto nel § 6.2.
- **Dischi parte di un RAID** (Intel RST, mdadm, RAIDXpert2): loro non li offrono mai (`572ed5d2`, `6ddcfcd0`). Da noi,
  con RST acceso Linux non vede i dischi (e la guida dice già di mettere AHCI); un membro di mdadm sì. Proposta
  piccola in `install_targets`: escludere un disco o una partizione con `fstype` `linux_raid_member`,
  `isw_raid_member`, `ddf_raid_member` o `promise_fasttrack_raid_member`, con il motivo «fa parte di un RAID» / «it is
  part of a RAID».

### 3.4 La rete che va e torna

Per noi conta solo durante la costruzione (download da Apple) e durante «Usa la mia copia» da un indirizzo. Oggi:
`tenta` fa 3 tentativi aspettando 60 e 120 secondi, e `curl` ha `--retry 5 --retry-delay 10 -C -`: in tutto circa
4-5 minuti, poi la guida dice «Il download della tua copia non è riuscito». Loro aspettano fino a 10 minuti senza
risposta. Proposta (piccola, facoltativa): in `tenta` di `costruisci-in-alpine.sh` 5 tentativi (60, 120, 180, 240 s,
circa 10 minuti) e, nella guida, finché nel registro c'è «tentativo N non riuscito» come ultima riga, mostrare
«Connessione persa: riprovo da solo. / Connection lost: I keep trying by myself.» invece del solo registro.

### 3.5 Batteria

La costruzione dura ore e la scrittura del disco circa mezz'ora; loro avvisano se il portatile va a batteria. La guida
ha già `hs.on_battery()` (in `hmlsys.py`, usata dai requisiti iniziali) ma `AnathemaScreen` non la usa. Testo nel
§ 6.4.

## 4. Se un giorno spostiamo `ANATHEMA_REV` alla 0.1.2

Cosa serve (lo fanno F e B, qui solo l'elenco):

1. `ANATHEMA_REV = "a8b20fb2cb1f9572a496cf862b880d8f15d509fd"` in `hmlanathema.py` e nei tre workflow
   (`anathema-prova.yml`, `anathema-guarda.yml`, `anathema-avvio-usb.yml`).
2. `patches/a8b20fb/` con le stesse `03-install-libera-spazio.patch` e `04-aot-senza-cryptex-app.patch` di
   `patches/8083935/` (lo script le cerca per le prime 7 cifre).
3. `m27src-a8b20fb.Cargo.lock` = copia di `m27src-8083935.Cargo.lock`: il `Cargo.lock` di m27src nel loro codice non è
   cambiato tra le due versioni (e il nostro differisce da quello ufficiale come prima). Il `Cargo.lock` principale
   cambia solo nel numero di versione di `anathema-flash`, che non compiliamo.
4. **La copia personale va rifatta**, oppure accettata a mano: `copy_kind` riconosce i file
   `anathema-…-<7 cifre>.tar.zst.aes` solo con le cifre di `ANATHEMA_REV`, quindi la copia `8083935` (run
   `51178794578`) non comparirebbe più. Per inciso: il file `.zip` scaricato da GitHub invece è accettato qualunque sia
   la versione dentro (`_COPY_ZIP` non ha la versione), cosa da sapere già oggi.
   Il sistema installato della 0.1.0 e quello della 0.1.2 differiscono solo per lo sfondo dei nuovi account, il
   salvaschermo e `anathema-bootfix` (§ 2.5); kext e collezione sono uguali. Quindi in teoria basterebbe rifare il solo
   caricatore (passo 70) sulla copia vecchia, ma è una scorciatoia non provata: meglio una copia nuova.
5. Testi della guida da adeguare: § 6.5 (salvaschermo) e, se si vuole, il file `boot.log` da mandare (§ 6.2).

Quello che **non** arriva con la 0.1.2 perché è solo nell'installatore grafico: menu di avvio, disposizione di
tastiera italiana in macOS, salvaschermo spento alla finestra di login.

Facoltativo, se si vuole la tastiera italiana in macOS anche da noi: la funzione è in `root-apply`, non in
`m27-apply`. Si potrebbe aggiungere `--keyboard` a `m27-apply` con una patch nostra, oppure scrivere dopo il passo 81
`Library/Preferences/com.apple.HIToolbox.plist` nel volume (`AppleCurrentKeyboardLayoutInputSourceID` =
`com.apple.keylayout.Italian-Pro`, numero 223, come in `keyboards.tsv`). La password che generiamo è di sole lettere e
cifre (`gen_credentials.py`), quindi oggi con la tastiera U.S. di macOS si digita lo stesso, a parte Y/Z e QWERTZ: per
il Latitude (tastiera italiana) va bene così. Non lo propongo per ora.

## 5. Prova delle patch (`git apply --check`)

Export di ogni versione con `git archive` in una cartella temporanea, nessuna modifica a `patches/`:

| patch | `8083935` | `791efbf` (0.1.1) | `a8b20fb` (0.1.2) | `d7a1104` (main) |
| --- | --- | --- | --- | --- |
| `patches/8083935/03-install-libera-spazio.patch` | si applica | si applica | si applica | si applica |
| `patches/8083935/04-aot-senza-cryptex-app.patch` | si applica | si applica | si applica | **no** (`40-aot-portable.sh:38`) |
| `tools/ricerca-igpu/anathema-media-x86.patch` | si applica | si applica | si applica | si applica |

Sulla 0.1.2 si applicano anche tutte e tre una dopo l'altra. Sul loro `main` la 04 non serve più: l'hanno risolta loro
(`78fb52d7` «step 40 skips the App cryptex targets when step 05 did not extract it», poi `763a7b71` che estrae la
cryptex App anche su Linux). Per B, se si va direttamente a `main`.

## 6. Testi proposti per la guida (per la sessione C)

I testi stanno nel punto in cui si usano, con `L("italiano", "inglese")` (`hmli18n.py`): non c'è un catalogo a parte.

### 6.1 `guide.py`, `AnathemaScreen._ask_write`, conferma per un disco interno

Oggi: «…nel menu di avvio comparirà «macOS 27 (Anathema)».» Aggiungere, quando nel computer c'è un altro disco con
Windows o Linux (si sa da `hana.install_targets()`: un altro disco con `windows` o con partizioni):

- IT: «Gli altri dischi non vengono toccati. Windows resta il sistema che parte da solo: macOS 27 parte una volta al
  prossimo riavvio, poi lo scegli dal menu di avvio del PC.»
- EN: «The other disks are not touched. Windows stays the system that starts by itself: macOS 27 starts once at the
  next restart, then you pick it from the PC's boot menu.»

E sempre, se c'è già un disco scritto con la stessa copia (si può ricordare in `state` il disco dell'ultima scrittura):

- IT: «Questo disco sarà una copia esatta di quello che hai già scritto. Non tenerli collegati insieme: il caricatore
  di Anathema, se trova due copie uguali, si ferma prima di macOS e chiede di premere C.»
- EN: «This disk will be an exact copy of the one you already wrote. Do not keep them connected together: if
  Anathema's loader finds two identical copies, it stops before macOS and asks you to press C.»

### 6.2 `guide.py`, `AnathemaScreen._draw`, stato «written»

Il testo di oggi («Riavvia e, con Secure Boot disattivato, scegli nel menu di avvio la voce «macOS 27 (Anathema)»…»)
diventa, a seconda di `voce.txt` (§ 3.1):

- voce in testa (nessun altro sistema) — IT: «Riavvia con Secure Boot disattivato: parte macOS 27. Se non parte, apri
  il menu di avvio all'accensione ({tasto}) e scegli «macOS 27 (Anathema)».»
  EN: «Restart with Secure Boot off: macOS 27 starts. If it does not, open the boot menu as the PC starts ({key}) and
  pick «macOS 27 (Anathema)».»
- voce in fondo (c'è un altro sistema) — IT: «Riavvia con Secure Boot disattivato: macOS 27 parte questa volta. Dalla
  volta dopo il PC avvia di nuovo l'altro sistema; per macOS 27 apri il menu di avvio all'accensione ({tasto}) e
  scegli «macOS 27 (Anathema)».»
  EN: «Restart with Secure Boot off: macOS 27 starts this time. From the next time the PC starts the other system
  again; for macOS 27 open the boot menu as the PC starts ({key}) and pick «macOS 27 (Anathema)».»
- disco USB (nessuna voce) — come oggi: «…la voce UEFI del disco USB».

`{tasto}`: dalla marca in `/sys/class/dmi/id/sys_vendor`, come il loro `boot_menu_key`: Dell, Lenovo, Acer, Gigabyte
«F12»; HP «Esc, poi F9» / «Esc, then F9»; ASUS «F8 (Esc sui portatili)» / «F8 (Esc on laptops)»; MSI, ASRock
«F11»; Intel (NUC) «F10»; altrimenti «F12, F11, F8 o Esc» / «F12, F11, F8 or Esc» come nelle altre pagine della guida.

Riga in più, sempre:

- IT: «Se dopo un aggiornamento o un reset del BIOS il PC avvia il sistema sbagliato, sceglilo dal menu di avvio: il
  BIOS può aver dimenticato le voci.»
- EN: «If after a BIOS update or reset the PC starts the wrong system, pick it from the boot menu: the BIOS may have
  forgotten the entries.»

Per il rapporto (solo se si passa alla 0.1.2, dove il caricatore scrive lì anche i propri panic):

- IT: «Se si ferma, dal disco di macOS 27 servono i file della cartella anathema nella partizione EFI (boot.log e
  gli altri .log): li legge il rapporto.»
- EN: «If it stops, the files in the anathema folder of the EFI partition of the macOS 27 disk are needed (boot.log
  and the other .log files): the report reads them.»
  (Da verificare con C se il rapporto per Anathema li raccoglie già; se no, è un'aggiunta a `hwprobe/anathema.py`.)

### 6.3 Tastiera e mouse USB sui portatili (anche nello stato «written» e «built»)

Con `igpu.is_laptop()` (in `hwprobe/igpu.py`) vero:

- IT: «Sui portatili tieni pronti una tastiera e un mouse USB: in macOS 27 la tastiera PS/2 non ha driver, e il
  touchpad e lo schermo touch collegati con I2C funzionano solo con driver che questa costruzione non aggiunge ancora.»
- EN: «On laptops keep a USB keyboard and mouse ready: in macOS 27 the PS/2 keyboard has no driver, and the touchpad
  and touchscreen connected over I2C only work with drivers this build does not add yet.»

Per il Dell Latitude 5285 (o qualunque PC dove la tastiera interna è già USB: si vede con `lsusb`/`/proc/bus/input`),
dal § 3.8 dello STATO (E5: tastiera della cover USB funziona in QEMU; touchpad I2C solo con `M27_LAPTOP=1`, che oggi
non passiamo):

- IT: «Su questo PC la tastiera della cover è USB e dovrebbe funzionare; il touchpad e lo schermo touch no: collega un
  mouse USB.»
- EN: «On this PC the cover keyboard is USB and should work; the touchpad and the touchscreen will not: plug in a USB
  mouse.»

Il Latitude ha una sola USB-A: con tastiera, mouse e adattatore di rete serve un hub (lo STATO § 4 ricorda già lo
scambio sulla stessa presa). Si può aggiungere: «Le porte sono poche: usa un hub USB alimentato.» / «There are few
ports: use a powered USB hub.»

### 6.4 Batteria, in `AnathemaScreen` prima di «Avvia la costruzione» e di «Installa su un disco»

Con `hs.on_battery()` → `laptop` vero e `ac` falso:

- IT: «Il portatile va a batteria: collega l'alimentatore. La costruzione dura ore e la scrittura del disco circa
  mezz'ora; se la batteria finisce si riparte dal passo interrotto, ma il disco scritto a metà non si avvia.»
- EN: «The laptop is running on its battery: plug in the power adapter. The build takes hours and writing the disk
  about half an hour; if the battery runs out it resumes from the interrupted step, but a half-written disk does not
  start.»

### 6.5 Salvaschermo (solo dopo il passaggio alla 0.1.2)

Accanto a utente e password (`_login_lines`):

- IT: «Dopo qualche minuto senza toccare niente compare il salvaschermo: muovi il mouse e scrivi di nuovo la password.»
- EN: «After a few minutes without touching anything the screen saver appears: move the mouse and type the password
  again.»

### 6.6 `docs/limitazioni.md` (e `docs/limitations.md`), «Limiti della costruzione di Anathema sul disco fisso»

Il punto «Il disco USB contiene il sistema già installato… non c'è l'installazione sul disco interno» non è più vero
(da `prossima-versione` si scrive anche su SSD e dischi interni). Proposta:

- IT: «**macOS 27 si scrive su un disco intero**, USB o interno, che viene cancellato: non si installa accanto a
  Windows sullo stesso disco. Su un disco interno la live aggiunge la voce «macOS 27 (Anathema)» al menu di avvio del
  PC; se c'è un altro sistema su un altro disco resta lui quello predefinito. Dischi con settori da 4096 byte non si
  possono usare.»
- EN: «**macOS 27 is written to a whole disk**, USB or internal, which is erased: it is not installed beside Windows on
  the same disk. On an internal disk the live adds the «macOS 27 (Anathema)» entry to the PC's boot menu; if another
  system is on another disk it stays the default. Disks with 4096-byte sectors cannot be used.»

## 7. Da provare sul PC vero (comandi da far lanciare dalla shell di root della live, F9)

Prima di scrivere il disco e dopo, per vedere cosa fa il firmware con le voci:

    efibootmgr -v
    lsblk -o NAME,SIZE,TRAN,PARTUUID,FSTYPE,LABEL
    cat /sys/block/*/queue/logical_block_size

Dopo il primo riavvio in macOS 27 e il ritorno nella live: di nuovo `efibootmgr -v` (la voce c'è ancora? è dove
l'abbiamo messa? BootNext è stato cancellato?). Sul Latitude interessa anche se il BIOS Dell tiene le voci fatte da
Linux (alcuni BIOS le tolgono; nel loro simulatore ci sono casi così).

Non fatto qui: nessuna run, nessuna prova in macchina virtuale del blocco `efibootmgr` proposto (si potrebbe fare in
QEMU con OVMF e due dischi, il secondo con una ESP e `\EFI\Microsoft\Boot\bootmgfw.efi` finto).
