# shellcheck shell=sh
# Funzioni comuni agli script di build. Gli script girano DENTRO l'ambiente
# di build Alpine creato da build.sh: /src è il repository (sola lettura),
# /target è il rootfs del sistema live, /out è la cartella iso/.

# shellcheck source=/dev/null
. /etc/hml-build.env

T=/target
# shellcheck disable=SC2034
SRC=/src

log() { printf '\033[1;36m  ->\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m  !!\033[0m %s\n' "$*" >&2; }
die() {
	printf '\033[1;31m  ERRORE:\033[0m %s\n' "$*" >&2
	exit 1
}

mount_target() {
	mkdir -p "$T/proc" "$T/dev"
	mountpoint -q "$T/proc" || mount -t proc proc "$T/proc"
	mountpoint -q "$T/dev" || {
		mount --bind /dev "$T/dev"
		mount --make-private "$T/dev"
	}
}

umount_target() {
	for m in "$T/run" "$T/dev" "$T/proc"; do
		if mountpoint -q "$m"; then
			umount "$m" 2>/dev/null || umount -l "$m" 2>/dev/null || true
		fi
	done
}

# Esegue un comando dentro il rootfs live, con ambiente pulito.
in_target() {
	chroot "$T" /usr/bin/env -i \
		PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
		HOME=/root TERM=dumb LANG=C.UTF-8 "$@"
}

# apk che opera sul rootfs live usando indici, chiavi e cache del builder.
apk_target() {
	apk --root "$T" --keys-dir /etc/apk/keys --repositories-file /etc/apk/repositories \
		--cache-dir /cache/apk --no-progress "$@"
}

# Versione del kernel installato nel rootfs live (nome della cartella dei moduli).
kernel_version() {
	for d in "$T"/lib/modules/*/; do
		[ -d "$d" ] || continue
		basename "$d"
		return 0
	done
	die "nessun kernel installato in $T"
}
