#!/bin/sh
# Fase 2 — scarica HackMate in /opt/hackmate, verifica le dipendenze Python
# dichiarate dal progetto e prepara SSDTTime con l'iasl nativo.
set -eu
. /src/scripts/lib.sh
trap umount_target EXIT
mount_target

dest="${T:?}/opt/hackmate"
log "Clono HackMate ($HACKMATE_REPO @ $HACKMATE_REF)"
rm -rf "$dest"
mkdir -p "$T/opt"
# Clone "sparse": serve solo src/ (niente GUI Flutter, sito, ecc.). La
# cartella .git resta perché all'avvio HackMate-Live aggiorna HackMate con git.
git clone --quiet --depth 1 --branch "$HACKMATE_REF" --filter=blob:none --sparse \
	"$HACKMATE_REPO" "$dest" || die "clone di HackMate non riuscito"
git -C "$dest" sparse-checkout set src >/dev/null
[ -f "$dest/src/hackmate.py" ] || die "src/hackmate.py non trovato nel repository di HackMate"

sha=$(git -C "$dest" rev-parse HEAD)
# L'updater di HackMate confronta questo file con l'ultimo commit remoto.
printf '%s' "$sha" >"$dest/src/.version"
log "HackMate: commit $sha"

mkdir -p "$T/etc/hackmate-live"
cat >"$T/etc/hackmate-live/hackmate.conf" <<CONF
# Sorgente di HackMate usata per l'aggiornamento automatico all'avvio.
HACKMATE_REPO='$HACKMATE_REPO'
HACKMATE_REF='$HACKMATE_REF'
HACKMATE_BUILD_COMMIT='$sha'
CONF

# --- Dipendenze Python ------------------------------------------------------
# HackMate dichiara le dipendenze in setup.py (lista DEPENDENCIES). Le
# soddisfiamo con i pacchetti Alpine; solo se la versione Alpine non rientra
# nei vincoli si ripiega su pip.
log "Verifico le dipendenze Python dichiarate da HackMate"
cp "$SRC/rootfs-overlay/usr/local/lib/hackmate-live/check_deps.py" "$T/tmp/hml-check-deps.py"
missing=$(in_target python3 /tmp/hml-check-deps.py /opt/hackmate/setup.py) \
	|| die "controllo delle dipendenze non riuscito"
rm -f "$T/tmp/hml-check-deps.py"
if [ -n "$missing" ]; then
	warn "I pacchetti Alpine non soddisfano: $(echo "$missing" | tr '\n' ' ') — uso pip"
	apk_target add py3-pip
	ca_args=""
	if [ -n "${SSL_CERT_FILE:-}" ] && [ -f "$SSL_CERT_FILE" ]; then
		cp "$SSL_CERT_FILE" "$T/tmp/hml-build-ca.crt"
		ca_args="--cert /tmp/hml-build-ca.crt"
	fi
	echo "$missing" | while IFS= read -r spec; do
		[ -n "$spec" ] || continue
		# shellcheck disable=SC2086
		chroot "$T" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root \
			${https_proxy:+https_proxy="$https_proxy"} ${HTTPS_PROXY:+HTTPS_PROXY="$HTTPS_PROXY"} \
			python3 -m pip install --quiet --no-cache-dir --break-system-packages \
			--root-user-action=ignore $ca_args "$spec" || die "pip install $spec non riuscito"
	done
	rm -f "$T/tmp/hml-build-ca.crt"
else
	log "Dipendenze soddisfatte dai pacchetti Alpine"
fi
in_target python3 -c 'import textual, sys; print("  textual", textual.__version__, "- python", sys.version.split()[0])'

# --- SSDTTime con iasl nativo -----------------------------------------------
# HackMate scarica SSDTTime in ~/.hackmate/cache/ssdttime e SSDTTime scarica a
# sua volta un iasl precompilato per glibc, che su Alpine (musl) non parte.
# Lo prepariamo qui nello stesso identico layout, con l'iasl del pacchetto Alpine.
ssdt_dir="${T:?}/root/.hackmate/cache/ssdttime"
log "Preparo SSDTTime con iasl nativo"
rm -rf "$ssdt_dir"
mkdir -p "$(dirname "$ssdt_dir")"
if git clone --quiet --depth 1 "$SSDTTIME_REPO" "$ssdt_dir"; then
	[ -f "$ssdt_dir/SSDTTime.py" ] || die "repository SSDTTime inatteso"
	rm -rf "$ssdt_dir/.git" "$ssdt_dir/.github"
	[ -x "$T/usr/bin/iasl" ] || die "iasl non installato nel rootfs"
	ln -sf /usr/bin/iasl "$ssdt_dir/Scripts/iasl-stable"
	ln -sf /usr/bin/iasl "$ssdt_dir/Scripts/iasl-legacy"
	in_target /usr/bin/iasl -v 2>&1 | grep -i 'version' | head -n 1 | sed 's/^/     /'
else
	warn "SSDTTime non scaricabile ora: HackMate proverà a scaricarlo all'uso"
	rm -rf "$ssdt_dir"
fi

# --- Kext e OpenCore già nella cache ------------------------------------------
# HackMate scarica kext e OpenCore da GitHub a ogni installazione: se la rete
# cade a metà, o GitHub risponde "rate limit" (60 richieste l'ora senza
# account), l'EFI resta senza kext. Li mettiamo già nella cache di HackMate,
# con le sue stesse funzioni: all'uso HackMate prova comunque l'ultima
# versione online e, se non ci riesce, ripiega da solo su questi file.
log "Metto nella cache di HackMate i kext e OpenCore"
cp "$SRC/scripts/semina-kext.py" "$T/tmp/hml-semina-kext.py"
# Il rootfs live non ha ancora un resolv.conf suo: per questo solo passo usa
# quello dell'ambiente di build, poi rimette le cose come erano.
resolv_saved=no
if [ -e "$T/etc/resolv.conf" ] || [ -L "$T/etc/resolv.conf" ]; then
	mv "$T/etc/resolv.conf" "$T/etc/resolv.conf.hml-build"
	resolv_saved=yes
fi
cp /etc/resolv.conf "$T/etc/resolv.conf" 2>/dev/null || true
ca_env=""
if [ -n "${SSL_CERT_FILE:-}" ] && [ -f "$SSL_CERT_FILE" ]; then
	cp "$SSL_CERT_FILE" "$T/tmp/hml-build-ca.crt"
	ca_env="SSL_CERT_FILE=/tmp/hml-build-ca.crt"
fi
# Il token (se c'è) alza il limite di GitHub a 5000 richieste l'ora: vive solo
# nell'ambiente di questo comando, mai su disco nel sistema live.
# shellcheck disable=SC2086
chroot "$T" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root $ca_env \
	${GITHUB_TOKEN:+GITHUB_TOKEN="$GITHUB_TOKEN"} \
	${https_proxy:+https_proxy="$https_proxy"} ${HTTPS_PROXY:+HTTPS_PROXY="$HTTPS_PROXY"} \
	python3 /tmp/hml-semina-kext.py /opt/hackmate/src \
	|| warn "cache dei kext non completa: HackMate scaricherà il resto all'uso"

# Kext storici che HackMate non sa più scaricare (fonti originali sparite): finiscono nella cartella kext-extra,
# dentro la live e sulla chiavetta (fase 5), da copiare a mano se servono. Ognuno con la sua impronta controllata.
log "Kext extra (storici, da usare a mano)"
cp "$SRC/scripts/kext-extra.py" "$T/tmp/hml-kext-extra.py"
cp "$SRC/config/kext-extra.json" "$T/tmp/hml-kext-extra.json"
rm -rf "$T/usr/share/hackmate-live/kext-extra"
# shellcheck disable=SC2086
chroot "$T" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root $ca_env \
	${https_proxy:+https_proxy="$https_proxy"} ${HTTPS_PROXY:+HTTPS_PROXY="$HTTPS_PROXY"} \
	python3 /tmp/hml-kext-extra.py /tmp/hml-kext-extra.json /usr/share/hackmate-live/kext-extra \
	|| warn "kext extra non preparati"
rm -f "$T/tmp/hml-kext-extra.py" "$T/tmp/hml-kext-extra.json"

# itlwm giusto per le correzioni automatiche della chiavetta (hmlcorrezioni.py): così non serve Internet per usarlo.
log "Driver Wi-Fi Intel per le correzioni automatiche"
rm -rf "$T/tmp/hml-lib" "$T/usr/share/hackmate-live/kext-correzioni"
cp -r "$SRC/rootfs-overlay/usr/local/lib/hackmate-live" "$T/tmp/hml-lib"
cp "$SRC/scripts/scorta-itlwm.py" "$T/tmp/hml-scorta-itlwm.py"
# shellcheck disable=SC2086
chroot "$T" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root $ca_env \
	${https_proxy:+https_proxy="$https_proxy"} ${HTTPS_PROXY:+HTTPS_PROXY="$HTTPS_PROXY"} \
	python3 /tmp/hml-scorta-itlwm.py /tmp/hml-lib /usr/share/hackmate-live/kext-correzioni \
	|| warn "itlwm non preparato: la guida lo scaricherà all'uso"
rm -rf "$T/tmp/hml-lib" "$T/tmp/hml-scorta-itlwm.py"
rm -f "$T/tmp/hml-semina-kext.py" "$T/tmp/hml-build-ca.crt" "$T/etc/resolv.conf"
[ "$resolv_saved" = no ] || mv "$T/etc/resolv.conf.hml-build" "$T/etc/resolv.conf"
rm -rf "$T/root/.hackmate/cache/hackmate_kexts_"* 2>/dev/null || true

touch /var/hml-stage-hackmate
