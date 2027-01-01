#!/bin/sh
# Raccolta dei dati hardware del Dell Latitude 5285 (PC di un amico) per la sessione E (STATO-DEI-LAVORI.md § 3.8).
# Si lancia dalla live HackMate-Live, nella shell di root (F9), con la cover agganciata e l'adattatore Ethernet USB
# collegato (se c'è):
#   curl -fsSL https://raw.githubusercontent.com/secur-hub/HackMate-Live/main/tools/ricerca-latitude/raccogli.sh | sh
# oppure, copiato su una chiavetta:  sh /percorso/raccogli.sh
#
# SOLA LETTURA: non cambia niente nel PC (né dischi, né BIOS, né firmware). Legge /sys, /proc e i comandi di elenco,
# rifà il rapporto di hwprobe senza le tabelle con la chiave di Windows (MSDM, SLIC) e senza DMI.bin, toglie numeri di
# serie, indirizzi MAC e UUID dai testi e mette tutto in un archivio. L'archivio va in una chiavetta USB FAT32/exFAT
# diversa da quella della live, se c'è; altrimenti resta in /root (e la live lo perde allo spegnimento).
set -u
export LC_ALL=C
ORA=$(date +%Y%m%d-%H%M%S)
NOME=latitude-dati-$ORA
W=/tmp/$NOME
rm -rf "$W" && mkdir -p "$W/comandi" "$W/sys" || exit 1
echo "Raccolta in corso (1-2 minuti), sola lettura..."

c() { # c FILE COMANDO...: esegue un comando di sola lettura e ne salva l'uscita
	f=$1; shift
	if command -v "$1" >/dev/null 2>&1; then
		{ echo "\$ $*"; "$@" 2>&1; echo "(uscita $?)"; } > "$W/comandi/$f.txt"
	else
		echo "comando $1 non presente" > "$W/comandi/$f.txt"
	fi
}
cf() { # cf FILE PERCORSI...: copia il contenuto di file di testo
	f=$1; shift
	for p in "$@"; do [ -r "$p" ] && { echo "== $p"; cat "$p" 2>&1; }; done > "$W/sys/$f.txt"
}

# PCI, porte PCIe (collegamento e hot-plug), driver
c lspci-nnk lspci -nnk
c lspci-tv lspci -tv
c lspci-nnvv lspci -nnvv
# USB
c lsusb lsusb
c lsusb-t lsusb -t
ls -l /sys/bus/usb/devices/ > "$W/sys/usb-devices.txt" 2>&1
for d in /sys/bus/usb/devices/*; do
	[ -r "$d/idVendor" ] || continue
	echo "$(basename "$d") $(cat "$d/idVendor"):$(cat "$d/idProduct") bcd=$(cat "$d/bcdDevice" 2>/dev/null) vel=$(cat "$d/speed" 2>/dev/null) $(cat "$d/product" 2>/dev/null)"
done > "$W/sys/usb-elenco.txt" 2>&1
# Wi-Fi e Bluetooth
c rfkill rfkill list
c ip-link ip -br link
# energia e sospensione
cf energia /sys/power/mem_sleep /sys/power/state /sys/firmware/acpi/pm_profile
c dmidecode-bios-versione dmidecode -s bios-version
c dmidecode-bios-data dmidecode -s bios-release-date
c dmidecode-prodotto dmidecode -s system-product-name
grep -m1 -o -w -E 'hwp|hwp_notify|hwp_act_window|hwp_epp' /proc/cpuinfo | sort -u > "$W/sys/cpu-hwp.txt" 2>&1
grep -m1 '^flags' /proc/cpuinfo > "$W/sys/cpu-flags.txt" 2>&1
# audio: codec intero
for f in /proc/asound/card*/codec#*; do [ -r "$f" ] && { echo "== $f"; cat "$f"; }; done > "$W/sys/audio-codec.txt" 2>&1
c lspci-audio lspci -nnk -s 00:1f.3
cf audio-schede /proc/asound/cards
# input, I2C, HID
cf input /proc/bus/input/devices
ls -l /sys/bus/i2c/devices/ > "$W/sys/i2c-devices.txt" 2>&1
for d in /sys/bus/i2c/devices/*; do
	echo "== $(basename "$d") nome=$(cat "$d/name" 2>/dev/null) driver=$(basename "$(readlink "$d/driver" 2>/dev/null)" 2>/dev/null) acpi=$(cat "$d/firmware_node/path" 2>/dev/null)"
done >> "$W/sys/i2c-devices.txt" 2>&1
for d in /sys/bus/hid/devices/*; do
	[ -r "$d/uevent" ] && { echo "== $(basename "$d")"; cat "$d/uevent"; }
done > "$W/sys/hid-uevent.txt" 2>&1
mkdir -p "$W/sys/hid-descrittori"
for d in /sys/bus/hid/devices/*; do
	[ -r "$d/report_descriptor" ] && cp "$d/report_descriptor" "$W/sys/hid-descrittori/$(basename "$d" | tr ':' '_').bin" 2>/dev/null
done
# retroilluminazione, batteria, sensori, temperature (solo tipi e valori, niente numeri di serie)
for d in /sys/class/backlight/* /sys/class/power_supply/* /sys/bus/iio/devices/* /sys/class/hwmon/*; do
	[ -d "$d" ] || continue
	echo "== $d"
	for a in type name max_brightness brightness actual_brightness status technology manufacturer model_name \
		energy_full energy_full_design energy_now charge_full charge_full_design charge_now voltage_now \
		capacity online cycle_count; do
		[ -r "$d/$a" ] && echo "$a=$(cat "$d/$a" 2>/dev/null)"
	done
	ls "$d" 2>/dev/null | tr '\n' ' '; echo
done > "$W/sys/backlight-batteria-sensori.txt" 2>&1
# GPIO e dispositivi ACPI presenti (nomi)
c gpio-chip ls -l /sys/bus/gpio/devices/
ls /sys/bus/acpi/devices/ > "$W/sys/acpi-dispositivi.txt" 2>&1
for d in /sys/bus/acpi/devices/*; do
	[ -r "$d/status" ] && echo "$(basename "$d") stato=$(cat "$d/status" 2>/dev/null) $(cat "$d/path" 2>/dev/null)"
done >> "$W/sys/acpi-dispositivi.txt" 2>&1
# messaggi del kernel utili (solo righe filtrate)
dmesg 2>/dev/null | grep -i -E 'i2c|hid|wacom|elan|synaptics|alps|iwlwifi|bluetooth|btusb|snd|hda|r8152|ax88179|cdc_|s2idle|suspend|acpi.*error|pcieport|thunderbolt|rtsx|ipu3|cio2|intel-hid|vbtn|backlight|battery' \
	> "$W/sys/dmesg-filtrato.txt" 2>&1

# rapporto di hwprobe (lo stesso della guida), senza MSDM/SLIC e DMI.bin
LIB=/usr/local/lib/hackmate-live
if [ -d "$LIB/hwprobe" ]; then
	PYTHONPATH=$LIB timeout 180 python3 -m hwprobe --report "$W/hwprobe" > "$W/hwprobe-uscita.txt" 2>&1
	PYTHONPATH=$LIB timeout 120 python3 -m hwprobe --anathema > "$W/hwprobe-anathema.txt" 2>&1
	rm -f "$W/hwprobe/acpi/MSDM.aml" "$W/hwprobe/acpi/SLIC.aml" "$W/hwprobe/acpi/dynamic/MSDM"* \
		"$W/hwprobe/dmi/DMI.bin" 2>/dev/null
	find "$W/hwprobe" -iname 'MSDM*' -o -iname 'SLIC*' -o -iname 'DMI.bin' 2>/dev/null | while read -r f; do rm -f "$f"; done
else
	echo "hwprobe non trovato: non è la live HackMate-Live?" > "$W/hwprobe-uscita.txt"
fi

# togli numeri di serie, MAC e UUID dai file di testo
find "$W" -type f ! -name '*.aml' ! -name '*.bin' | while read -r f; do
	sed -i -E \
		-e 's/([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}/xx:xx:xx:xx:xx:xx/g' \
		-e 's/[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}/(uuid tolto)/g' \
		-e 's/(Device Serial Number|Serial Number|serial[_ ]?number|"serial"|Uniq=|HID_UNIQ=|iSerial)([" :=]*)[^",]*/\1\2(tolto)/Ig' \
		"$f" 2>/dev/null
done
# avviso nell'archivio
cat > "$W/LEGGIMI.txt" <<'EOF'
Dati hardware raccolti in sola lettura dalla live HackMate-Live (tools/ricerca-latitude/raccogli.sh).
Tolti: tabelle ACPI MSDM/SLIC (chiave di Windows), dmi/DMI.bin, numeri di serie, indirizzi MAC e UUID nei testi.
Le tabelle ACPI rimaste (DSDT, SSDT, ...) e i descrittori HID sono binari: non contengono la chiave di Windows.
EOF

# archivio
ARC=/root/$NOME.tar.gz
tar -czf "$ARC" -C /tmp "$NOME" || { echo "ERRORE: archivio non creato"; exit 1; }
DOVE=$ARC

# chiavetta di destinazione: FAT32/exFAT su un disco USB diverso da quello della live
BOOT=$(awk '$2=="/run/live/media"{print $1}' /proc/mounts 2>/dev/null | sed -E 's/p?[0-9]+$//')
for part in $(lsblk -rnpo NAME,TRAN,TYPE 2>/dev/null | awk '$2=="usb"&&$3=="disk"{print $1}'); do
	[ -n "$BOOT" ] && [ "$part" = "$BOOT" ] && continue
	for p in $(lsblk -rnpo NAME,FSTYPE "$part" 2>/dev/null | awk '$2=="vfat"||$2=="exfat"{print $1}'); do
		fs=$(lsblk -rno FSTYPE "$p")
		mkdir -p /tmp/raccogli-mnt
		if mount -t "$fs" -o rw "$p" /tmp/raccogli-mnt 2>/dev/null; then
			if cp "$ARC" /tmp/raccogli-mnt/ 2>/dev/null; then DOVE="$p (chiavetta), file $NOME.tar.gz"; fi
			sync; umount /tmp/raccogli-mnt
			[ "$DOVE" != "$ARC" ] && break 2
		fi
	done
done

echo
echo "FATTO. Archivio: $DOVE"
[ "$DOVE" = "$ARC" ] && echo "Nessuna seconda chiavetta FAT32/exFAT trovata: l'archivio è in $ARC (si perde allo spegnimento). Inserisci una chiavetta e rilancia, oppure usa «Salva» della guida."
echo "Dimensione: $(du -h "$ARC" | cut -f1). Mandalo alla sessione E (non contiene la chiave di Windows né numeri di serie)."
