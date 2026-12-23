# Latitude 5285: Wi-Fi Intel 8265 sotto macOS 27 con Anathema (E1)

Ricerca della sessione E, agente E1, 23/12/2026. Scheda del PC di un amico: Intel Dual Band Wireless-AC 8265
(8086:24FD, famiglia «8000», driver Linux `iwlwifi`/`iwlmvm`, firmware `iwlwifi-8265-36.ucode`), con il Bluetooth
Intel sulla stessa scheda ma come dispositivo USB a parte (quello non è di questo filone).
macOS 27.3 (26C62) avviato con Anathema v0.1.0-beta1 (`9a5310c`), collezione dei driver fatta con il `kcbuild` di
Anathema sul KDK 26C60.

**Esito in una riga: «da provare sul PC» (strada: itlwm 2.3.0 nella collezione con la rete di Anathema, `M27_NET=1`), a patto che Anathema pubblichi i dispositivi dietro le root port PCIe (§ 6, rischio 3).**
itlwm si collega senza simboli mancanti e con le vtable uguali a quelle di macOS 27; AirportItlwm invece no (non
supportabile in macOS 27). Run: `51275144282` (collegamento + avvio), `51276226436` e `51277423931` (collegamento,
confronto delle vtable corretto); l'avvio in QEMU con itlwm (job avvio della `51275144282`) è riuscito: nessun panic,
rete e schermo come senza itlwm (§ 4).

## 1. Cosa esiste

| Progetto | Versione | Licenza | Cosa fa | Richiede | Per la 8265 sotto macOS 27 |
| --- | --- | --- | --- | --- | --- |
| **itlwm** (OpenIntelWireless) | 2.3.0, release del 9/6/2024 (ultima; nel ramo c'è solo il cambio di numero a 2.4.0, `53c51c2`, stesso mese). Progetto fermo da allora | GPL-2.0; firmware Intel con la sua licenza (ridistribuibile in binario, file `iwlwifi-firmware-license` nel repository) | Driver Wi-Fi Intel (porting di iwm/iwx/iwn di OpenBSD) che macOS vede come **scheda Ethernet** (`IOEthernetController`). La rete si sceglie con l'app HeliPort oppure scrivendola in `WiFiConfig` dentro `Info.plist` | `IONetworkingFamily`, `IOPCIFamily`, kpi. **Niente Lilu, niente OpenCore, niente ACPI**; serve un interrupt MSI | **Sì, la strada giusta** (§ 2-3) |
| **AirportItlwm** (stesso repository) | 2.3.0, una build per versione di macOS (Big Sur … Sonoma 14.4; per Sequoia/Tahoe non c'è una build ufficiale) | GPL-2.0 | Stesso driver, ma si presenta come scheda AirPort vera (`IO80211Family`, menu Wi-Fi di macOS) | `IO80211Family`, `IOSkywalkFamily`, `corecapture` della versione di macOS per cui è fatta | **No**: 37 simboli mancanti e vtable spostate (§ 2) |
| **HeliPort** (OpenIntelWireless) | 1.5.0 (1/8/2024), 2.0.0-alpha (5/7/2025) | BSD-3-Clause | App della barra dei menu che parla con itlwm (`ItlNetworkUserClient`): cerca e sceglie le reti | itlwm | Da provare (§ 5) |
| **AnathemaWiFi / AnxWiFi80211** (Anathema) | in beta1 | BSD-3-Clause (+ firmware Intel) | I driver Wi-Fi di Anathema: Ethernet finta (AnathemaWiFi) o Wi-Fi vero di macOS (AnxWiFi80211) | `M27_NET=1 M27_WIFI=intel` o `native` | **No per la 8265**: coprono AX200/201/210/211 e 9260/9560/9462/9461. Il loro README: «7000 and 8000 series cards are older than the 9000 and not covered». Vale anche per il ramo principale di Anathema di oggi (441 commit dopo la beta1) |
| **itlwm dentro Anathema** | `tools/m27/kext/thirdparty-net/build.sh` con `NET3P_EXPERIMENTAL=1` (commit `7e328dda`, già nella beta1) | GPL-2.0 | Anathema compila itlwm da sorgente (`53c51c2`) con le intestazioni MacKernelSDK corrette per macOS 27 (`MacKernelSDK-27-slots.patch`: caselle 6 e 7 di `IONetworkController`), toglie le reti d'esempio da `WiFiConfig` | **un Mac con Xcode** (PlistBuddy, plutil, ld64) | Non è su nessuna chiavetta. Il loro database (`anathema-hwdb`, copia in `hwprobe/data/anathema-compat.json`) dice per 8086:24FD: «unsupported … builds and links into a 27.3 collection; untested (QEMU has no Wi-Fi)» |

Cosa dicono gli autori di Anathema sul Wi-Fi (documenti, non issue: le issue di GitHub da qui non si leggono):
`docs/hardware.md` («Intel includes the AX200/201/101/203/210/211 and Wireless-AC 9260/9560/9462/9461 families»),
`tools/m27/drivers/WIFI.md` (la 8265 è nella tabella dei chip, «8000 / 7000», ma il piano era AX200, poi AX210, poi
«9000/8000/7000 (older DMA boot)»; per ora solo la 9000 è arrivata), `docs/handoff/drivers.md` (Wi-Fi provato solo in
QEMU). Nessuna scheda vera ha mai fatto girare i loro driver.

**In macOS 27 (KDK 26C60)** ci sono: `IO80211Family` 1200.13.1 (quella nuova su Skywalk), `IOSkywalkFamily` 1.0,
`corecapture` 1.0.4, `IONetworkingFamily` 3.4, `IOPCIFamily` 2.9, i driver Broadcom dei Mac T2 (`AppleBCMWLAN*`, solo
per i chip saldati sui Mac) e `IOBluetoothFamily` 9.0.0. **Non c'è `IO80211FamilyLegacy`** (quella che serve alle build
vecchie di AirportItlwm) né alcun driver Wi-Fi per schede da PC.

**Come pubblica le reti Anathema.** Le sue schede di rete (AnathemaEM, AnathemaWiFi, ecc.) sono kext classici su
`IONetworkingFamily` (`IOEthernetController`); il passo 70 con `M27_NET=1` mette nella collezione `IONetworkingFamily`
con la correzione dell'entitlement (`gen_kext_overrides.py`) e i kext di rete di Apple. È già provato con la e1000e
finta (run `50678615649`, `50954368452`: DHCP, DNS, connessioni). itlwm usa la stessa strada, quindi non servono
Skywalk né airportd.

## 2. Collegamento nella collezione di macOS 27 (kcbuild di Anathema)

Strumenti (in questa cartella): `kc-con-itlwm.sh` (come `kc-con-amd.sh`: collezione di Anathema + rete di `M27_NET=1`
+ il kext di terze parti), `kcbuild-tutti.py` (copia di quello di A6, elenco UNRESOLVED intero), `conflitti.py`
(bundle id, classi doppie, chi prende lo stesso numero PCI, contando anche i kext di Anathema dai sorgenti),
`vt-confronto.py` (vtable del kext contro quelle delle classi di Apple in macOS 27, casella per casella). Workflow
`prova-latitude-e1.yml`, `prova=collega`. I kext di terze parti si scaricano nella run dalla release ufficiale con
sha256 fissato (§ 7); nessun file di Apple salvato.

| Gruppo | Collezione | Fine in memoria (area dei registri a 0x6000000) | Simboli aperti | Esito |
| --- | --- | --- | --- | --- |
| base (Anathema + rete di Apple) | 12,1 MB | 0x2C12040 | solo i 3 soliti di AppleMobileFileIntegrity | collegato |
| **+ itlwm 2.3.0** | 27,1 MB (itlwm 15,1 MB: quasi tutto firmware compresso di tutte le schede) | 0x3B26040 (margine 36 MB) | **nessuno in itlwm**; 10 caselle `_RESERVED` riempite dal genitore da kcbuild | **collegato** |
| + AirportItlwm 2.3.0 (Sonoma 14.4) con IO80211Family, IOSkywalkFamily, corecapture | 30,7 MB | 0x3EB6040 | **37 in AirportItlwm** (`IO80211Controller::apple80211_ioctl_get/set`, `IO80211InfraInterface::setLinkState`, `IOSkywalkNetworkInterface::getBSDName`, ecc.: metodi che in 27 hanno cambiato firma o non ci sono più) | collegato con simboli aperti → kcbuild li manda a una funzione che restituisce 0 |

**Vtable (run `51277423931`).** kcbuild collega per nome e riempie solo le caselle `_RESERVED`: se Apple avesse
aggiunto o spostato metodi virtuali, un kext del 2024 chiamerebbe il metodo sbagliato.
- **itlwm: tutte uguali.** `itlwm` contro `IOEthernetController` di 27: 394 caselle su 394, 29 sue, 11 riserve
  riempite; `ItlNetworkUserClient` contro `IOUserClient`: 300 su 300; le classi interne contro `OSObject` (35) e le
  `MetaClass` contro `OSMetaClass` (26): uguali. Una sola casella «ereditata vecchia» (la 126,
  `IORegistryEntry::init(IORegistryEntry*, plane)` dove 27 ha `IOService::init`): serve solo ai servizi creati
  dall'albero dei dispositivi, itlwm non la usa. Concorda con la patch di Anathema per MacKernelSDK: in 27
  `IONetworkController` ha riempito solo le caselle 6 e 7, che kcbuild sistema da solo.
- **AirportItlwm: incompatibile.** `IO80211Controller` ha 465 caselle in 27 e 59 caselle del kext puntano a metodi
  diversi da quelli di 27 (dalla 396 in poi sono tutte spostate); `IO80211InfraInterface` 184 caselle diverse. Con i 37
  simboli mancanti, farebbe panic appena parte. **Non supportabile**: servirebbe riscriverlo contro la
  `IO80211Family` di 27, il lavoro che Anathema ha fatto per AnxWiFi80211 (camera pulita, tabelle in `abi/`).

**Conflitti (itlwm):** bundle id `com.zxystd.itlwm` non usato da nessuno; nessuna classe definita due volte (contro il
kernel, i kext di 27 e i sorgenti dei kext di Anathema). 8086:24FD lo prende **solo itlwm**. Attenzione: la personalità
di itlwm prende **tutte le periferiche Intel** (`IOPCIPrimaryMatch 0x00008086&0x0000ffff`, punteggio 2000) e poi
scarta in `probe()` quelle che non conosce. Su 8086:15D7 (la I219 di molti portatili) o sulle 9000 (8086:9DF0) passa
prima di AnathemaEM e AnathemaWiFi (punteggio 1000): per la I219 rinuncia e la lascia ad AnathemaEM; per una 9560
**la prenderebbe lui** (itlwm conosce anche la 9000), quindi itlwm e `M27_WIFI` non vanno messi insieme sullo stesso PC.
Sul Latitude non c'è Ethernet né una 9000, quindi nessun conflitto.

**Lilu:** non serve (itlwm non lo usa): bene, perché E6 ha visto che Lilu sotto Anathema blocca l'avvio. **ACPI:** non
serve; nessuna tabella del PC da cambiare. **`M27_NET=1` è obbligatorio:** senza, nella collezione non c'è
`IONetworkingFamily` (lo conferma E3) e itlwm non si collega. Non c'è nemmeno la scappatoia DriverKit: i dext non
partono sotto Anathema (E3).

## 3. Requisiti a tempo di esecuzione (letti dal codice di itlwm)

- `probe()`: riconosce la scheda (`iwm_match`), abilita MSI o MSI-X nello spazio PCI; **senza capacità MSI rinuncia**.
  Poi cerca tra le sorgenti di interrupt una di tipo `kIOInterruptTypePCIMessaged` (non chiama `configureInterrupts`):
  è il comportamento normale di `IOPCIFamily` di Apple, quello che usano anche AnathemaEM (MSI) e AnathemaWiFi.
- Firmware: dentro il kext (compresso con zlib), per la 8265 `iwm-8265-36` (quello del pacchetto OpenBSD, 2.436.632
  byte, sha256 `d7d84c9b…77e5f` nel sorgente di v2.3.0). Non serve scaricare niente sul PC.
- Reti: `WiFiConfig` nella personalità (in chiaro: nella release ci sono 4 reti d'esempio degli autori, da togliere
  come fa Anathema) oppure HeliPort. Anche con `WiFiConfig` la password sta in chiaro nella chiavetta (stesso problema
  di `anxwifi_psk` di Anathema): meglio HeliPort, o una rete di prova.
- Argomenti di avvio di itlwm: `-novht`, `-noht40` (solo velocità), nient'altro di obbligatorio.

## 4. Prova in QEMU

QEMU non ha una scheda Wi-Fi Intel (Anathema usa modelli suoi, non pubblici e solo per AX200/AX210/9260). Quindi la
prova dice solo che itlwm **non rompe l'avvio né la rete**: macOS 27 (copia `50842167900`) con `M27_NET=1`
(AnathemaEM) e itlwm nella collezione, scheda e1000e finta (8086:10D3: itlwm, che prova tutte le periferiche Intel,
deve lasciarla ad AnathemaEM), schermo misurato in numeri, traffico contato. Script `chiavetta-itlwm.sh` (copia
adattata di `chiavetta-amd.sh`), workflow `prova-latitude-e1.yml`, `prova=avvio`.

**Risultato (run `51275144282`, job avvio, 20 minuti, macchina GitHub con EPYC simulato): riuscita.**

| Cosa | Esito |
| --- | --- |
| Collezione (chiavetta vera del passo 70 con `M27_NET=1`) | 27,2 MB, fine 0x3B32040 (area dei registri accesa); `IONetworkingFamily`, `com.zxystd.itlwm` (15,1 MB), `net.summyt.anathema.em`; simboli aperti: solo i 3 soliti di AppleMobileFileIntegrity |
| itlwm caricato | sì: nella seriale `itlwm: iwm_match devId=0x29C0`, `0x2918`, `0x10D3`, `0x2922`, `0x2930` (ponte, LPC, e1000e, SATA, SMBus di QEMU) e `itlwm: free`: `probe()` gira su ogni periferica Intel, le scarta tutte e si libera, come deve |
| Rete | la e1000e la prende AnathemaEM («82574L … MSI», «link up, 1000 Mbit/s»), `en0`; traffico: 2650 pacchetti, DHCP 2/2, 78 DNS, 50 connessioni TCP (47 sulla 443) |
| Schermo | 100% dal 4° minuto, cambiato 19 volte (come le prove di controllo di A7) |
| Errori | nessun panic, nessun kext rifiutato; si chiude solo `mds` (problema noto della copia) |

Cioè: **itlwm nella collezione non rompe né l'avvio né la rete di Anathema.** Non dice nulla sulla scheda vera (in QEMU
non c'è), ma toglie il rischio maggiore per la prova sul PC.

## 5. Interfaccia utente: HeliPort e chiavette USB

- **HeliPort** è un'app x86_64 (Swift/AppKit, minimo macOS 10.13): su macOS 27 di Anathema i
  programmi x86_64 girano direttamente (la cache condivisa x86_64 c'è), non serve m27aot (quello serve ai programmi di
  Apple che esistono solo per arm64e). Parla con itlwm per IOKit (`ItlNetworkUserClient`, nessun entitlement). Non
  provata: in QEMU itlwm non parte (nessuna scheda) e senza itlwm HeliPort dice solo «nessun dispositivo». Si scarica
  dalla release (`HeliPort.dmg` 1.5.0, sha256 `49cbe7ab…eec8`; 2.0.0-alpha `751e0982…75db`). Senza HeliPort resta
  `WiFiConfig`.
- **macOS vedrà una seconda «Ethernet»**, non il Wi-Fi: niente menu Wi-Fi, ma Impostazioni › Rete e il resto funzionano
  come con una scheda di rete.
- **Chiavetta Wi-Fi USB:** non è un'alternativa. In macOS 27 non c'è nessun driver per chiavette Wi-Fi USB (né di
  Apple né in Anathema; quelli della comunità per chiavette Realtek erano pensati per macOS vecchi, con la
  vecchia `IO80211Family` e un'app loro). Le alternative senza driver: **adattatore USB-C → Ethernet** (CDC-ECM/NCM o ASIX,
  coperti dalla rete di Anathema; è già il consiglio di § 4 per il Latitude) o un **router da viaggio** che prende il
  Wi-Fi e lo dà via cavo a quell'adattatore.

## 6. Rischi e piano per il PC vero

**Rischi.**
1. itlwm 2.3.0 non è mai stato fatto girare su macOS 27 da nessuno (nemmeno Anathema: «untested»). Il collegamento e
   le vtable sono a posto, ma il percorso dei pacchetti di `IONetworkingFamily` (mbuf, coda di uscita) è quello dei
   driver Ethernet, che in 27 funziona solo con la correzione dell'entitlement già usata per AnathemaEM.
2. Interrupt: se Anathema non desse una sorgente MSI alla scheda, itlwm rinuncia (`can't find MSI interrupt
   controller`): **niente panic**, solo niente Wi-Fi.
3. **Rischio principale: la porta PCIe.** Sul Latitude la 8265 sta dietro una root port del chipset, non sul bus 0. Con
   Anathema beta1 in QEMU un dispositivo dietro `pcie-root-port` non viene pubblicato: AnathemaPCIRoot pubblica solo
   il bus 0 (sessione A, § 3.3b, run `51248515765`). Se vale anche sul PC vero, itlwm non parte nemmeno: niente
   panic, ma niente Wi-Fi, e lo stesso vale per qualunque altro driver della scheda. Lo stanno verificando A14
   (sessione A) ed E8. Nella prova QEMU di questo filone la e1000e stava sul bus 0 (`addr=03.0` su `pcie.0`), quindi
   questo caso non l'ha coperto. Se il problema si conferma, la strada Wi-Fi dipende prima dalla correzione in
   Anathema e poi da itlwm.
4. itlwm si aggancia a tutte le periferiche Intel (vedi § 2): `probe()` è innocua, ma se un giorno sul PC ci fosse una
   9000 o una I219 bisogna sapere chi la prende.
5. Password in chiaro se si usa `WiFiConfig`.
6. Sul Dell, nel BIOS: «Wireless Device Enable» con WLAN acceso; se c'è «Wireless Radio Control / Control WLAN radio»
   attivo, il BIOS spegne il Wi-Fi quando c'è un cavo di rete (anche l'adattatore USB-C): per la prova va lasciato
   spento. Da controllare, non da cambiare alla cieca. Nessun aggiornamento del BIOS serve per questo.

**Piano (nessuna modifica alla live adesso).**
1. Dal PC vero, con la live 1.10 in modalità assistita (sola lettura), serve: l'indirizzo PCI della 8265 e del suo
   ponte (`lspci -tv`, `lspci -vvv -s <indirizzo>`: capacità MSI e MSI-X, sottosistema Dell), lo stato di `rfkill list`
   e le voci Wi-Fi del BIOS. `hwprobe` raccoglie già numero PCI, sottosistema, indirizzo e lo spazio PCI grezzo (lì ci
   sono anche le capacità MSI); **non raccoglie lo stato di rfkill**: proposta (non fatta) di aggiungere
   `/sys/class/rfkill/*/{type,soft,hard}` al rapporto.
2. Chiavetta di prova con `M27_NET=1` + itlwm (come `chiavetta-itlwm.sh`), con `WiFiConfig` vuoto e una rete di prova
   (un hotspot del telefono con una password usa-e-getta) scritta in `WiFiConfig` solo sulla chiavetta personale.
   Avvio con la seriale/registro di Anathema: cercare `itlwm`, `iwm`, `No MSI`, `can't find MSI`, `firmware`.
3. Se l'interfaccia nasce: DHCP e una pagina web; poi HeliPort 1.5.0 per scegliere la rete senza password nella chiavetta.
4. Se va, proposta per la live (sessione E/B): un'opzione «Wi-Fi Intel (itlwm)» nel passo 70 accanto a «Driver Intel»
   e «rete», con itlwm scaricato dalla release con sha256 fisso, `WiFiConfig` svuotato come fa Anathema, licenze
   (GPL-2.0 e firmware Intel) accanto alla chiavetta. Solo per le schede che `M27_WIFI` non copre (7260, 7265, 8260,
   8265, 3160, 3168): per le 9000 e le AX meglio i driver di Anathema.
5. Strada più pulita a lungo termine: chiedere agli autori di Anathema la 8000 nel loro backend (`src/iwl/gen1`, che
   già fa la 9000 con lo stesso trasporto PCIe «gen1»; per la 8000 cambiano firmware API 36, lettura della NVM e coda
   RX unica) o un `M27_WIFI=itlwm` ufficiale. Così si avrebbe anche il menu Wi-Fi vero (AnxWiFi80211).

## 7. Fonti, sha256 e licenze

| File | Fonte | sha256 | Licenza |
| --- | --- | --- | --- |
| `itlwm_v2.3.0_stable.kext.zip` | github.com/OpenIntelWireless/itlwm/releases/download/v2.3.0/ | `31ed2e5b4bca92645bfab0a397a1f50212c72a04ea15591c061fe74233e4f82b` | GPL-2.0 + licenza firmware Intel |
| `AirportItlwm_v2.3.0_stable_Sonoma14.4.kext.zip` (solo per il confronto) | idem | `7ef12a8037eb9bc795828c348f4fa0728b8ade57aa0984b037816ef91c2d5119` | idem |
| `AirportItlwm_v2.3.0_stable_Sonoma14.0.kext.zip` (non usato) | idem | `d795fc5844e9126f4327c4be5ceae9297ebf8a0977377a28c4a24346643609bb` | idem |
| `HeliPort.dmg` 1.5.0 | github.com/OpenIntelWireless/HeliPort/releases/download/v1.5.0/ | `49cbe7abea742a3c662a836f14c05b79b3e6e6577c897b57101f5bd0a086eec8` | BSD-3-Clause |
| `HeliPort.dmg` 2.0.0-alpha | …/releases/download/v2.0.0-alpha/ | `751e09824c3bd0662287c42d9dd3568bed9f3e7cff920e3a47b5ef67a82975db` | BSD-3-Clause |
| `iwlwifi-8265-36.ucode` (solo per un eventuale driver di Anathema; itlwm ha il suo) | linux-firmware 20261124, gitlab.com/kernel-firmware/linux-firmware (git.kernel.org è bloccato da qui) | `1336afcd028ed094d1fe33893c84c273bb5711be52970040344a75a12f276d56` | `LICENCE.iwlwifi_firmware`: ridistribuibile in binario, senza modifiche |
| `ibt-12-16.sfi` / `.ddc` (Bluetooth della 8265, per il filone Bluetooth) | idem, `intel/` | `75b8b8cc10abd616a96066bce9ce62be80ebc293d6a4e9a0a11c3ecc5d3ca373` / `3ca252ad20e8f76d6d906536bf9e5abe6654c657183584a48e90a0dcf40ac4d5` | `LICENCE.ibt_firmware` |

Nessun blob nel repository: tutto si scarica nella run con controllo sha256. Nessun file di Apple pubblicato.
