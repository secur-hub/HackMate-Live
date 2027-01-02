#!/bin/sh
# Fase 3 — copia rootfs-overlay/ e i file di config/ nel rootfs, configura
# l'avvio automatico di HackMate e abilita i servizi OpenRC.
set -eu
. /src/scripts/lib.sh
trap umount_target EXIT
mount_target

log "Copio rootfs-overlay/"
cp -R "$SRC/rootfs-overlay/." "$T/"
# Residui di eventuali prove fatte sul computer di build.
find "$T/usr/local/lib/hackmate-live" -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
find "$T/usr/local" "$T/etc/hackmate-live" -name '.gitkeep' -delete 2>/dev/null || true
chmod 755 "$T"/usr/local/bin/*

log "Aggiungo i driver grafici Intel per Anathema (sorgenti, da tools/ricerca-igpu)"
# Una sola versione per la live e per le prove nel simulatore: lo script e il nostro kext, da compilare sul PC.
I="$T/usr/local/lib/hackmate-live/anathema/intel"
rm -rf "$I"
mkdir -p "$I"
cp "$SRC/tools/ricerca-igpu/chiavetta-intel.sh" "$SRC/tools/ricerca-igpu/memoria-kbl.py" \
	"$SRC/tools/ricerca-igpu/collezione-anathema.py" "$I/"
cp -R "$SRC/tools/ricerca-igpu/HMLGraficaIntel" "$I/"
# Metal: gli script che lo preparano sul PC e il nostro adattatore (sorgenti; nessun file di Apple nella ISO)
for f in metal-pezzi.sh metal-installa.py metal-iop.py metal-plugin-generico.sh anathema-media-x86.patch aggiungi-dylib.py \
	diritti-amfi.py; do
	cp "$SRC/tools/ricerca-igpu/$f" "$I/"
done
cp "$SRC/tools/attrezzo-volume/apfs-edit-scambio.patch" "$I/"      # lo stesso attrezzo, per «Aggiorna Anathema»
# audio (HML_AUDIO=ioaudiohda): la correzione di IOAudioHDA e lo script che lo compila sul PC (solo sorgenti nostri;
# IOAudioHDA si scarica da GitHub quando serve)
cp "$SRC/tools/ricerca-igpu/ioaudiohda-compila.sh" "$SRC/tools/ricerca-igpu/ioaudiohda-grafica.patch" \
	"$SRC/tools/ricerca-igpu/ioaudiohda-hdmi-prima.patch" "$SRC/tools/ricerca-igpu/ioaudiohda-realtek-coef.patch" \
	"$SRC/tools/ricerca-igpu/audio-hdmi.py" "$I/"
cp -R "$SRC/tools/ricerca-igpu/HMLMetalAdattatore" "$SRC/tools/ricerca-igpu/diritti-amfi" "$I/"
# OpenGL accelerato Intel (facoltativo): lo script (la correzione anathema-media-x86.patch è già copiata con Metal)
cp "$SRC/tools/ricerca-igpu/opengl-intel.sh" "$I/"

log "Compilo la libreria di compatibilità per Stambha"
# Una sola funzione, senza libc (vedi config/glibc-shim.c). Con --resume
# l'ambiente di build può essere stato creato prima che servisse gcc.
command -v gcc >/dev/null 2>&1 || apk add --no-progress --quiet gcc >/dev/null \
	|| die "gcc non disponibile nell'ambiente di build"
gcc -shared -fPIC -nostdlib -O2 -Wall -Werror \
	-o "$T/usr/local/lib/hackmate-live/libhml-glibc-shim.so" "$SRC/config/glibc-shim.c" \
	|| die "compilazione di config/glibc-shim.c non riuscita"
chmod 644 "$T/usr/local/lib/hackmate-live/libhml-glibc-shim.so"

# fuori dalle righe dei driver Intel qui sopra, che le prove copiano da sole (prova-metal-live, chiavetta-completa...)
log "Aggiungo la pagina dell'installatore grafico (tools/installatore-grafico/web)"
W="$T/usr/local/lib/hackmate-live/installatore-grafico"
rm -rf "$W"
if [ -f "$SRC/tools/installatore-grafico/web/index.html" ]; then
	cp -R "$SRC/tools/installatore-grafico/web" "$W"
	find "$W" -name '.*' -exec rm -rf {} + 2>/dev/null || true
else
	warn "tools/installatore-grafico/web/index.html non c'è: la live non avrà l'installatore grafico"
	rm -f "$T/usr/local/bin/hml-installatore-grafico"
fi

log "Installo servizio, launcher e configurazioni"
install -m 755 "$SRC/config/hackmate.initd" "$T/etc/init.d/hackmate"
install -m 755 "$SRC/config/hackmate-launcher.sh" "$T/usr/local/bin/hackmate-launcher"
mkdir -p "$T/etc/local.d" "$T/etc/network"
# Metodo alternativo: installato ma NON eseguibile (vedi il file).
install -m 644 "$SRC/config/local.d-hackmate.start" "$T/etc/local.d/hackmate.start"
install -m 644 "$SRC/config/interfaces" "$T/etc/network/interfaces"
install -m 644 "$SRC/config/inittab" "$T/etc/inittab"

mkdir -p "$T/etc/hackmate-live"
echo "$DEFAULT_KEYMAP" >"$T/etc/hackmate-live/keymap"
kver=$(kernel_version)
hm_commit=$(sed -n "s/^HACKMATE_BUILD_COMMIT='\(.*\)'/\1/p" "$T/etc/hackmate-live/hackmate.conf")
cat >"$T/etc/hackmate-live/release" <<REL
HML_VERSION='$HML_VERSION'
HML_BUILD_DATE='$BUILD_DATE'
HML_ALPINE='$ALPINE_BRANCH'
HML_KERNEL='$kver'
HML_HACKMATE_COMMIT='$hm_commit'
REL
echo "HML_ASSIST_URL='$HML_ASSIST_URL'" >"$T/etc/hackmate-live/assistenza.conf"

echo hackmate-live >"$T/etc/hostname"
cat >"$T/etc/hosts" <<'HOSTS'
127.0.0.1	localhost hackmate-live
::1		localhost hackmate-live
HOSTS
: >"$T/etc/motd"
# Il sistema vive in RAM: non c'è nulla da montare da disco. La riga "noauto"
# serve solo a evitare l'avviso "empty fstab" di OpenRC durante l'avvio.
cat >"$T/etc/fstab" <<'FSTAB'
tmpfs	/dev/shm	tmpfs	noauto,nosuid,nodev	0 0
FSTAB

# dhcpcd: non bloccare l'avvio in attesa di un indirizzo (cavo scollegato)
# e non perdere secondi nel controllo ARP dell'indirizzo ricevuto.
if [ -f "$T/etc/dhcpcd.conf" ] && ! grep -q '^# HackMate-Live' "$T/etc/dhcpcd.conf"; then
	cat >>"$T/etc/dhcpcd.conf" <<'DHCP'

# HackMate-Live
background
noarp
DHCP
fi

log "Abilito i servizi OpenRC"
add_service() {
	if [ -e "$T/etc/init.d/$1" ]; then
		in_target rc-update add "$1" "$2" >/dev/null
	else
		warn "servizio $1 non presente: saltato"
	fi
}
for s in devfs dmesg udev udev-trigger; do add_service "$s" sysinit; done
for s in modules sysctl hostname bootmisc syslog networking; do add_service "$s" boot; done
for s in dhcpcd acpid hackmate; do add_service "$s" default; done
for s in mount-ro killprocs; do add_service "$s" shutdown; done

in_target rc-update show | sed 's/^/     /'
