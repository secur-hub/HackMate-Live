#!/bin/sh
# Fase 5 — genera initramfs, squashfs e la ISO avviabile (UEFI + BIOS).
set -eu
. /src/scripts/lib.sh
trap umount_target EXIT

kver=$(kernel_version)
ISO=/var/hml-iso
rm -rf "${ISO:?}"
mkdir -p "$ISO/boot/grub/themes/hackmate" "$ISO/boot/grub/fonts" "$ISO/live"
[ -f /var/hml-boot/vmlinuz ] || die "kernel non trovato: esegui prima la fase 4"

# --- initramfs --------------------------------------------------------------
log "Genero l'initramfs (kernel $kver)"
mount_target
mkdir -p "$T/tmp"
cp "$SRC/config/initramfs-init" "$T/tmp/hml-init"
rm -rf "${T:?}/tmp/hml-features"
cp -R "$SRC/config/mkinitfs-features" "$T/tmp/hml-features"
in_target mkinitfs -q -i /tmp/hml-init -P /tmp/hml-features -F hml \
	-o /tmp/initramfs-hml "$kver" || die "mkinitfs non riuscito"
mv "$T/tmp/initramfs-hml" "$ISO/boot/initramfs"
rm -rf "${T:?}/tmp/hml-init" "${T:?}/tmp/hml-features"
umount_target
cp /var/hml-boot/vmlinuz "$ISO/boot/vmlinuz"
log "initramfs: $(du -m "$ISO/boot/initramfs" | cut -f1) MB"

# --- squashfs ---------------------------------------------------------------
log "Comprimo il rootfs (squashfs, $SQUASHFS_COMP): qualche minuto..."
if [ "$SQUASHFS_COMP" = xz ]; then
	comp_args="-comp xz -Xbcj x86 -b 1M"
else
	comp_args="-comp zstd -Xcompression-level 19 -b 1M"
fi
# shellcheck disable=SC2086
mksquashfs "$T" "$ISO/live/rootfs.squashfs" -noappend -no-progress -quiet $comp_args \
	|| die "mksquashfs non riuscito"
log "squashfs: $(du -m "$ISO/live/rootfs.squashfs" | cut -f1) MB"

# --- Menu di avvio (GRUB) ---------------------------------------------------
log "Preparo il menu di avvio"
sed -e "s/@VERSION@/$HML_VERSION/g" -e "s/@LABEL@/$ISO_LABEL/g" -e "s/@KEYMAP@/$DEFAULT_KEYMAP/g" \
	"$SRC/config/grub.cfg" >"$ISO/boot/grub/grub.cfg"
cp "$SRC"/config/grub-theme/* "$ISO/boot/grub/themes/hackmate/"
sed -i -e "s/@VERSION@/$HML_VERSION/g" "$ISO/boot/grub/themes/hackmate/theme.txt"
# Caratteri del menu: DejaVu Sans Mono convertito nel formato di GRUB.
for spec in "Regular:DejaVuSansMono.ttf:16" "Regular:DejaVuSansMono.ttf:20" "Bold:DejaVuSansMono-Bold.ttf:40"; do
	style=${spec%%:*}
	rest=${spec#*:}
	file=${rest%%:*}
	size=${rest#*:}
	grub-mkfont -s "$size" -n "HML" -r 0x20-0x24f,0x2010-0x2027 \
		-o "$ISO/boot/grub/fonts/hml-$style-$size.pf2" "/var/hml-boot/fonts/$file" \
		|| die "grub-mkfont non riuscito"
done

cat >"$ISO/LEGGIMI.txt" <<TXT
HackMate-Live $HML_VERSION ($BUILD_DATE)

ITALIANO
Questa è una chiavetta/ISO avviabile: riavvia il computer e scegli di
avviare da questo supporto (di solito F12, F9, Esc o F2 all'accensione).
Il sistema parte da solo, ti chiede la lingua e ti guida passo passo.

ENGLISH
This is a bootable stick/ISO: restart the computer and choose to boot
from this media (usually F12, F9, Esc or F2 at power-on).
The system starts by itself, asks for your language and guides you
step by step.
TXT
cp "$ISO/LEGGIMI.txt" "$ISO/README.txt"

# Kext storici (fase 2): anche sulla chiavetta, così si vedono da qualunque computer.
if [ -d "$T/usr/share/hackmate-live/kext-extra" ]; then
	rm -rf "$ISO/kext-extra"
	cp -r "$T/usr/share/hackmate-live/kext-extra" "$ISO/kext-extra"
	log "kext extra sulla chiavetta: $(find "$ISO/kext-extra" -name '*.zip' | wc -l) file"
fi

# HackMate Assistenza anche fuori dalla live: macOS 27 apre la partizione HFS+ della ISO, e da lì si trascina in Applicazioni.
assist="$T/usr/local/lib/hackmate-live/anathema/nel-disco/assistenza/radice/Applications/HackMate Assistenza.app"
if [ -d "$assist" ]; then
	rm -rf "$ISO/HackMate Assistenza.app"
	cp -R "$assist" "$ISO/"
	chmod 755 "$ISO/HackMate Assistenza.app/Contents/MacOS/avvia.sh"
	# solo un indirizzo https fatto di caratteri che non escono dalle virgolette: senza, lo chiede la finestra
	grep -xE "HML_ASSIST_URL='https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)?'" "$T/etc/hackmate-live/assistenza.conf" \
		>"$ISO/HackMate Assistenza.app/Contents/Resources/assistenza.conf" 2>/dev/null \
		|| rm -f "$ISO/HackMate Assistenza.app/Contents/Resources/assistenza.conf"
	log "HackMate Assistenza per macOS 27 sulla chiavetta"
fi

# --- ISO --------------------------------------------------------------------
log "Creo la ISO (UEFI + Legacy BIOS)"
rm -f "/out/$ISO_NAME" "/out/$ISO_NAME.sha256"
grub-mkrescue --locales="" --themes="" --fonts="" \
	-o "/out/$ISO_NAME" "$ISO" -- -volid "$ISO_LABEL" >/tmp/grub-mkrescue.log 2>&1 || {
	cat /tmp/grub-mkrescue.log >&2
	die "grub-mkrescue non riuscito"
}
[ -s "/out/$ISO_NAME" ] || die "ISO non generata"
(cd /out && sha256sum "$ISO_NAME" >"$ISO_NAME.sha256")
rm -rf "${ISO:?}"
log "ISO: $(du -m "/out/$ISO_NAME" | cut -f1) MB"
