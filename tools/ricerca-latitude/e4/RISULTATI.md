# E4: audio del Dell Latitude 5285 sotto macOS 27 con Anathema

Ricerca della sessione E (agente E4), 23/12/2026. Anathema beta1 `9a5310c`, macOS 27.3 (26C62), KDK 26C60, copia personale
`50842167900`. Il PC è «il PC di un amico»: i dati veri del suo codec non li abbiamo ancora (vedi «Cosa serve dal PC vero»).

**Esito in una riga: «funziona con AnathemaHDA (`M27_HDA=1`)» in QEMU, e anche con IOAudioHDA 2.0.0; sul Latitude «da
provare sul PC».** Run: `51276122977` (AnathemaHDA: suono all'uscita di QEMU), `51279079500` (IOAudioHDA senza IOAudioFamily
fra le radici: non parte, errore della prova), `51286573879` (IOAudioHDA corretto: suono), più `51275105002` (fallita per un
errore di scrittura in `terzi.sh`, prima di scaricare qualsiasi cosa da Apple).

La strada è il driver audio di Anathema (`AnathemaHDA`, `M27_HDA=1`), senza Lilu, senza AppleALC e senza layout-id; la riserva
è IOAudioHDA (che sa fare anche l'HDMI Intel). AppleALC non può funzionare: in macOS 27 (e già in Tahoe 26) non c'è AppleHDA
da modificare, e Lilu sotto Anathema non parte.

## 1. Il codec: «ALC3253» è un ALC225, non un ALC255

Dell dà ai codec Realtek nomi suoi. La tabella di Linux (`sound/hda/codecs/realtek/realtek.c`, `alc_codec_rename_pci_table`,
sottosistema 0x1028) dice:

| Nome Dell | Codec Realtek | ID |
| --- | --- | --- |
| ALC3234 | ALC255 | 0x10ec0255 |
| ALC3246 | ALC256 | 0x10ec0256 |
| ALC3204 | ALC236 | 0x10ec0236 |
| **ALC3253** | **ALC225** | **0x10ec0225** |
| ALC3254 | ALC295 | 0x10ec0295 |

Quindi il Latitude 5285, se il nome «ALC3253» è giusto, ha un **ALC225** (0x10ec0225), non un ALC255. Va confermato con il
rapporto della live (il codec lo legge già, vedi § 6). Il controller audio del chipset Kaby Lake-U è Sunrise Point-LP
(8086:9d71, presunto: da confermare con il rapporto); sullo stesso collegamento HDA c'è anche il codec HDMI/DP della HD 620
(Intel Kaby Lake HDMI, di solito 8086:280b, all'indirizzo 2).

Cosa fa Linux per gli ALC225 dei Dell (da `alc269.c` e `realtek.c`, solo come informazione):
- all'inizio, `alc_fill_eapd_coef`: coefficiente 0x67 (bit 12-15 a 3), coefficiente 0x36 (bit 13 a 0), **coefficiente 0x10 bit
  9 a 0** (l'accensione dell'amplificatore, EAPD, torna al comando del pin);
- per i Dell con microfono digitale interno sul pin 0x12 (configurazioni 0xb7a60130/0xb7a60150) e altoparlanti su 0x14 o
  0x1b: `ALC225_FIXUP_DELL1_MIC_NO_PRESENCE` (coefficiente 0x36 = 0x57d7, «disabilita il passaggio diretto del FRONT 14h»,
  poi il microfono della presa combinata cuffie/microfono sul pin 0x19, che il BIOS non dichiara).

Questo vuol dire due cose: il microfono interno dei Dell con ALC225 è **sul codec** (pin 0x12, digitale), non su un DSP; e il
microfono della presa combinata, senza correzione, non si vede.

## 2. Cosa esiste

| Progetto | Versione | Licenza | Cosa fa | Cosa richiede | In macOS 27 / Anathema |
| --- | --- | --- | --- | --- | --- |
| **AnathemaHDA** (Anathema, `tools/m27/kext/AnathemaHDA`) | beta1 `9a5310c` | BSD-2 (azalia di OpenBSD) + codice di Anathema | driver HDA completo: controller (CORB/RIRB, stream, MSI) e codec (azalia: legge i widget e le configurazioni dei pin, sceglie da sé DAC e ADC), motori IOAudio | IOAudioFamily di macOS 27 (c'è, x86_64, nel KDK 26C60), corretta per l'entitlement come le altre famiglie; nessun Lilu, nessun layout | si costruisce dentro la chiavetta con `M27_HDA=1`; provato da Anathema in QEMU (suono che arriva al WAV di QEMU, primo avvio del motore lentissimo) e con un modello ALC1220; **mai su un PC vero** |
| **IOAudioHDA** (chris1111) | 2.0.0 | GPL-3.0 (+ IOAudioFamily open source di Apple, APSL) | driver HDA con la sua copia di IOAudioFamily, «innestata» sotto quella di macOS all'avvio; anche HDMI/DP Intel da Haswell in poi | niente Lilu, niente AppleHDA; dichiara macOS 11-27; pensato per OpenCore/Clover | da provare: si collega? si innesta? (run sotto) |
| **VoodooHDA** (CloverHackyColor) | Release368 (3.6.8) | BSD-2 | driver HDA da FreeBSD snd_hda, analogico e HDMI | IOAudioFamily, IOGraphicsFamily; personalità solo per **nome ACPI `HDAS`** (più una per l'HDMI AMD) | si collega? (run sotto); in QEMU il dispositivo non si chiama HDAS |
| **AppleALC** (acidanthera) | 1.9.8 | BSD-3 | plug-in di Lilu che **modifica AppleHDA** (codec, layout, piattaforme) | Lilu, **AppleHDA + IOHDAFamily**, layout-id (device-properties EFI o `alcid=`) | **inutile**: AppleHDA non c'è in macOS 27 (nemmeno nel KDK di Tahoe 25G342, dice Anathema; IOAudioHDA e `hmlaudio.py` dicono che Tahoe 26 l'ha tolto) |
| **Lilu** (acidanthera) | 1.7.2 | BSD-3 | base dei plug-in (patch in memoria di kext e programmi) | kernel fino a Tahoe (Darwin 25): con 27 serve `-lilubetaall` | vedi § 4 |
| **AppleHDA** (Apple) | — | Apple | il driver audio dei Mac Intel | — | **non c'è** in macOS 27 (KDK 26C60): vedi run sotto |

Layout di AppleALC per l'ALC225/ALC3253 (solo per completezza, servirebbero con Tahoe su un sistema con AppleHDA): 28 (Dell
Inspiron 7579), 30 (Dell Inspiron 17-7779; nel registro delle modifiche anche «cuffie dopo la sospensione sul Latitude 7390
2-in-1»), 33, 90 (Dell Inspiron 13-5379). Per l'ALC255 (se il codec fosse quello): 3, 11, 12, 13, 15-18, 20-23, 27-31, 37,
66, 69, 71, 80, 82, 86, 89, 96, 99, 100, 255.

## 3. Collegamento nella collezione dei driver di macOS 27 (kcbuild di Anathema)

Run `51276122977` (`prova-latitude-e4`, `kc-audio.sh`): kcbuild di Anathema beta1 così com'è (`kcbuild-tutti.py`, elenco
UNRESOLVED intero), KDK 26C60, radici di Anathema (`tools/kc-roots.txt`) più `IOAudioFamily`, un gruppo per driver. La run
`51279079500` ripete le stesse prove con lo stesso esito.

**Kext audio di Apple nel KDK di macOS 27.3:** `IOAudioFamily` 800.1 (x86_64, senza personalità: è la famiglia),
`IOAudio2Family` 1.0, `AppleUSBAudio` 910.2 (audio USB, già usato da Anathema con `M27_AUDIO=1`), `AudioAUUC`, e poi solo
pezzi dei Mac Apple Silicon (`AppleEmbeddedAudio` con i suoi amplificatori, `AOPAudio`, `IOPAudio*`, `AudioDMAController_T*`,
`AppleARMIISAudio`, ...). **AppleHDA, AppleHDAController, IOHDAFamily: nessuno.** AppleALC non ha niente su cui lavorare (la
sua personalità `ALCUserClientProvider` cerca un `IOHDACodecDevice`, che solo IOHDAFamily crea).

| Gruppo | kcbuild | Simboli non risolti in più (base: i 3 di AMFI, come sempre) | Note |
| --- | --- | --- | --- |
| AnathemaHDA (`M27_HDA=1`, dentro il passo 70 della chiavetta) | riuscito, 80 KB | **0** | con `IOAudioFamily` corretta per l'entitlement (`gen_kext_overrides.py`) |
| IOAudioHDA 2.0.0 | riuscito, 288 KB | **0** | non chiede IOAudioFamily (ne porta una sua copia con i nomi cambiati) |
| VoodooHDA Release368 (3.6.8) | riuscito, 256 KB | **0** | chiede IOAudioFamily 1.1fc9 (in 27: 800.1, compatibile da 1.0) e IOGraphicsFamily |
| Lilu 1.7.2 da solo | riuscito, 160 KB | 2: `IOService::_RESERVEDIOService0()` e `_RESERVEDIOService1()` | caselle riservate della vtable di IOService che il kernel di 27 ha già usato con altri nomi: solo caselle di vtable, kcbuild le manda alla sua funzione che restituisce 0 (come i simboli AMD di § 3.3b) |
| Lilu + AppleALC 1.9.8 | **fermo**: «plist larger than the reserved 0x80000 bytes» | — | l'Info.plist di AppleALC è di 439 KB e non sta nello spazio che kcbuild riserva all'elenco dei kext; inutile comunque senza AppleHDA |

Nota sulla tabella delle librerie stampata dalla run: dove dice «MANCA» per `com.apple.kpi.*` (e per `IOGraphicsFamily`) è un
limite del mio elenco (gli pseudo-kext del kernel stanno dentro `System.kext`), non del collegamento: kcbuild li ha trovati,
come mostrano i gruppi riusciti senza simboli in più.


## 4. Lilu sotto Anathema (conclusione di E4)

- **Per l'audio Lilu non serve**: l'unico suo plug-in audio, AppleALC, non ha AppleHDA da modificare. AnathemaHDA e IOAudioHDA
  non lo usano.
- Come si caricherebbe: sotto Anathema non c'è OpenCore. Un kext entra nella collezione dei driver costruita da kcbuild (passo
  70) ed è collegato in anticipo come quelli di Apple (`OSBundleRequired Root`: parte presto, quando si pubblica IOResources
  con IOBSD, la sua personalità). Quindi «chi lo carica» è il kernel stesso, dalla collezione di avvio: non serve iniettarlo.
- Ostacoli letti nel codice di Lilu 1.7.2: (1) il kernel di macOS 27 è più nuovo di Tahoe (il massimo che conosce), quindi
  senza `-lilubetaall` si spegne da solo; (2) per trovare i simboli del kernel Lilu cerca all'indietro, dalla funzione `IOLog`,
  un'intestazione Mach-O di tipo `MH_FILESET` (allora usa i simboli in memoria), altrimenti legge `/System/Library/Kernels/kernel`
  dal disco. Il caricatore di Anathema costruisce davvero una piccola intestazione `MH_FILESET`
  (`crates/anathema-xboot/src/macho.rs`), ma se dentro ci sono i simboli che Lilu cerca non si sa senza provarlo; il file
  del kernel sul disco della copia di 27 non è quello che gira (gira `xkernel` della chiavetta). (3) Le patch ai kext le
  fa quando un kext si carica o, per quelli già nella collezione, subito: funziona solo se trova i simboli.
- **Prova di avvio di E6** (run `51275288117`, `prova-latitude-e6`): Lilu 1.7.2 + VirtualSMC si collegano, ma all'avvio Lilu
  gira in tondo con «failed to obtain model information, retrying» (il caricatore di Anathema non mette `board-id` nel device
  tree), e anche con `board-id` non troverebbe i simboli (kcbuild toglie le tabelle dei simboli e la collezione non è un
  fileset vero). Conferma quello che si leggeva nel codice: **sotto Anathema Lilu non funziona**, quindi niente AppleALC.
  La strada «correggere i kext di Apple a file prima di kcbuild» (layout e pin scritti nel kext) per l'audio non c'è
  nemmeno: AppleHDA in macOS 27 non esiste. Non ho rifatto la prova di Lilu (l'opzione `lilu` del workflow resta, non usata).

## 5. Prova in QEMU (copia personale di macOS 27, scheda audio di QEMU)

QEMU ha solo un codec HDA generico (`hda-duplex`, 1af4:0022), non un Realtek: la prova dice se controller, driver, IOAudioFamily,
Core Audio e i programmi funzionano insieme sotto Anathema, **non** se il codec del Latitude è gestito bene (quello lo dice il
dump del codec, § 6). Avvio come `prova-amd-avvio`: QEMU di Alpine 3.25, EPYC simulato, VGA standard, 8 GB, 25 minuti,
`-audiodev wav` + `-device intel-hda` (8086:2668) + `-device hda-duplex`. Un servizio di launchd scrive sulla console;
l'uscita audio di QEMU (file WAV) si riduce a numeri e si cancella.

**Run `51276122977`, `driver=anathemahda` (M27_HDA=1): funziona.**
- Collezione: `IOAudioFamily` 800.1 e `net.summyt.anathema.hda` caricati (kextstat), nessun simbolo aperto in più.
- Driver: `AnathemaHDA: controller 8086:2668 ... codec 0: unknown (1af40022)`, `output pin 03 (line) <- dac 02`,
  `input pin 05 (line-in): Line In`, `ready: 1 line outs, 0 headphones, 1 inputs`. Nel registro di IOKit:
  `AnathemaHDADevice` con due `AnathemaHDAEngine` («Built-in Output» e «Line In»), stream e controlli.
- Core Audio: `coreaudiod`, `AudioComponentRegistrar`, `DriverHelper`, poi `audiomxd` partiti. `system_profiler
  SPAudioDataType`: **«Built-in Output», Manufacturer Anathema, 2 canali, 48000 Hz, uscita predefinita e uscita di sistema**,
  sorgente «Line Out»; «Line In» ingresso predefinito.
- **afplay** del tono di 1000 Hz (3 s, 48 kHz, 16 bit): esce 0 in 11 s la prima volta (Anathema, nelle sue prove, aveva visto
  quasi due minuti di attesa), tre volte su tre. Driver: `Line Out starts: 48000 Hz, 16 bits, 2 channels`, `stops after 20 turns
  of the buffer, 0 FIFO or descriptor errors`.
- **Uscita di QEMU: il tono c'è.** WAV di 13,1 s (44,1 kHz, QEMU ricampiona), 9 secondi con suono (3 volte 3 s), picco 11670
  (scritto: 16000, cioè circa -2,7 dB: il volume di sistema), **1000 Hz** nei secondi pieni; i valori più bassi (242, 420-810
  Hz) sono nei secondi che contengono un pezzo di silenzio (il conteggio degli attraversamenti dello zero li abbassa).
- Nessun panic; gli unici crash sono di `mds` («Expected boot data disk to be non-null»), già noti in tutte le prove.

**Run `51279079500`, `driver=ioaudiohda` (IOAudioHDA 2.0.0, senza IOAudioFamily fra le radici): non va, per colpa della
prova.** IOAudioHDA si carica e prende il controller (`IOAudioHDAController` nel registro di IOKit), poi scrive «waiting for macOS
IOAudioFamily» per tutti i 25 minuti: non chiede IOAudioFamily nelle sue librerie, la aspetta in memoria e prova a farla caricare
(«load request ... 0xdc008011», rifiutata: sotto Anathema si carica solo ciò che è nella collezione). Core Audio non vede nessun
dispositivo, `afplay` esce con «AudioQueueStart failed (-66680)», il WAV di QEMU è vuoto. Nessun panic. Corretto
`chiavetta-e4.sh` (IOAudioFamily anche fra le radici) e rifatta la prova:

**Run `51286573879`, `driver=ioaudiohda` con IOAudioFamily fra le radici: funziona anche questo.**
- Collezione: `IOAudioFamily` 800.1 e `com.chris1111.IOAudioHDA` 2.0.0, nessun simbolo aperto in più.
- `IOAudioHDA: grafted onto macOS IOAudioFamily after 3 s` (il suo «innesto» sulle classi di IOAudioFamily riesce anche in una
  collezione fatta da kcbuild), poi codec 1af40022 letto per intero, `DAC 0x02 -> Pin 0x03` (line out), `Pin 0x05 -> ADC 0x04`,
  motori di uscita e di ingresso a 48 kHz, 16 bit, buffer di 32768 campioni; `audio engines active (output + input)`.
- `system_profiler`: **«Line Out», Manufacturer chris1111, 2 canali, 48000 Hz, uscita predefinita**; «Line In» ingresso.
- `afplay` del tono: esce 0 in 9 s, tre volte su tre. **Uscita di QEMU: il tono c'è**, 17,1 s di WAV, 12 secondi con suono,
  picco 16000 (= il tono scritto: volume pieno, nessuna perdita), 1000 Hz nei secondi pieni.
- Nessun panic; solo i crash noti di `mds`.

### Confronto in QEMU

| Driver | Si collega | Parte | Core Audio | Suono all'uscita di QEMU | Note |
| --- | --- | --- | --- | --- | --- |
| AnathemaHDA (`M27_HDA=1`) | sì, 0 simboli in più | sì | «Built-in Output» predefinita | sì, 1000 Hz, picco -2,7 dB | già dentro Anathema, nessun file da scaricare; non fa HDMI; poche correzioni per codec |
| IOAudioHDA 2.0.0 | sì, 0 simboli in più (con IOAudioFamily fra le radici) | sì | «Line Out» predefinita | sì, 1000 Hz, picco pieno | di terze parti (GPL-3.0); fa anche HDMI/DP Intel; più correzioni per codec (lista di prove su ALC269, ALC283, ALC1220...) |
| VoodooHDA 3.6.8 | sì, 0 simboli in più | non provato | — | — | si aggancia solo a un dispositivo che si chiami `HDAS` in ACPI: in QEMU no; sul Latitude dipende dalla DSDT (i nomi ACPI li pubblica AnathemaACPIPlatform) |
| AppleALC + Lilu | no (Info.plist troppo grande per kcbuild) | — | — | — | inutile: niente AppleHDA in macOS 27; Lilu non parte sotto Anathema (E6) |




## 6. Cosa serve dal PC vero

La sonda della live (`rootfs-overlay/usr/local/lib/hackmate-live/hwprobe/audio.py`) **raccoglie già**: tutti i codec di tutte
le schede (ID numerico del codec, sottosistema, revisione, nome che dà Linux, controller con i suoi ID e il driver Linux
caricato, se è audio del monitor). Basta quindi il **rapporto hwprobe** del Latitude: dice se è davvero 0x10ec0225 e se il
controller è 8086:9d71 di classe 0403 (HDA) e non 0401 (con il DSP acceso il controller cambia classe e nessuno dei driver
sopra lo prende: AnathemaHDA e IOAudioHDA cercano la classe 0403).

**Non raccoglie** il contenuto intero del codec (widget, collegamenti, configurazioni dei pin), che serve per sapere in anticipo
cosa farà AnathemaHDA. Proposta (non fatta): in `hwprobe`, salvare nella cartella del rapporto una copia di ogni
`/proc/asound/card*/codec#*` (testo, una decina di KB; non contiene dati personali) come `audio/cardN-codecM.txt`, e la riga di
`lspci -nnk -s 00:1f.3`. Fino ad allora, dal portatile, nella shell di root della live (F9):

```
cat /proc/asound/card*/codec#*  > /media/.../HackMate-Live-Rapporto/codec.txt
lspci -nnk -s 00:1f.3          >> /media/.../HackMate-Live-Rapporto/codec.txt
```

Con quel file, su qualsiasi Linux e senza macOS, `tools/m27/kext/AnathemaHDA/test/run.sh codec.txt` (di Anathema) stampa
cosa sceglie AnathemaHDA: quale DAC per altoparlanti e cuffie, quale ADC per i microfoni, quali amplificatori. È la prova a
tavolino più utile prima di avviare macOS sul Latitude.

## 7. Rischi

- **L'avvio non dovrebbe rompersi:** in QEMU AnathemaHDA parte con il resto del sistema senza panic e senza ritardi visibili
  (vedi § 5). Sul PC vero il driver tocca solo il controller HDA (classe 0403); se qualcosa va storto il caso peggiore
  atteso è «niente suono» o un blocco del driver audio, non del disco o dello schermo. Non è mai stato eseguito su hardware
  vero (né da Anathema né da noi): **un panic non si può escludere**. Per questo va provato con una chiavetta a parte e la
  vecchia `xkc.bin` tenuta da parte (il disco con macOS 27 non cambia).
- **Altoparlanti muti:** sugli ALC225 Linux mette a zero il bit 9 del coefficiente 0x10 (accensione dell'amplificatore
  comandata dal pin) e cambia i coefficienti 0x67 e 0x36 (§ 1). AnathemaHDA lo fa solo per i codec da scheda madre (ALC898,
  ALC1150, ALC1220...), sul coefficiente 7. Se gli altoparlanti restano muti mentre le cuffie suonano, la causa probabile
  è questa: la correzione è piccola (una riga in `eapdToVerb()`, per 0x10ec0225: coefficiente 0x10 bit 9 a 0), ma va nel
  codice di Anathema (patch per B o proposta agli autori, non fatta qui).
- **Microfoni:** il microfono interno digitale (pin 0x12) azalia lo dovrebbe vedere come «Internal Microphone» se il BIOS lo
  dichiara bene; il microfono della presa combinata no (anche Linux lo deve aggiungere a mano). Inoltre, sotto Anathema,
  **la registrazione nei programmi dà silenzio qualunque sia il driver** (Anathema, `PROGRESS.md`: `tccd` non riesce a
  identificare il programma che chiede il microfono). Il kernel riceve il suono, i programmi no.
- **HDMI/DP:** il codec HDMI della HD 620 sta sullo stesso controller; AnathemaHDA lo salta (prende solo il primo codec
  analogico) e non fa audio HDMI. IOAudioHDA lo farebbe da Haswell in poi, ma vuole che il driver grafico Intel accenda il
  «power well» del display: dipende dal lavoro di D sulla grafica. In QEMU non si può provare (nessun codec HDMI).
- **Sospensione e risveglio:** AnathemaHDA non li gestisce ancora (README di Anathema). Vedi anche E7.
- **Due driver insieme:** AnathemaHDA (punteggio 1000) e IOAudioHDA (10000) cercano la stessa classe PCI: va messo **uno solo**
  nella collezione.
- **DSP:** se il BIOS mette il controller in modalità DSP (classe 0401 invece di 0403) nessun driver lo prende; il rapporto
  della live lo dice (§ 6).

## 8. Piano per il Latitude vero

1. **Rapporto della live** (già previsto per la grafica): conferma codec (0x10ec0225?), sottosistema Dell, controller
   8086:9d71 di classe 0403, driver Linux (snd_hda_intel o un driver DSP).
2. **Dump del codec** (`/proc/asound/card*/codec#*`, comandi in § 6) e prova a tavolino con `AnathemaHDA/test/run.sh`: deve
   uscire un altoparlante (pin 0x14 o 0x1b), le cuffie (0x21) con il loro DAC, il microfono interno (0x12).
3. **Chiavetta con `M27_HDA=1`**: nella live, quando la guida avrà l'opzione (oggi `chiavetta-intel.sh`/`costruisci-in-alpine.sh`
   non la passano; è una variabile del passo 70 di Anathema, basta esportarla), oppure con `prova-latitude-e4` come modello.
   Sul portatile: rimpiazzare solo `\anathema\xkc.bin` (tenere la vecchia), avviare, guardare le righe `AnathemaHDA:` in
   `\anathema\report.txt`/`kernel-prev.log` (codec, pin, DAC scelti) e provare il suono da Impostazioni (altoparlanti, poi
   cuffie infilate e tolte).
4. Se gli altoparlanti sono muti: la correzione del coefficiente 0x10 (§ 7), da proporre a B (patch per versione) o agli autori
   di Anathema, con le righe `AnathemaHDA:` come prova.
5. In alternativa, se AnathemaHDA non va (o per l'audio HDMI, quando la grafica Intel di D funzionerà): IOAudioHDA 2.0.0 nella
   collezione al suo posto, **con `com.apple.iokit.IOAudioFamily` anche fra le radici di kcbuild** e la sua copia corretta per
   l'entitlement (come fa `chiavetta-e4.sh`; senza, IOAudioHDA aspetta per sempre, run `51279079500`). Funziona in QEMU
   (run `51286573879`).
6. AppleALC, Lilu e i layout-id: **non servono e non vanno messi**.

## 9. Fonti (scaricate nelle run, mai nel repository)

| Cosa | Da dove | sha256 | Licenza |
| --- | --- | --- | --- |
| Lilu 1.7.2 | github.com/acidanthera/Lilu, release 1.7.2, `Lilu-1.7.2-RELEASE.zip` | `53967d7dcfaab01023a33df2e969a89522f13d6654a6a56ac4711b62dabf3ab8` | BSD-3-Clause |
| AppleALC 1.9.8 | github.com/acidanthera/AppleALC, release 1.9.8, `AppleALC-1.9.8-RELEASE.zip` | `d4d36cd2da7863cf7cbfcb0892d45c08457f4f4ddd065a073dd010e46bd63bcb` | BSD-3-Clause |
| IOAudioHDA 2.0.0 | github.com/chris1111/IOAudioHDA, release v2.0.0, `IOAudioHDA-2.0.0.zip` | `8b131a9c53f44f063df39ca77e2dd34bb199a40d3241b40b8627eea9a309647c` | GPL-3.0 (+ IOAudioFamily di Apple, APSL) |
| VoodooHDA 3.6.8 | github.com/CloverHackyColor/VoodooHDA, release Release368, `VoodooHDA.kext-368.zip` | `9aaa01b245f4827b2de5edfdc028700b9bc8823f03bfb1daf280b8571f88adb0` (dichiarato dall'API delle release) | BSD-2-Clause |
| AnathemaHDA | Anathema `9a5310c`, `tools/m27/kext/AnathemaHDA` (si compila nel passo 70) | — (commit fissato) | BSD-2 (azalia di OpenBSD) e licenza di Anathema |

Nessun firmware serve per l'audio HDA. Nessun BIOS da cambiare per l'audio.

## 10. File

- `tools/ricerca-latitude/e4/kc-audio.sh`: collegamento dei driver di terze parti ed elenco dei kext audio del KDK.
- `tools/ricerca-latitude/e4/chiavetta-e4.sh`: copia adattata di `chiavetta-amd.sh` (passo 70 con `M27_HDA=1` o con kext di terze
  parti e IOAudioFamily corretta).
- `tools/ricerca-latitude/e4/servizio-audio.py`: servizio di launchd (kextstat, ioreg, system_profiler, afplay su un tono di 1000 Hz
  nostro), lettura della seriale e del WAV di QEMU.
- `tools/ricerca-latitude/e4/terzi.sh`: scaricamento con sha256 dei kext di terze parti.
- `tools/ricerca-latitude/e4/kcbuild-tutti.py`: copia di quello di A6.
- `.github/workflows/prova-latitude-e4.yml`: input `driver` (anathemahda, ioaudiohda, voodoohda, nessuno), `lilu`, `avvio`, `minuti`.

