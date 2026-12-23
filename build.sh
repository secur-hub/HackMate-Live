#!/bin/sh
# HackMate-Live — script principale di build.
#
# Produce una ISO ibrida (UEFI + Legacy BIOS, masterizzabile su CD o scrivibile
# su chiavetta USB) basata su Alpine Linux che all'avvio lancia HackMate.
#
# Come funziona, in breve:
#   1. scarica apk.static dal mirror Alpine e ne verifica la firma con le
#      chiavi pubbliche Alpine incluse in config/alpine-keys/;
#   2. crea un piccolo ambiente Alpine di build ("builder") dentro work/: in
#      questo modo l'host deve avere solo strumenti di base (curl o wget, tar,
#      openssl, chroot) e la build è identica su Debian, Ubuntu e Alpine;
#   3. dentro il builder esegue scripts/01..05, che creano il rootfs live in
#      /target, vi installano HackMate e generano la ISO.
#
# Uso: sudo ./build.sh [opzioni]      (./build.sh --help per l'elenco)

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)

usage() {
	cat <<EOF
Uso: sudo ./build.sh [opzioni]

Opzioni:
  --alpine-branch RAMO   ramo Alpine: latest-stable (default), v3.25, edge...
  --mirror URL           mirror Alpine (default: https://dl-cdn.alpinelinux.org/alpine)
  --hackmate-repo URL    repository git di HackMate
  --hackmate-ref REF     ramo o tag di HackMate da includere (default: main)
  --comp zstd|xz         compressione dello squashfs (default: zstd)
  --keymap LAYOUT        layout di tastiera predefinito (default: it)
  --work DIR             cartella di lavoro (default: ./work)
  --output FILE          percorso della ISO (default: ./iso/hackmate-live-VERSIONE-x86_64.iso)
  --resume               riusa il rootfs già costruito: riesegue solo la
                         configurazione (scripts/03..05). Utile mentre si
                         modificano rootfs-overlay/ o config/.
  --clean                elimina la cartella di lavoro ed esce
  -h, --help             mostra questo aiuto

Variabili d'ambiente utili:
  https_proxy / http_proxy   proxy da usare per i download
  SSL_CERT_FILE              bundle di CA aggiuntivo (proxy aziendali con TLS
                             intercettato). Viene usato solo durante la build
                             e NON finisce nella ISO.
EOF
}

die() {
	printf '\033[1;31mERRORE:\033[0m %s\n' "$*" >&2
	exit 1
}
log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

# --- Opzioni ----------------------------------------------------------------
WORK="$HERE/work"
OUTPUT=""
RESUME=no
DO_CLEAN=no

while [ $# -gt 0 ]; do
	case "$1" in
		--alpine-branch) ALPINE_BRANCH=$2; shift 2 ;;
		--mirror) ALPINE_MIRROR=$2; shift 2 ;;
		--hackmate-repo) HACKMATE_REPO=$2; shift 2 ;;
		--hackmate-ref) HACKMATE_REF=$2; shift 2 ;;
		--comp) SQUASHFS_COMP=$2; shift 2 ;;
		--keymap) DEFAULT_KEYMAP=$2; shift 2 ;;
		--work) WORK=$2; shift 2 ;;
		--output) OUTPUT=$2; shift 2 ;;
		--resume) RESUME=yes; shift ;;
		--clean) DO_CLEAN=yes; shift ;;
		-h | --help) usage; exit 0 ;;
		*) usage >&2; die "opzione sconosciuta: $1" ;;
	esac
done

# shellcheck source=config/build.conf
. "$HERE/config/build.conf"

case "$SQUASHFS_COMP" in zstd | xz) ;; *) die "--comp deve essere zstd oppure xz" ;; esac
case "$WORK" in /*) ;; *) WORK="$PWD/$WORK" ;; esac
case "$WORK" in *[[:space:]]*) die "la cartella di lavoro non può contenere spazi: $WORK" ;; esac
[ "$WORK" != / ] || die "cartella di lavoro non valida"

BUILDER="$WORK/builder"
DL="$WORK/dl"
APK_CACHE="$WORK/apk-cache"
OUTDIR="$HERE/iso"

# --- Montaggi ---------------------------------------------------------------
# Tutti i montaggi stanno sotto $BUILDER. Vengono smontati in ordine inverso
# leggendo /proc/mounts, così non resta nulla appeso anche se la build fallisce.
mounts_under_builder() {
	awk -v p="$BUILDER" '$2 == p || index($2, p "/") == 1 { print $2 }' /proc/mounts | sort -r
}

cleanup_mounts() {
	mounts_under_builder | while read -r m; do
		umount "$m" 2>/dev/null || umount -l "$m" 2>/dev/null || true
	done
}

remove_tree() {
	# Mai cancellare un albero con montaggi attivi: sotto $BUILDER viene
	# montato /dev dell'host.
	cleanup_mounts
	[ -z "$(mounts_under_builder)" ] || die "ci sono ancora montaggi attivi sotto $BUILDER: smontali a mano e riprova"
	rm -rf --one-file-system "$1"
}

[ "$(id -u)" = 0 ] || die "build.sh va eseguito come root (sudo ./build.sh)"

if [ "$DO_CLEAN" = yes ]; then
	if [ -d "$WORK" ]; then
		log "Elimino $WORK"
		remove_tree "$WORK"
	fi
	exit 0
fi

# --- Controlli sull'host ----------------------------------------------------
[ "$(uname -m)" = x86_64 ] || die "la build è supportata solo su host x86_64 (trovato: $(uname -m))"
for tool in tar gzip awk sed chroot mount umount openssl sha256sum; do
	command -v "$tool" >/dev/null 2>&1 || die "manca il comando '$tool' sull'host"
done
if command -v curl >/dev/null 2>&1; then
	fetch() { curl -fsSL --retry 3 --connect-timeout 20 -o "$2" "$1"; }
elif command -v wget >/dev/null 2>&1; then
	fetch() { wget -q -O "$2" "$1"; }
else
	die "serve curl oppure wget sull'host"
fi

trap 'cleanup_mounts' EXIT
trap 'exit 130' INT TERM

mkdir -p "$DL" "$APK_CACHE" "$OUTDIR"

# --- 1. Ramo Alpine ---------------------------------------------------------
if [ "$ALPINE_BRANCH" = latest-stable ]; then
	log "Cerco l'ultima versione stabile di Alpine"
	fetch "$ALPINE_MIRROR/latest-stable/releases/$ALPINE_ARCH/latest-releases.yaml" "$DL/latest-releases.yaml" \
		|| die "impossibile contattare il mirror Alpine ($ALPINE_MIRROR)"
	ver=$(sed -n 's/^ *version: *//p' "$DL/latest-releases.yaml" | head -n 1)
	[ -n "$ver" ] || die "non riesco a leggere la versione di Alpine dal mirror"
	ALPINE_BRANCH="v$(printf '%s' "$ver" | cut -d. -f1,2)"
fi
log "Alpine: $ALPINE_BRANCH ($ALPINE_ARCH) da $ALPINE_MIRROR"
REPO_MAIN="$ALPINE_MIRROR/$ALPINE_BRANCH/main"
REPO_COMMUNITY="$ALPINE_MIRROR/$ALPINE_BRANCH/community"

# --- 2. apk.static verificato -----------------------------------------------
bootstrap_apk_static() {
	log "Scarico apk-tools-static e ne verifico la firma"
	fetch "$REPO_MAIN/$ALPINE_ARCH/APKINDEX.tar.gz" "$DL/APKINDEX.tar.gz" \
		|| die "impossibile scaricare l'indice dei pacchetti Alpine"
	apkver=$(tar -xzf "$DL/APKINDEX.tar.gz" -O APKINDEX 2>/dev/null \
		| awk -v RS= -F'\n' '{ p = ""; v = ""; for (i = 1; i <= NF; i++) { if ($i == "P:apk-tools-static") p = 1; if ($i ~ /^V:/) v = substr($i, 3) } if (p) { print v; exit } }')
	[ -n "$apkver" ] || die "apk-tools-static non trovato nell'indice Alpine"
	fetch "$REPO_MAIN/$ALPINE_ARCH/apk-tools-static-$apkver.apk" "$DL/apk-tools-static.apk"
	rm -rf "$DL/apk-static"
	mkdir -p "$DL/apk-static"
	tar -xzf "$DL/apk-tools-static.apk" -C "$DL/apk-static" 2>/dev/null || true
	APK_STATIC="$DL/apk-static/sbin/apk.static"
	[ -f "$APK_STATIC" ] || die "apk.static non presente nel pacchetto scaricato"

	verified=no
	for key in "$HERE"/config/alpine-keys/*.pub; do
		name=$(basename "$key")
		for variant in "sha256:.SIGN.RSA.sha256.$name" "sha1:.SIGN.RSA.$name"; do
			algo=${variant%%:*}
			sig="$APK_STATIC${variant#*:}"
			[ -f "$sig" ] || continue
			if openssl dgst "-$algo" -verify "$key" -signature "$sig" "$APK_STATIC" >/dev/null 2>&1; then
				verified=yes
				break 2
			fi
		done
	done
	[ "$verified" = yes ] || die "firma di apk.static NON valida: download corrotto o mirror non affidabile"
	chmod +x "$APK_STATIC"
	log "apk.static $apkver: firma valida"
}

# --- 3. Ambiente di build ---------------------------------------------------
make_builder() {
	log "Creo l'ambiente di build Alpine in $BUILDER"
	remove_tree "$BUILDER"
	mkdir -p "$BUILDER"
	printf '%s\n%s\n' "$REPO_MAIN" "$REPO_COMMUNITY" >"$DL/repositories"
	"$APK_STATIC" --root "$BUILDER" --arch "$ALPINE_ARCH" --initdb --no-progress \
		--keys-dir "$HERE/config/alpine-keys" --repositories-file "$DL/repositories" \
		--cache-dir "$APK_CACHE" \
		add alpine-base apk-tools ca-certificates git curl unzip gcc \
		xorriso squashfs-tools grub grub-bios grub-efi grub-mkfont mtools \
		|| die "creazione dell'ambiente di build non riuscita"
	cp "$DL/repositories" "$BUILDER/etc/apk/repositories"
	cp "$HERE"/config/alpine-keys/*.pub "$BUILDER/etc/apk/keys/"
}

mount_builder() {
	mkdir -p "$BUILDER/proc" "$BUILDER/dev" "$BUILDER/src" "$BUILDER/out" "$BUILDER/cache/apk" "$BUILDER/target"
	mount -t proc proc "$BUILDER/proc"
	mount --bind /dev "$BUILDER/dev"
	mount --make-private "$BUILDER/dev"
	mount --bind "$HERE" "$BUILDER/src"
	mount -o remount,bind,ro "$BUILDER/src"
	mount --bind "$OUTDIR" "$BUILDER/out"
	mount --bind "$APK_CACHE" "$BUILDER/cache/apk"
	cat /etc/resolv.conf >"$BUILDER/etc/resolv.conf" 2>/dev/null || true
}

write_build_env() {
	# Variabili passate agli script che girano dentro il builder.
	envfile="$BUILDER/etc/hml-build.env"
	: >"$envfile"
	for var in HML_VERSION ALPINE_BRANCH ALPINE_ARCH HACKMATE_REPO HACKMATE_REF \
		SSDTTIME_REPO ISO_LABEL DEFAULT_KEYMAP SQUASHFS_COMP ISO_NAME BUILD_DATE HML_ASSIST_URL; do
		eval "val=\${$var}"
		case "$val" in *"'"*) die "il valore di $var non può contenere apici" ;; esac
		printf "%s='%s'\n" "$var" "$val" >>"$envfile"
	done
	# Proxy e CA aggiuntive: solo per la build, mai copiati in /target.
	for var in http_proxy https_proxy HTTP_PROXY HTTPS_PROXY no_proxy NO_PROXY; do
		eval "val=\${$var:-}"
		[ -n "$val" ] || continue
		case "$val" in *"'"*) continue ;; esac
		printf "export %s='%s'\n" "$var" "$val" >>"$envfile"
	done
	# Token di GitHub (facoltativo): solo per scaricare i kext in fase 2.
	if [ -n "${GITHUB_TOKEN:-}" ]; then
		case "$GITHUB_TOKEN" in *"'"*) ;; *) printf "export GITHUB_TOKEN='%s'\n" "$GITHUB_TOKEN" >>"$envfile" ;; esac
	fi
	if [ -n "${SSL_CERT_FILE:-}" ] && [ -f "$SSL_CERT_FILE" ]; then
		cat "$SSL_CERT_FILE" >"$BUILDER/etc/ssl/hml-build-ca.crt"
		{
			echo "export SSL_CERT_FILE=/etc/ssl/hml-build-ca.crt"
			echo "export CURL_CA_BUNDLE=/etc/ssl/hml-build-ca.crt"
			echo "export GIT_SSL_CAINFO=/etc/ssl/hml-build-ca.crt"
		} >>"$envfile"
	fi
}

run_stage() {
	log "Fase: $1"
	chroot "$BUILDER" /usr/bin/env -i \
		PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
		HOME=/root TERM=dumb \
		/bin/sh -eu "/src/scripts/$1" || die "la fase $1 è fallita"
}

# shellcheck disable=SC2034  # usata da write_build_env tramite eval
BUILD_DATE=$(date -u +%Y-%m-%d)
ISO_NAME="hackmate-live-$HML_VERSION-$ALPINE_ARCH.iso"

if [ "$RESUME" = yes ]; then
	if [ ! -f "$BUILDER/var/hml-stage-packages" ] || [ ! -f "$BUILDER/var/hml-stage-hackmate" ]; then
		die "--resume richiede una build completa precedente in $WORK"
	fi
	cleanup_mounts
	mount_builder
	write_build_env
else
	bootstrap_apk_static
	make_builder
	mount_builder
	write_build_env
	run_stage 01-install-packages.sh
	run_stage 02-install-hackmate.sh
fi
run_stage 03-configure-autostart.sh
run_stage 04-cleanup.sh
run_stage 05-make-iso.sh

cleanup_mounts

if [ -n "$OUTPUT" ]; then
	case "$OUTPUT" in /*) ;; *) OUTPUT="$PWD/$OUTPUT" ;; esac
	mkdir -p "$(dirname "$OUTPUT")"
	mv "$OUTDIR/$ISO_NAME" "$OUTPUT"
	(cd "$(dirname "$OUTPUT")" && sha256sum "$(basename "$OUTPUT")" >"$(basename "$OUTPUT").sha256")
	rm -f "$OUTDIR/$ISO_NAME.sha256"
else
	OUTPUT="$OUTDIR/$ISO_NAME"
fi

size_mb=$(($(wc -c <"$OUTPUT") / 1024 / 1024))
log "ISO pronta: $OUTPUT (${size_mb} MB)"
log "Prova rapida:  tests/qemu-boot.sh \"$OUTPUT\""
log "Su chiavetta:  vedi docs/come-usare.md"
