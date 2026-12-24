#!/bin/sh
# Raccolta dei dati hardware di un PC fisso (i7-6700K su scheda madre Z170/H170, RX 580/570; «PC di un amico») per A34
# (STATO-DEI-LAVORI.md § 3.9). Tutto tranne la grafica: per la scheda video e la sua VBIOS ci sono gli strumenti di
# A30-A33. Si lancia dalla live HackMate-Live, nella shell di root (F9), con il cavo di rete collegato:
#   curl -fsSL https://raw.githubusercontent.com/secur-hub/HackMate-Live/prova/a34/tools/ricerca-desktop/a34/raccogli-desktop.sh | sh
# oppure, copiato su una chiavetta:  sh /percorso/raccogli-desktop.sh
#
# SOLA LETTURA: non cambia niente nel PC (né dischi, né BIOS, né firmware). Copiato in parte da
# tools/ricerca-latitude/raccogli.sh (E). Toglie numeri di serie, MAC e UUID dai testi; le tabelle ACPI (servono per le
# porte USB) restano nell'archivio senza MSDM e SLIC (la chiave di Windows) e senza DMI.bin. L'archivio NON va
# pubblicato (contiene le tabelle ACPI del PC): si manda in privato o si salva cifrato. Va su una chiavetta USB
# FAT32/exFAT diversa da quella della live, se c'è; altrimenti resta in /root (e la live lo perde allo spegnimento).
set -u
export LC_ALL=C
ORA=$(date +%Y%m%d-%H%M%S)
NOME=desktop-dati-$ORA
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

# scheda madre e BIOS (niente numeri di serie)
for k in baseboard-manufacturer baseboard-product-name baseboard-version system-manufacturer system-product-name \
	bios-vendor bios-version bios-release-date processor-version; do
	c "dmi-$k" dmidecode -s "$k"
done
# PCI: elenco con gli ID, albero, dettagli (MSI dell'xHCI, collegamento delle porte PCIe, modo del SATA)
c lspci-nnk lspci -nnk
c lspci-tv lspci -tv
c lspci-nnvv lspci -nnvv
c lspci-xhci lspci -nnvv -d ::0c03
c lspci-rete lspci -nnvv -d ::0200
c lspci-sata lspci -nnk -d ::0106
c lspci-raid lspci -nnk -d ::0104
c lspci-nvme lspci -nnvv -d ::0108
# USB: dispositivi, albero con le porte, quante porte ha ogni controller (il limite di macOS è 15)
c lsusb lsusb
c lsusb-t lsusb -t
for d in /sys/bus/usb/devices/usb*; do
	[ -d "$d" ] || continue
	echo "$(basename "$d"): porte $(cat "$d/maxchild" 2>/dev/null), velocità $(cat "$d/speed" 2>/dev/null), controller $(basename "$(readlink -f "$d/..")")"
done > "$W/sys/usb-radici.txt" 2>&1
for d in /sys/bus/usb/devices/*; do
	[ -r "$d/idVendor" ] || continue
	echo "$(basename "$d") $(cat "$d/idVendor"):$(cat "$d/idProduct") bcd=$(cat "$d/bcdDevice" 2>/dev/null) vel=$(cat "$d/speed" 2>/dev/null) $(cat "$d/product" 2>/dev/null)"
done > "$W/sys/usb-elenco.txt" 2>&1
for p in /sys/bus/usb/devices/*/*-port*; do
	[ -d "$p" ] || continue
	echo "$p tipo=$(cat "$p/connect_type" 2>/dev/null) posto=$(cat "$p/location" 2>/dev/null)"
done > "$W/sys/usb-porte.txt" 2>&1
# rete
c ip-link ip -br link
for i in /sys/class/net/*; do
	[ -e "$i/device" ] || continue
	echo "$(basename "$i") driver=$(basename "$(readlink "$i/device/driver" 2>/dev/null)") pci=$(basename "$(readlink -f "$i/device")") velocità=$(cat "$i/speed" 2>/dev/null) collegato=$(cat "$i/carrier" 2>/dev/null)"
done > "$W/sys/rete.txt" 2>&1
c ethtool-i sh -c 'for i in /sys/class/net/*; do [ -e "$i/device" ] && ethtool -i "$(basename "$i")"; done'
# audio: schede e codec interi (Realtek della scheda madre, HDMI della grafica integrata e della RX 580)
cf audio-schede /proc/asound/cards
for f in /proc/asound/card*/codec#*; do [ -r "$f" ] && { echo "== $f"; cat "$f"; }; done > "$W/sys/audio-codec.txt" 2>&1
c lspci-audio lspci -nnk -d ::0403
# dischi: modello e collegamento (niente numeri di serie)
c lsblk lsblk -d -o NAME,MODEL,TRAN,ROTA,SIZE,LOG-SEC,PHY-SEC
cf nvme-modelli /sys/class/nvme/nvme*/model /sys/class/nvme/nvme*/firmware_rev
# processore: orologio, frequenze, stati
grep -m1 '^model name' /proc/cpuinfo > "$W/sys/cpu.txt" 2>&1
grep -c '^processor' /proc/cpuinfo >> "$W/sys/cpu.txt" 2>&1
grep -m1 '^flags' /proc/cpuinfo | tr ' ' '\n' | grep -x -E 'constant_tsc|nonstop_tsc|tsc_adjust|tsc_known_freq|hwp|hwp_epp|est|invtsc|aperfmperf|art' \
	| tr '\n' ' ' >> "$W/sys/cpu.txt" 2>&1
cf cpu-frequenze /sys/devices/system/cpu/cpu0/cpufreq/scaling_driver /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_min_freq \
	/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq /sys/devices/system/cpu/cpu0/cpufreq/base_frequency \
	/sys/devices/system/cpu/intel_pstate/status /sys/devices/system/clocksource/clocksource0/current_clocksource \
	/sys/devices/system/clocksource/clocksource0/available_clocksource
dmesg 2>/dev/null | grep -i -E 'tsc|clocksource|hpet|x86/cpu|microcode' > "$W/sys/dmesg-orologio.txt" 2>&1
# energia e sospensione
cf energia /sys/power/mem_sleep /sys/power/state /sys/firmware/acpi/pm_profile
ls /sys/firmware/acpi/tables/ > "$W/sys/acpi-tabelle.txt" 2>&1
# messaggi del kernel utili (solo righe filtrate)
dmesg 2>/dev/null | grep -i -E 'xhci|usb [0-9]|e1000e|alx|r8169|snd|hda|nvme|ahci|ata[0-9]|pcieport|aer|asmedia|thunderbolt|suspend|acpi.*error' \
	> "$W/sys/dmesg-filtrato.txt" 2>&1

# rapporto di hwprobe (lo stesso della guida) con le tabelle ACPI, senza MSDM/SLIC e DMI.bin
LIB=/usr/local/lib/hackmate-live
if [ -d "$LIB/hwprobe" ]; then
	PYTHONPATH=$LIB timeout 180 python3 -m hwprobe --report "$W/hwprobe" > "$W/hwprobe-uscita.txt" 2>&1
	PYTHONPATH=$LIB timeout 120 python3 -m hwprobe --anathema > "$W/hwprobe-anathema.txt" 2>&1
	find "$W/hwprobe" \( -iname 'MSDM*' -o -iname 'SLIC*' -o -iname 'DMI.bin' \) 2>/dev/null | while read -r f; do rm -f "$f"; done
else
	echo "hwprobe non trovato: non è la live HackMate-Live?" > "$W/hwprobe-uscita.txt"
fi

# togli numeri di serie, MAC e UUID dai file di testo
find "$W" -type f ! -name '*.aml' ! -name '*.bin' | while read -r f; do
	sed -i -E \
		-e 's/([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}/xx:xx:xx:xx:xx:xx/g' \
		-e 's/[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}/(uuid tolto)/g' \
		-e 's/(Device Serial Number|Serial Number|serial[_ ]?number|"serial"|iSerial)([" :=]*)[^",]*/\1\2(tolto)/Ig' \
		"$f" 2>/dev/null
done
cat > "$W/LEGGIMI.txt" <<'EOF'
Dati hardware di un PC fisso raccolti in sola lettura dalla live HackMate-Live (tools/ricerca-desktop/a34/raccogli-desktop.sh).
Tolti: tabelle ACPI MSDM/SLIC (chiave di Windows), dmi/DMI.bin, numeri di serie, indirizzi MAC e UUID nei testi.
Le tabelle ACPI rimaste (DSDT, SSDT, ...) servono per la mappa delle porte USB: NON pubblicare l'archivio, mandarlo in privato.
EOF

ARC=/root/$NOME.tar.gz
tar -czf "$ARC" -C /tmp "$NOME" || { echo "ERRORE: archivio non creato"; exit 1; }
DOVE=$ARC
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
[ "$DOVE" = "$ARC" ] && echo "Nessuna seconda chiavetta FAT32/exFAT trovata: l'archivio è in $ARC (si perde allo spegnimento)."
echo "Dimensione: $(du -h "$ARC" | cut -f1). Non pubblicarlo: contiene le tabelle ACPI del PC (non la chiave di Windows)."
echo
echo "In breve (si può copiare in chat, non ci sono numeri di serie):"
echo "  scheda madre: $(cat "$W/comandi/dmi-baseboard-manufacturer.txt" 2>/dev/null | sed -n 2p) $(cat "$W/comandi/dmi-baseboard-product-name.txt" 2>/dev/null | sed -n 2p), BIOS $(sed -n 2p "$W/comandi/dmi-bios-version.txt" 2>/dev/null)"
lspci -nn 2>/dev/null | grep -i -E 'usb|ethernet|network|audio|sata|raid|non-volatile|vga|display' | sed 's/^/  /'
cat "$W/sys/usb-radici.txt" 2>/dev/null | sed 's/^/  /'
grep -h -E '^Codec:|^Vendor Id:' "$W/sys/audio-codec.txt" 2>/dev/null | sed 's/^/  /'
