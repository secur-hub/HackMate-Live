# Audio HDMI/DisplayPort sul PC vero: cosa leggere dalla live Linux (A25)

Seguito di A22 e A25 (STATO-DEI-LAVORI.md § 3.3). Nel simulatore il suono HDMI sotto macOS 27 dipende da tre cose:
il codec HDMI della grafica Intel deve rispondere sul controller audio del chipset, il driver dello schermo deve dire al
codec che c'è un monitor con altoparlanti (presenza ed ELD), e IOAudioHDA deve trovare la grafica. Sul PC vero le prime
due si possono controllare dalla live Linux, prima di provare macOS. Tutto quello che segue è solo lettura, tranne la
prova del suono (un tono basso per pochi secondi).

Serve un monitor o un televisore **con altoparlanti** attaccato all'HDMI (o al DisplayPort) della grafica Intel, acceso
prima di avviare la live. Annotare quale presa del PC si usa (HDMI, DisplayPort, USB-C) e il modello del monitor.

## 1. Il controller audio e la grafica

```sh
lspci -nn | grep -Ei 'audio|vga|display'
```

Atteso: la grafica Intel a `00:02.0` (per esempio `8086:5916` Kaby Lake, `8086:3ea5` Coffee Lake) e il controller audio
del chipset a `00:1f.3` (per esempio `8086:9d71` portatili Kaby Lake, `8086:a170` Skylake desktop, `8086:9dc8` NUC8).
Sono fratelli sullo stesso bus 0: è la strada che la correzione di IOAudioHDA (A25) usa per trovare la grafica.

```sh
lspci -k -s 00:1f.3          # driver in uso: snd_hda_intel o snd_sof_pci_intel_* (SOF)
cat /sys/module/snd_intel_dspcfg/parameters/dsp_driver 2>/dev/null
```

Se il driver è SOF (portatili più nuovi, microfoni digitali), annotarlo: IOAudioHDA parla HDA classico e su quei PC
potrebbe non bastare.

## 2. I codec: c'è quello HDMI della grafica?

```sh
ls /proc/asound/card*/codec#*
for f in /proc/asound/card*/codec#*; do echo "== $f"; head -5 "$f"; done
```

Atteso: un codec analogico (Realtek, per esempio `Codec: Realtek ALC...`) e **un codec Intel** con
`Vendor Id: 0x8086280b` (Kaby Lake/Coffee Lake: «Intel Kabylake HDMI») o `0x80862809` (Skylake), di solito `codec#2`.
Se il codec Intel manca, il suono HDMI non può funzionare nemmeno sotto macOS: il BIOS ha spento l'audio della grafica
(cercare «HDMI audio», «iDisplay audio» o simili) oppure la grafica non è quella che pilota il monitor.

Le uscite del codec HDMI (piedini 0x05, 0x06, 0x07 = porte B, C, D della grafica) e il loro stato:

```sh
grep -E 'Node 0x0[5-7]|Pin-ctls|Pin Default|Conn =|Unsolicited|Power: ' /proc/asound/card*/codec#2 | head -40
```

## 3. La ELD: il monitor è visto con i suoi altoparlanti?

```sh
for f in /proc/asound/card*/eld#*; do echo "== $f"; cat "$f"; done
```

Per ogni uscita c'è un file `eld#2.0`, `eld#2.1`... Su quella del monitor deve esserci `monitor_present 1`,
`eld_valid 1`, `monitor_name` con il nome del monitor, `connection_type HDMI` (o `DisplayPort`) e le righe `sad0_*`
(formati audio, almeno `sad0_coding_type [0x1] LPCM` e `sad0_rates`). Se `monitor_present 1` ma `eld_valid 0`, il
monitor è visto senza altoparlanti (succede con molti monitor da ufficio): cambiare monitor prima di trarre conclusioni.

Questo è proprio il punto dove macOS 27 è diverso: nel simulatore i driver dello schermo di Tahoe accendono l'audio e
segnano la presenza ma **non scrivono la ELD** (A22). Se sul PC vero sotto macOS il codec vede il monitor «senza nome»,
è lo stesso fenomeno, non un guasto.

## 4. Le uscite che vede ALSA

```sh
aplay -l
aplay -L | grep -A1 -i hdmi
```

Atteso, per la scheda `HDA Intel PCH`: `device 3: HDMI 0`, `device 7: HDMI 1`, `device 8: HDMI 2` (i numeri possono
cambiare). Il monitor è su una sola di queste: di solito quella che corrisponde all'`eld#2.N` con `monitor_present 1`
(N = 0 → `hdmi:CARD=PCH,DEV=0`, N = 1 → `DEV=1`, ...).

## 5. Prova del suono sull'uscita HDMI

Volume del monitor basso. Per ciascuna uscita HDMI finché il monitor suona (Ctrl+C per fermare):

```sh
speaker-test -D hdmi:CARD=PCH,DEV=0 -c 2 -r 48000 -t sine -f 1000 -l 1
speaker-test -D hdmi:CARD=PCH,DEV=1 -c 2 -r 48000 -t sine -f 1000 -l 1
speaker-test -D hdmi:CARD=PCH,DEV=2 -c 2 -r 48000 -t sine -f 1000 -l 1
```

Se la live usa PipeWire e il dispositivo è occupato: `pactl list short sinks` e
`paplay --device=<nome del sink hdmi> /usr/share/sounds/alsa/Front_Center.wav` (se c'è), oppure fermare PipeWire per la
prova (`systemctl --user stop pipewire pipewire-pulse wireplumber`).

Annotare: quale `DEV` suona, se il tono è pulito o a scatti, se il monitor mostra un'icona dell'audio.

## 6. Da annotare per macOS (solo testo)

```sh
dmesg | grep -iE 'snd_hda|hdmi|eld|i915.*audio' | head -40
cat /sys/kernel/debug/dri/0/i915_display_info 2>/dev/null | grep -iE 'audio|connector|hdmi|dp' | head -40   # da root
```

Da riportare nel rapporto (niente nomi di persone, service tag o indirizzi MAC, il PC si chiama «PC di un amico»):
modello della grafica e del controller audio (numeri PCI), driver audio in uso (HDA o SOF), `Vendor Id` del codec HDMI,
il contenuto di `eld#2.N` del monitor, l'elenco di `aplay -l`, quale `DEV` suona e come. Poi, sotto macOS 27 con
IOAudioHDA corretto: `ioreg -l -c IOAudioHDAController | grep IOAudioHDA` (in particolare `IOAudioHDAGraphicsWait`,
`IOAudioHDAHDMI` e `IOAudioHDADisplayAudio`), `ioreg -l -c AppleIntelFramebuffer | grep audio-codec-info` e se
`afplay` suona dal monitor.
