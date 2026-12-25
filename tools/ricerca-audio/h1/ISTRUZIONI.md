# Dati audio dal PC di un amico, con la live HackMate-Live

Per capire come far suonare macOS sul PC di un amico servono pochi dati che solo Linux sa leggere bene: quale
controller audio c'è, quali codec rispondono (il Realtek della scheda madre e quello HDMI della grafica Intel), come
sono collegati i piedini (pin config) e se il monitor in HDMI viene visto con i suoi altoparlanti (ELD).

La live li scrive tutti in un solo file di testo, `hackmate-audio.txt`, e lo copia sulla chiavetta. Nel file ci sono
solo modelli e codici dei componenti: niente numeri di serie, UUID, indirizzi MAC o IP, nomi utente, nome del computer.
Per sicurezza un filtro toglie comunque tutto ciò che somiglia a un MAC, a un UUID, a un indirizzo IP o a un numero di
serie. Non si cambia niente nel PC: è tutto in sola lettura.

## Cosa serve

- La chiavetta con la live HackMate-Live (una versione con il comando `hml-audio-info`; per le versioni vecchie vedi
  più sotto).
- Una chiavetta su cui scrivere il file: va bene quella preparata da HackMate (etichetta `HACKINTOSH`), oppure una
  qualunque chiavetta FAT32 o exFAT. La chiavetta della live di solito non si può scrivere.
- Se si vuole sapere anche dell'HDMI: il monitor (o il televisore) con altoparlanti attaccato all'uscita HDMI della
  scheda madre, acceso **prima** di avviare la live.

## Sul PC dell'amico

1. Avvia il PC dalla chiavetta della live (menu di avvio con F8, F11, F12 o Esc; scegli la voce UEFI della chiavetta).
2. Quando la guida è aperta, inserisci la seconda chiavetta (quella HACKINTOSH o una FAT32/exFAT).
3. Scegli una delle due strade, danno lo stesso file:
   - **dalla guida**: premi **F9** e scegli «Dati audio di questo PC sulla chiavetta (senza dati personali)». In basso a
     destra compare il risultato. Se ci sono più chiavette, la guida chiede su quale scrivere;
   - **dal terminale**: premi **F9**, scegli «Apri una shell di root (per esperti)» e scrivi

     ```sh
     hml-audio-info
     ```

     Se le chiavette possibili sono più di una, il comando le elenca: ripetilo con quella giusta, per esempio
     `hml-audio-info --part /dev/sdc1`. Con `hml-audio-info --stdout` il testo si vede solo sullo schermo.
     Per tornare alla guida scrivi `exit`.
4. Togli la chiavetta solo dopo il messaggio «salvato».

## Dove trovare il file

Sulla chiavetta, nella cartella `HackMate-Live-Rapporto` (con la live in inglese `HackMate-Live-Report`): il file è
`hackmate-audio.txt`. È la stessa cartella dove «Salva il rapporto» mette il rapporto hardware. Una copia resta anche
nella live, in `/root/hackmate-audio.txt` (comando) o in `/run/hml/audio-info/` (guida), finché il PC resta acceso.

## Cosa mandare

Solo il file `hackmate-audio.txt`. È testo semplice: si può aprire con qualunque editor e controllare prima di
mandarlo. Utile scrivere a parte, a parole: in quale presa era attaccato il monitor (HDMI della scheda madre, scheda
video, DisplayPort) e se il monitor ha gli altoparlanti.

Dentro ci sono, nell'ordine:

- produttore e modello della scheda madre (`board_vendor`, `board_name`);
- controller audio e grafica con i loro ID, l'ID del sottosistema e il driver di Linux;
- le schede audio viste da Linux (`/proc/asound/cards`, `/proc/asound/pcm`, `aplay -l` se c'è);
- i codec interi (`/proc/asound/card*/codec#*`);
- le ELD del monitor (`/proc/asound/card*/eld#*`);
- i pin config di Linux (`/sys/class/sound/hwC*D*`: `init_pin_configs`, `driver_pin_configs`, `user_pin_configs`,
  `vendor_id`, `subsystem_id`, `chip_name`);
- le righe dei messaggi del kernel sull'audio HDA (`dmesg | grep -i -E 'snd_hda|hda_codec|hdaudio'`).

## Ho una live vecchia, senza `hml-audio-info`

Si ottiene lo stesso file a mano, con le righe qui sotto. Ci sono due modi per farle arrivare alla live:

- **copiarle prima su una chiavetta**: da un altro computer salva il blocco in un file `audio.sh` sulla chiavetta
  FAT32/exFAT su cui poi finirà anche il risultato;
- **incollarle o scriverle** direttamente nel terminale della live.

Avvia la live, inserisci la chiavetta, premi **F9** e scegli «Apri una shell di root (per esperti)». Poi trova la
partizione della chiavetta:

```sh
lsblk -o NAME,SIZE,LABEL,FSTYPE,TRAN
```

Cerca la riga con `vfat` (o `exfat`) del disco `usb`: per esempio `sdc1`. **Non** scegliere quella della live
(`iso9660`). Se hai copiato `audio.sh` sulla chiavetta:

```sh
mkdir -p /mnt/chiavetta && mount /dev/sdc1 /mnt/chiavetta
P=/dev/sdc1 sh /mnt/chiavetta/audio.sh
umount /mnt/chiavetta
```

(con una chiavetta exFAT: `mount -t exfat /dev/sdc1 /mnt/chiavetta`). Altrimenti scrivi `P=/dev/sdc1` (il nome
trovato), premi Invio e incolla o scrivi il blocco, poi `umount /mnt/chiavetta`.

```sh
F=/root/hackmate-audio.txt
{
echo "HackMate-Live: dati audio di questo PC (fatto a mano)"
echo "### Scheda madre"
for k in board_vendor board_name; do echo "$k: $(cat /sys/class/dmi/id/$k 2>/dev/null)"; done
echo "### PCI: audio e grafica"
for c in 0403 0300 0380; do lspci -nnk -d ::$c; done
for s in $(for c in 0403 0300 0380; do lspci -d ::$c | cut -d' ' -f1; done); do
  echo "lspci -nnv -s $s:"; lspci -nnv -s $s | grep -E 'Subsystem:|Kernel driver in use:|Kernel modules:'
done
echo "### Schede audio"
cat /proc/asound/cards /proc/asound/pcm 2>&1
aplay -l 2>&1
echo "### Codec (interi)"
for f in /proc/asound/card*/codec#*; do echo "== $f"; cat "$f"; done
echo "### ELD"
for f in /proc/asound/card*/eld#*; do echo "== $f"; cat "$f"; done
echo "### Pin config di Linux"
for d in /sys/class/sound/hwC*D*; do
  echo "== $d"
  for k in vendor_id subsystem_id chip_name init_pin_configs driver_pin_configs user_pin_configs; do
    echo "$k:"; cat "$d/$k" 2>/dev/null
  done
done
echo "### dmesg"
dmesg | grep -i -E 'snd_hda|hda_codec|hdaudio'
} > "$F" 2>&1
sed -i -E -e 's/([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}/xx:xx:xx:xx:xx:xx/g' \
  -e 's/[0-9A-Fa-f]{8}-([0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}/(uuid tolto)/g' \
  -e 's/([0-9]{1,3}[.]){3}[0-9]{1,3}/(ip tolto)/g' \
  -e 's/(serial[ _-]?(number|no)?|s[/]n)([ :=#]*)[^ ,;]+/\1\3(tolto)/Ig' "$F"
M=/mnt/chiavetta; mkdir -p $M
mountpoint -q $M || mount "$P" $M || mount -t exfat "$P" $M
mkdir -p $M/HackMate-Live-Rapporto && cp "$F" $M/HackMate-Live-Rapporto/ && sync && echo "Salvato su $P"
```

Alla fine deve comparire «Salvato su /dev/sdc1»; poi `umount /mnt/chiavetta` e si può togliere la chiavetta. Il file
è nella stessa cartella di prima, `HackMate-Live-Rapporto`. Se `aplay` non c'è, la riga dice «not found»: va bene,
`/proc/asound/pcm` contiene le stesse informazioni. Il nome del computer non serve toglierlo: nella live è sempre
`hackmate-live`.

## Che cosa si guarda poi nel file

- **Codec Realtek** (indirizzo 0): il modello (`Codec: Realtek ALC...`), `Vendor Id` e `Subsystem Id`, e i `Pin
  Default` dei piedini: servono a scegliere o costruire la configurazione dell'audio analogico per macOS.
- **Codec HDMI Intel** (di solito `codec#2`, `Vendor Id: 0x80862809` per Skylake): se manca, il BIOS ha spento l'audio
  della grafica oppure il monitor non è attaccato alla grafica integrata.
- **ELD**: sul piedino del monitor `monitor_present 1` ed `eld_valid 1` con le righe `sad0_*` vogliono dire che Linux
  vede il monitor con i suoi altoparlanti.
- **Controller audio**: ID (per esempio `8086:a170` su Skylake desktop) e driver di Linux (`snd_hda_intel`). Un solo
  driver alla volta può prendere il controller, che porta sia il codec Realtek sia quello HDMI.
