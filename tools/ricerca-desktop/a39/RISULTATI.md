# A39: chiavetta completa nuova per il PC di un amico (ASUS PRIME Z270-P, HD 530, RTL8111, ALC887)

Ramo `chiavetta/amico-z270`, partito da `guida/metal-intel` (`6616ffe`, la base della chiavetta completa di D).
`guida/metal-intel`, `prossima-versione` e `ANATHEMA_REV` (0.1.0, `8083935`) non sono stati toccati.

## Il PC (dal rapporto della live)

ASUS PRIME Z270-P (chipset serie 200), i5-6600 (4 core, 4 thread), HD 530 8086:1912, controller audio 8086:a2f0 con
codec Realtek ALC887-VD e codec HDMI Intel, Ethernet Realtek RTL8111/8168 10ec:8168, niente Wi-Fi, SSD SATA da 120 GB,
40 GB di RAM, UEFI con Secure Boot e CFG Lock spenti. La tabella video del BIOS pubblico ha le uscite HDMI su C e D
(`hdmi_outputs` = `CD`): la guida la legge dal PC e passa `HML_HDMI` come prima (non cambiato).

## Cosa è cambiato

- **Pezzi presi da altri rami, non i rami interi.**
  - Da `prova/h3`: IOAudioHDA corretto dietro `HML_AUDIO` (`chiavetta-intel.sh`, `ioaudiohda-compila.sh`, le due
    patch), il codec Realtek finto e il codec HDMI finto del simulatore, l'audio nelle prove. Il Wi-Fi itlwm di
    `guida/wifi-itlwm`, su cui `prova/h3` si basa, è rimasto fuori.
  - Da `prova/h5`: solo la correzione dei separatori delle prese del codec finto.
  - Da `prova/a34`: niente file, solo la proposta (gli interruttori scelti dagli ID PCI).
  - Da `prova/h7` (H, su richiesta del proprietario): i processori (`HML_CPUS`, pulsante «Processori»), unito in avanti.
- **Rete scelta da sola.** `hwprobe/igpu.py` `ethernet_anathema()` guarda le schede Ethernet cablate. Le liste
  `ETHERNET_RE` ed `ETHERNET_ALC` sono le `IOPCIMatch` di AnathemaRE e AnathemaALC alla 0.1.0; un test le confronta
  quando il sorgente c'è.
  - Intel di AnathemaEM → `HML_RETE=1` (M27_NET=1);
  - Realtek 10ec:8168/8161/8136/8169/8167/2502/2600 e simili → `HML_RETE=re` (in più M27_NET_RE=1);
  - Killer/Atheros 1969:e091/e0a1/e0b1/1091/1090/10a1/10a0 → `HML_RETE=alc` (in più M27_NET_ALC=1);
  - con più schede vince la Intel.
  - `chiavetta-intel.sh` e `costruisci-in-alpine.sh intel` accettano 0, 1, re e alc.
- **Audio scelto da solo.** `hwprobe/audio.py` `m27_audio()`: se sul controller HDA Intel del chipset c'è un codec
  analogico (non HDMI/DP), allora `HML_AUDIO=ioaudiohda`. IOAudioHDA prende il controller per classe (`IOPCIClassMatch
  0x0403`), quindi anche l'a2f0 senza aggiunte; nella prova parte su `pci8086,a2f0`.
- **Nomi del corredo con rete e audio**, per esempio `skl_59120000_CD_intera_retere_audio-ioaudiohda.img.zst`: la
  chiavetta non confonde un caricatore Realtek con audio con uno senza.
- **Guida, schermata «Driver Intel».** La rete e l'audio trovati vanno con i driver, senza domande in più. Le scelte
  sono al massimo quattro:
  - «Aggiungi i driver grafici Intel con Metal, la rete e l'audio (prova)»;
  - «Aggiungi i driver grafici Intel, la rete e l'audio, senza Metal»;
  - «Solo i driver grafici Intel, senza altro (se qualcosa non va)»;
  - «Nessun driver: installa macOS 27 senza».

  Nella nota compaiono «Rete: ho trovato la scheda Ethernet Realtek (10ec:8168) e la aggiungo da sola. Collega il cavo
  di rete.» e «Audio: ho trovato Realtek ALC887 e lo aggiungo da solo, per le prese della scheda madre e l'HDMI del
  monitor.». Tutti i testi hanno anche la versione inglese. Sulla chiavetta completa la schermata si apre da sola solo
  se il caricatore di questa combinazione è già sulla chiavetta.
- **Corredo.** `HML_CORREDO_PIU` (input `corredo_piu` di `chiavetta-completa.yml`) aggiunge caricatori per
  combinazioni precise. Di base:
  - `skl|59120000|BCD||re|ioaudiohda`: per quando la tabella video non si legge;
  - `skl|59120000|CD||re|`: per quando il codec non si legge;
  - `skl|59120000|CD||re|ioaudiohda`: il PC di un amico.

  I 22 caricatori di prima restano, anche quello «solo grafica» con HDMI su C e D.
- **Collaudo senza rete di `chiavetta-completa.yml`.**
  - Prima di tutto chiede a `hmlanathema.intel_ready()` della guida se ogni caricatore in più è pronto.
  - Poi lo prende con `costruisci-in-alpine.sh intel` senza Internet e senza licenze, e controlla `rete=` e `audio=`
    in `intel.txt`.
  - Scrive sul disco finto l'ultimo caricatore, quello del PC di un amico, con Metal.
- **Simulatore.** In `prova-igpu-macos.yml` ci sono tre input nuovi:
  - `rete=realtek|killer`: usa il QEMU di Anthem con la finta grafica, `tools/ricerca-desktop/a39/Dockerfile`, con
    `rtl8168` e `ar8171` dietro una porta PCIe;
  - `chipset=a2f0`: `intel-hda,device-id=0xa2f0`;
  - `uscita_hdmi=CD`.

## Test

`python3 -m pytest tests`: **637 passati, 17 saltati** (con i processori di H). I test nuovi sono:

- `test_hwprobe_audio_m27.py`: Z270 con ALC887 e HDMI, solo HDMI, nessun codec, scheda AMD in più;
- `test_hwprobe_igpu.py`: Realtek, Killer, Intel, nessuna rete, Wi-Fi e I225 ignorati, liste uguali ad Anathema;
- `test_hmlanathema.py`:
  - piano della guida con Realtek, Killer, Intel e nessuna rete, ognuno con e senza codec analogico;
  - variabili passate allo script;
  - nomi del corredo;
  - fase `intel` che prende il caricatore del PC di un amico senza licenze;
  - fase `corredo` con `HML_CORREDO_PIU`;
- `test_guide.py`: le quattro scelte esatte, «solo grafica» senza rete né audio, la riga «Sono pronti …, la rete
  Ethernet e l'audio».

## Prova nel simulatore

Run `51959175799` (`prova-igpu-macos`, macchina AMD, copia `51178794578`, Anathema 0.1.0). Impostazioni: `modello=skl`,
monitor sulla presa C, `uscita_hdmi=CD`, `rete=realtek`, `chipset=a2f0`, `audio=ioaudiohda-realtek` con
`codec_analogico=alc887`, `metal=live`, `strada=live`. La chiavetta è stata fatta con `costruisci-in-alpine.sh intel`,
come la guida, con `HML_RETE=re HML_AUDIO=ioaudiohda HML_METAL=1`. Durata: 30 minuti. **Riuscita.**

- Caricatore:
  - IOAudioHDA compilato dal sorgente con le due correzioni;
  - «rete Ethernet Realtek accesa (M27_NET=1 M27_NET_RE=1)»;
  - `intel.txt` con `rete=re`, `metal=1` e `audio=ioaudiohda`.
- Schermo: «IMMAGINE: uscita C, HDMI, pipe A» a 1920x1080.
- Rete:
  - «AnathemaRE: RTL8168H/8111H (10ec:8168), PCIe, MSI» e «link up, 1000 Mbit/s full duplex»;
  - indirizzo dato dal DHCP;
  - 80 domande DNS con risposta e 52 connessioni TCP aperte dal Mac (48 sulla porta 443);
  - più tardi una riga «watchdog timeout» con «link down». Dal registro del lavoro non si vede se il collegamento è poi
    tornato su: da guardare sul PC vero.
- Audio:
  - «IOAudioHDA: starting on pci8086,a2f0 [8086:a2f0]», `GCAP=0x4401`, codec #0 0x10ec0887;
  - tono di 1000 Hz alla presa verde, 0x14 del codec Realtek finto (primo tono intero, 2,8 s senza buchi);
  - tono anche sull'HDMI dell'uscita C (picco 15998; buchi del simulatore come in H3).
- Metal: WindowServer con Metal, 13 429 command buffer mandati e finiti, 0 errori. **Nessun panic.**

Run `51963718487` di H (ramo `prova/h7` `9db35e0`, cioè questo ramo dopo l'unione): stessa prova con 4 processori,
**riuscita**. Risultati:

- 4 processori attivi;
- AnathemaRE con DHCP su en0;
- IOAudioHDA su a2f0, con tono su Line Out e HDMI;
- CompositorMetal fino a 2030 s (26 116 command buffer, 0 errori);
- nessun panic e nessun «IPI timeout».

## Chiavetta costruita

Run `51969047884` di `chiavetta-completa`, dal ramo a `9db35e0` (con i processori di H). Impostazioni: copia
`51178794578`, ISO di `build-iso` `51967712373` dallo stesso commit (test passati), `driver_intel` e `corredo_piu` di
base. **Riuscita in 69 minuti.**

- **Corredo: 25 caricatori** (i 22 di prima più i 3 in più) e i pezzi Metal.
  - `skl_59120000_CD_intera_retere_audio-ioaudiohda.img.zst` pesa 12 652 887 byte: 126 KB più di quello con la sola
    rete Realtek, cioè IOAudioHDA nella collezione.
  - `skl_59120000_CD_intera_retere.img.zst` pesa 12 527 033 byte: 9 KB più di `rete1`, cioè AnathemaRE.
- **Collaudo senza rete.**
  - Per tutti e tre i caricatori in più la guida (`hmlanathema.intel_ready`) dice «caricatore pronto senza Internet».
  - La chiavetta sceglie il driver, scrive macOS 27 con Metal su un disco finto e toglie fix40: «collaudo riuscito».
  - **Errore del workflow, trovato dopo e corretto sul ramo:** il ciclo che prende ogni caricatore in più con la fase
    `intel` non è partito. `sudo` toglie le variabili d'ambiente, quindi `-e PIU` (e `-e AUDIO`, che viene da H3)
    arrivava vuoto. Ora si passano con il valore. La fase `intel` che prende quel caricatore dal corredo senza licenze
    è provata solo dai test (`test_friend_loader_comes_from_the_stick_without_internet`). Il contenuto della chiavetta
    non cambia, per questo non è stata rifatta.
- **Immagine**: 29 782 MiB (`hackmate-live-macos27.img`). **Artifact `PERSONALE-cifrato-chiavetta-completa`**: 7z
  cifrato con `CHIAVE_PERSONALE`, 12,8 GB (12 828 529 588 byte), sha256 dell'archivio `12751fd5…d799`; scade il
  26/03/2027. Processori: 1 di base; il pulsante «Processori» c'è.

## Cosa resta incerto sul PC vero

- AnathemaRE con una RTL8111 vera: è stata provata solo con il modello di QEMU. Resta da capire anche il
  «watchdog timeout».
- IOAudioHDA con un ALC887 vero: il rischio è basso (bit PLL, coefficiente 0x0a bit 10), e non tocca i coefficienti
  Realtek.
- Metal sulla HD 530 vera: mai provato. Se lo schermo resta nero, si rifà senza Metal.
- Su quale delle due prese della scheda madre (C o D) va il monitor: tutte e due sono dichiarate HDMI.
- Se la live non legge il codec, la guida mette la rete senza audio (anche quel caricatore è sulla chiavetta). Se non
  legge la tabella video, usa BCD con rete e audio.
