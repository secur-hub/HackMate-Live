# H2: audio analogico dei PC fissi Skylake sotto macOS 27 con AnathemaHDA (25/12)

> **Nota del ramo riunito `prova/h5`:** la correzione ora sta in `tools/ricerca-igpu/anathemahda-realtek-fisso.patch` (stesso
> contenuto) e `chiavetta-intel.sh` la mette **di base** con `HML_AUDIO=anathemahda` (`HML_HDA_PATCH=no` per toglierla; se non
> si applica alla versione di Anathema si va avanti senza, con un avviso). Nel workflow `audio=anathemahda`/`anathemahda-patch`
> sono diventati `audio=anathemahda-realtek` (con la correzione), e `codec_analogico` accetta le opzioni del codec finto.

PC di un amico: fisso i5-6600, chipset Skylake serie 100, controller HDA 8086:a170 con due codec: il Realtek analogico
all'indirizzo 0 (modello da scoprire: ALC887/892/897/662/1150/1220 sono i soliti) e quello HDMI della grafica Intel
all'indirizzo 2. Qui solo le prese analogiche (verde, rosa, blu dietro, cuffie e microfono davanti) con AnathemaHDA
(`M27_HDA=1`). Lavoro a tavolino su AnathemaHDA (Anathema, licenza MIT; versioni `v0.1.0-beta1` 9a5310c e `d7a1104`: la
parte che conta è uguale) e su Linux (`sound/hda/codecs/realtek/`, ramo master del 25/12), un codec Realtek finto nel
simulatore, prove con Linux in locale e con macOS 27 sulle macchine di GitHub.

## 0. In breve

- AnathemaHDA prende il controller per classe, apre **il primo codec con uscite analogiche** partendo dall'indirizzo 0 e
  non tocca più gli altri: con il Realtek a 0 e l'HDMI Intel a 2 sceglie il Realtek e lascia stare l'HDMI (né lo usa né si
  blocca su di lui). L'audio via HDMI resta quindi fuori, ed è un solo driver per controller: o AnathemaHDA (analogico) o
  IOAudioHDA (HDMI, strada di A22/A25), non tutti e due.
- Il rischio vero è uno solo e piccolo: **un coefficiente del nodo 0x20 che Linux spegne all'avvio e AnathemaHDA no**. Per
  ALC1150 e ALC1220 AnathemaHDA lo fa già (coefficiente 7, bit 1). Per **ALC892 e ALC897** (coefficiente 7, **bit 5**), ALC662
  della variante 0x30 e ALC891 (coefficiente 4, bit 10) e ALC888-VC/VD no: se il BIOS lascia acceso quel bit, l'EAPD lo
  comanda il coefficiente e il comando del driver sul piedino non conta; dove l'EAPD alimenta davvero qualcosa (un
  amplificatore esterno) la presa resta muta. Sulle uscite di linea dei fissi spesso non c'è amplificatore e non succede
  niente: lo si sa solo sul PC.
- **Correzione pronta**: `anathemahda-realtek-fisso.patch` (in `prova/h5`: `tools/ricerca-igpu/`) mette in `eapdToVerb()` una tabella con anche
  ALC892/897/888/891/662 e i bit del PLL che Linux spegne sempre (ALC883/887/888/889/898: coefficiente 0x0a bit 10;
  ALC662/891/892/897: coefficiente 4 bit 15). Si applica uguale a 9a5310c e d7a1104. Nelle prove: `audio=anathemahda-patch`.
- **macOS 27 nel simulatore** (3 run riuscite, § 4): AnathemaHDA prende l'ALC892/ALC897 finto accanto al codec HDMI,
  Core Audio mostra «Built-in Output» (Line Out o Headphones), microfoni dietro e davanti, Line In, S/PDIF. Con il bit 5
  lasciato acceso l'ALC892 resta **muto** con AnathemaHDA così com'è e **suona** con la patch; con le cuffie davanti infilate
  il suono va alle cuffie.
- **Simulatore**: `tools/simulatore-igpu/hml-hda-realtek.c`, un codec Realtek da fisso finto (sei modelli, ID veri), spento
  se non lo si mette, accanto al codec HDMI finto sullo stesso `hml-hda-a170`. Con Linux 7.3 va tutto come previsto (§ 3).

## 1. Tabella dei codec

Linux = cosa scrive il driver all'avvio oltre alla configurazione normale (`realtek.c`: `alc_fill_eapd_coef`, `alc_fix_pll_init`
in `alc882.c`/`alc662.c`/`alc269.c`, `alc_auto_init_amp`); AnathemaHDA = 9a5310c e d7a1104 (azalia di OpenBSD + `eapdToVerb()`).

| Codec (ID) | Dove si trova | Linux all'avvio | AnathemaHDA | Rischio | Correzione |
| --- | --- | --- | --- | --- | --- |
| ALC887 (10ec0887; «ALC887-VD» se coefficiente 0 = 0x30) | H110/B150 economiche, tre prese | driver alc882: PLL, coefficiente 0x0a bit 10 a 0; EAPD dai piedini; nessun coefficiente dell'EAPD | nome; EAPD dai piedini (azalia); niente coefficienti | basso: niente EAPD da spostare; il PLL è una vecchia correzione di Linux per alcune revisioni (rumore) | patch: PLL come Linux |
| ALC892 (10ec0892) | Z170/H170/B150 di fascia media (sei prese, S/PDIF) | driver alc662: **coefficiente 7 bit 5 a 0** (EAPD ai piedini), PLL coefficiente 4 bit 15 a 0 | nome; EAPD dai piedini; **il bit 5 resta com'è** | medio: muto se il BIOS lascia il bit e la presa ha un amplificatore; A34 non poteva vederlo (il codec di Anthem non lo simula) | **patch**: coefficiente 7 bit 5, PLL |
| ALC897 (10ec0897) | schede più recenti (H310/H410, alcune B150 rifatte), tre o sei prese | come ALC892 (coefficiente 7 bit 5, PLL); molte correzioni per cuffie con microfono dei Lenovo, nessuna per fissi Skylake | nome; bit 5 non toccato | come ALC892 | **patch** |
| ALC662 (10ec0662 rev 0x100300 / 0x100101; rev 2 nel driver alc882) | fissi economici (OEM, Acer/HP/ECS) | PLL coefficiente 4 bit 15; **coefficiente 4 bit 10 a 0 se la variante (coefficiente 0, bit 7:4) è 0x30**; azalia: niente | nome, nodi 0x1c/0x1d esclusi (CD e beep) | basso-medio, solo variante 0x30 | **patch** (con il controllo della variante) |
| ALC1150 (10ec0900) | Z170 di fascia alta (ASUS, Gigabyte, MSI) | coefficiente 7 bit 1 a 0; niente PLL | **coefficiente 7 bit 1 a 0** (`eapdToVerb`) | nessuno noto (A34: provato in QEMU) | già fatto |
| ALC1220 (10ec1220/10ec1168) | Z270/Z370 e alcune Z170 | coefficiente 7 bit 1; correzioni per schede precise (Gigabyte «dual codecs», X570, Clevo, MSI Z270-Gaming): solo nomi delle uscite o coefficienti per schede che non sono Skylake | coefficiente 7 bit 1 | nessuno noto per Skylake | già fatto |
| ALC1200 (10ec0b00) | come ALC1220 | coefficiente 7 bit 1 | coefficiente 7 bit 1 | nessuno | già fatto |
| ALC888 (10ec0888) VC/VD | fissi vecchi | coefficiente 7 bit 5 se coefficiente 0 = 0x20 o 0x30; PLL; per VA/VB coefficiente 7 = 0x2030 | nome | basso | patch (VC/VD e PLL) |
| ALC891 (10ec0867) | rari | coefficiente 4 bit 10; PLL | nessun nome | basso | patch |
| ALC283 (10ec0283) | portatili, tutti-in-uno, mini PC (non sui fissi con scheda ATX) | driver alc269: coefficiente 0x10 bit 9 a 0; tredici coefficienti di base (`alc283_coefs`: alimentazione, rilevamento delle prese, «capless»); cuffie: coefficiente 0x43 = 0x9004 poi 0x9614, 0x46 bit 13:12; presa combinata cuffie+microfono dei Dell | solo il nome | alto per cuffie e presa combinata, ma non è un codec da fisso | fuori da questa patch (servirebbe la logica dei portatili, come per l'ALC225 di G3) |

Altre cose controllate:

- **Prese e configurazioni dei piedini**: azalia usa le configurazioni del BIOS (verbo 0xF1C) come Linux. Linux ha correzioni
  per schede precise che il BIOS dichiara male (ASRock B150M con ALC892: piedini 0x15 e 0x16 dichiarati e inesistenti;
  Gigabyte EP45/Z87X: cuffie davanti senza rilevamento della spina, `ALC889_FIXUP_FRONT_HP_NO_PRESENCE`): AnathemaHDA non le
  ha. Effetto: al massimo un'uscita 5.1 in più che non porta a niente, o cuffie davanti che non tolgono il suono alle casse.
  Il pannello frontale AC'97 (vecchi case) non ha rilevamento: la spina non si vede, le cuffie non si attivano da sole.
- **Cuffie davanti**: AnathemaHDA ha «Headphones» che prende il posto di «Line Out» quando la spina c'è (A34 lo ha visto in
  QEMU). Linux spegne la presa verde con il controllo del piedino; AnathemaHDA silenzia l'amplificatore del piedino.
- **Microfoni**: rosa dietro (0x18) «Microphone (rear)», rosa davanti (0x19) «Microphone (front)», blu (0x1a) «Line In»
  (d7a1104; in 9a5310c «front» viene dalla posizione della presa). Amplificazione fissa di due passi (20 dB sui Realtek).
- **HDMI Intel sullo stesso controller**: AnathemaHDA scrive `codec 0: Realtek ...` e non apre il codec a 2. Il codec HDMI
  resta senza driver: nessuna uscita HDMI in Core Audio.

## 2. La correzione (`anathemahda-realtek-fisso.patch`)

Diff di `tools/m27/kext/AnathemaHDA/AnathemaHDA.cpp` (MIT, come Anathema; provenienza e licenza in testa al file): solo
`eapdToVerb()`, che diventa una tabella {codec, coefficiente, bit, variante}. Stessa sequenza di prima (indice, lettura,
indice di nuovo perché avanza da solo, scrittura del valore senza il bit). Righe nuove nel registro: `coefficient 7 was 0020:
EAPD given back to the pins`, `coefficient 4 was 8400: PLL fix` o `... already clear (...)`. Provata con un finto codec in un
programmino (le sequenze per ALC892, ALC1150, ALC662 variante 0x30, ALC887) e con `git apply --check` su 9a5310c e d7a1104.
Nelle prove la mette `chiavetta-intel.sh` con `HML_HDA_PATCH=FILE` (workflow: `audio=anathemahda-patch`); spenta di base.
Con macOS 27 la patch spegne il bit dell'ALC892 finto e il suono arriva (run `51777040654`, § 4).

## 3. Simulatore: `hml-hda-realtek`

`-device hml-hda-realtek,bus=hda.0,cad=0,audiodev=a1,modello=alc892[,muto-coef7=on][,prese=14:1b][,uscita=0x14][,vendor-id=...]`
(dettagli in `tools/simulatore-igpu/LEGGIMI.md` e in testa al file). Nodi come i codec veri (DAC 0x02-0x05, S/PDIF 0x06, ADC
0x08/0x09, mixer 0x0b-0x0f e 0x22/0x23, piedini 0x14-0x1f, nodo 0x20 dei coefficienti), configurazioni dei piedini tipiche di
una H110/Z170, EAPD su 0x14/0x15/0x1b, spine (`prese=`, anche a macchina accesa), suono della presa scelta all'`audiodev` solo
se tutto il percorso è acceso, righe «SUONO: pin 0x14 ...» o «AUDIO MUTO: motivo». `muto-coef7=on` tiene muta l'uscita finché
il driver non spegne il bit del coefficiente (7 bit 5, 7 bit 1 o 4 bit 10 secondo il modello) e accende l'EAPD.

Con Linux 7.3 (snd_hda_intel, in locale, QEMU 11.1.4 in TCG, sistema di `crea-sistema-prova.sh` con `HML_AUDIO=1`):

| Prova | Linux vede | Coefficiente | Alla presa verde |
| --- | --- | --- | --- |
| alc892 + codec HDMI a 2, `hml-igd,modello=skl,audio=on` | «Codec: Realtek ALC892» e «Intel Kabylake HDMI» sulla stessa «HDA Intel PCH»; PCM 0 analogico, 3/7/8 HDMI | 0x0000 | 1000 Hz intero (3 s, picco 15997); il tono HDMI arriva all'altra uscita |
| alc892, `muto-coef7=on` | ALC892 | 0x0020 → 0x0000 (lo spegne Linux) | 1000 Hz intero |
| alc892, `muto-coef7=on,vendor-id=0x10ec0887` (caso negativo: Linux crede che sia un ALC887 e non tocca il coefficiente) | «ALC887» | resta 0x0020 | **muto** («AUDIO MUTO: coefficiente 0x07 = 0x0020 ...»), come atteso |
| alc1150, alc1220 con `muto-coef7=on` | nome giusto | 0x0002 → 0x0000 | 1000 Hz |
| alc662 (`muto-coef7=on`: coefficiente 4 bit 10, variante 0x30), alc897, alc887 | «ALC662 rev3», «ALC897», «ALC887-VD» | spento da Linux (887: nessuno) | 1000 Hz |
| alc892, cuffie infilate a macchina accesa (`qom-set ... prese 14,1b`) | risposta non richiesta, Linux spegne la verde | | muto alla verde («uscita spenta»), come sul PC vero |

`prova-simulatore-linux.yml` ha ora il passo «Audio analogico» con quattro casi (non lanciato: provato in locale).

## 4. macOS 27 (`prova-igpu-macos.yml`, `audio=anathemahda` / `anathemahda-patch`, `codec_analogico=...`, `modello=skl`)

La chiavetta si fa con `chiavetta-intel.sh` e `HML_AUDIO=anathemahda` (→ `M27_HDA=1`, AnathemaHDA costruito dal sorgente
della versione della prova, 9a5310c), QEMU con `hml-igd,modello=skl,audio=on`, `hml-hda-a170`, `hml-hda-realtek` a 0 (la
presa verde in `linea.wav`) e `hml-hda-hdmi` a 2. Il servizio di A22 (`audio-hdmi.py radice`) suona tre volte il tono di 1000 Hz
con `afplay` sull'uscita predefinita e scrive dispositivi, ioreg di `AnathemaHDADevice` e `system_profiler`. Copia
`51178794578`.

Run (tutte su macchina AMD con EPYC simulato, `minuti=25`, chiavetta da 9a5310c, ~50 minuti l'una):

| Run | Prova | AnathemaHDA (registro del kernel) | Core Audio | Alla presa ascoltata |
| --- | --- | --- | --- | --- |
| `51773673116` | `audio=anathemahda`, `alc892,muto-coef7=on` (bit 5 lasciato acceso «dal BIOS») | `controller 8086:a170 gcap 4401 codecs 0005`, `codec 0: Realtek ALC892`, uscite 0x14/0x16/0x15/0x17 su DAC 02-05, cuffie 0x1b, `ready: 4 line outs, 1 headphones, 3 inputs, S/PDIF`, `Line Out starts: 48000 Hz, 24 bits`, 0 errori; **nessuna riga del coefficiente** | «Built-in Output» (Line Out, predefinita), «Microphone (rear)», «Line In», «Microphone (front)», «S/PDIF Output»; `afplay` finisce senza errori | **muto**: il codec finto riceve il tono (picco 16000) ma «AUDIO MUTO: coefficiente 0x07 = 0x0020, bit 0x0020 ancora acceso» per tutti e tre i toni. È il rischio, visto con AnathemaHDA così com'è |
| `51777002867` (rilanciata da sola: `51777040654`) | `audio=anathemahda-patch`, `alc892,muto-coef7=on` | come sopra più **`coefficient 7 was 0020: EAPD given back to the pins`** e `coefficient 4 is 0000: bit 8000 already clear (PLL fix)` | come sopra | **suono**: «SUONO: pin 0x14 (linea verde dietro) <- mixer 0x0c <- DAC 0x02 ..., volume -15.00 dB», tre toni a 1000 Hz, picco 2845 (= 16000 a -15 dB, il volume di partenza di AnathemaHDA) |
| `51780070842` (rilancio `51780082545`, annullata) | `alc897,prese=14,1b,...`: sbagliata, la virgola spezza le opzioni di QEMU | | | annullata prima di macOS; da allora `prese=14:1b` |
| `51780212794` | `audio=anathemahda`, `alc897,prese=14:1b,uscita=0x1b` (tre prese dietro, cuffie infilate davanti, si ascoltano le cuffie) | `codec 0: Realtek ALC897`, `output pin 1b (hp, 0221401f) <- dac 05`, **`headphones in: the headphones play`**, `ready: 1 line outs, 1 headphones, 3 inputs`, `Headphones starts: 48000 Hz, 24 bits` | «Built-in Output» con **Output Source: Headphones** | **suono** alle cuffie: «SUONO: pin 0x1b (cuffie verde davanti) <- mixer 0x0f <- DAC 0x05», tre toni a 1000 Hz, picco 2845 |

In tutte e tre: il codec HDMI finto all'indirizzo 2 resta com'è (nessun verbo di AnathemaHDA; solo il driver dello schermo
accende l'audio del transcoder A), nessun panic, nessun blocco: AnathemaHDA **salta** il codec HDMI. Nei toni dopo il primo
l'uscita di QEMU ha qualche buco (fino a 0,27 s su 2,7 s) mentre il codec finto conta tutti i campioni ricevuti e
AnathemaHDA dice 0 errori: è il modo in cui il simulatore passa il suono all'uscita `wav` alla ripartenza di un flusso, non il
driver (il primo tono è intero).

## 5. Da leggere sul PC vero

Dalla live (Linux) bastano due comandi:

1. `cat /proc/asound/card*/codec#0 | head -40` e poi tutto il file: «Codec: Realtek ALC...», «Vendor Id», le configurazioni
   dei piedini («Pin Default 0x...») e quali prese hanno «Detect». Con questo si sceglie `modello=` nel simulatore e si prova
   la scelta di AnathemaHDA con `tools/ricerca-anathema-nuovo/g3/prova-codec.sh` (G3).
2. Il coefficiente non si può leggere com'era prima di Linux (lo cambia all'avvio). Se interessa sapere se il codec lo usa:
   `hda-verb /dev/snd/hwC0D0 0x20 SET_COEF_INDEX 7` e `hda-verb /dev/snd/hwC0D0 0x20 GET_PROC_COEF 0` (pacchetto alsa-tools),
   solo come conferma.

Sotto macOS (chiavetta con `M27_HDA=1`):

- `log show --last boot --predicate 'sender == "AnathemaHDA"'` oppure `sudo dmesg | grep AnathemaHDA`: deve dire `controller
  8086:a170 ... codecs 0005` (bit 0 e 2: Realtek e HDMI), `codec 0: Realtek ALC...`, le prese (`output pin 14 ... <- dac 02`),
  `ready: N line outs or speakers, 1 headphones, ...`. Con la patch anche `coefficient 7 was ...` o `already clear`.
- Senza patch, se le casse sulla verde restano mute mentre `afplay` va e Core Audio mostra «Built-in Output» → si rifà la
  chiavetta con la patch (o si chiede agli autori di Anathema la riga nella tabella).
- Le cuffie davanti: infilarle mentre suona; deve passare a «Headphones».
