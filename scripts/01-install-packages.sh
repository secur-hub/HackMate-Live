#!/bin/sh
# Fase 1 — crea il rootfs Alpine del sistema live e installa i pacchetti
# elencati in config/packages.txt.
set -eu
. /src/scripts/lib.sh
trap umount_target EXIT

pkgs=$(sed -e 's/#.*//' -e '/^[[:space:]]*$/d' "$SRC/config/packages.txt" | tr '\n' ' ')
[ -n "$pkgs" ] || die "config/packages.txt è vuoto"

log "Preparo /target"
umount_target
if awk -v p="$T" 'index($2, p "/") == 1 { found = 1 } END { exit !found }' /proc/mounts; then
	die "ci sono montaggi attivi sotto $T"
fi
find "$T" -mindepth 1 -maxdepth 1 -exec rm -rf {} +
mkdir -p "$T/etc/apk" "$T/etc/mkinitfs"

# L'initramfs lo generiamo noi (fase 5): niente trigger di mkinitfs.
echo 'disable_trigger=yes' >"$T/etc/mkinitfs/mkinitfs.conf"

mount_target
log "Installo i pacchetti ($(echo "$pkgs" | wc -w))"
# shellcheck disable=SC2086
apk_target --initdb add $pkgs
cp /etc/apk/repositories "$T/etc/apk/repositories"

kver=$(kernel_version)
log "Kernel: $kver"
log "Dimensione rootfs: $(du -sh "$T" 2>/dev/null | cut -f1)"

touch /var/hml-stage-packages
