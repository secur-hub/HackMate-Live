#!/bin/sh
# Fase 4 — alleggerisce il rootfs: toglie ciò che in un sistema live per
# HackMate non serve (documentazione, driver e firmware irrilevanti).
set -eu
. /src/scripts/lib.sh
trap umount_target EXIT
mount_target

kver=$(kernel_version)
before=$(du -sm "$T" 2>/dev/null | cut -f1)

# Rimuove percorsi relativi a /target (mai percorsi dell'ambiente di build).
prune() {
	for rel in "$@"; do
		case "$rel" in "" | / | /..* | *..*) die "percorso non valido da rimuovere: '$rel'" ;; esac
		rm -rf "${T:?}/${rel#/}"
	done
}

log "Documentazione, cache e file di sviluppo"
prune usr/share/man usr/share/doc usr/share/info usr/share/gtk-doc usr/include \
	usr/lib/pkgconfig usr/share/pkgconfig usr/lib/cmake usr/share/aclocal root/.cache
find "${T:?}/var/cache/apk" "${T:?}/tmp" -mindepth 1 -maxdepth 1 -exec rm -rf {} + 2>/dev/null || true
find "$T/usr/lib" -name '*.a' -delete 2>/dev/null || true

# Il kernel sta sulla ISO, non serve dentro lo squashfs: lo mettiamo da
# parte per la fase 5 e svuotiamo /boot.
mkdir -p /var/hml-boot/fonts
if [ -f "$T/boot/vmlinuz-lts" ]; then
	cp "$T/boot/vmlinuz-lts" /var/hml-boot/vmlinuz
fi
[ -f /var/hml-boot/vmlinuz ] || die "kernel (vmlinuz-lts) non trovato"
find "${T:?}/boot" -mindepth 1 -maxdepth 1 -exec rm -rf {} + 2>/dev/null || true

log "Python: moduli di test e strumenti non usati"
for pydir in "$T"/usr/lib/python3.*; do
	[ -d "$pydir" ] || continue
	for sub in test idlelib turtledemo tkinter lib2to3 pydoc_data; do
		rm -rf "${pydir:?}/$sub"
	done
done

log "Caratteri: solo DejaVu Sans Mono (grafica) e Terminus 16/22/32 (console)"
if [ -f "$T/usr/share/fonts/dejavu/DejaVuSansMono.ttf" ]; then
	# La fase 5 usa questi file per il menu di avvio.
	cp "$T/usr/share/fonts/dejavu/DejaVuSansMono.ttf" \
		"$T/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf" /var/hml-boot/fonts/
	# DejaVu Sans (normale e grassetto) resta per la pagina dell'installatore grafico
	find "$T/usr/share/fonts/dejavu" -type f ! -name 'DejaVuSansMono*' ! -name 'DejaVuSans.ttf' \
		! -name 'DejaVuSans-Bold.ttf' -delete
fi
[ -f /var/hml-boot/fonts/DejaVuSansMono.ttf ] || die "carattere DejaVu Sans Mono non trovato"
if [ -d "$T/usr/share/consolefonts" ]; then
	find "$T/usr/share/consolefonts" -type f ! -name 'ter-v16n.psf.gz' \
		! -name 'ter-v22n.psf.gz' ! -name 'ter-v32n.psf.gz' -delete
fi
prune usr/share/fonts/terminus usr/share/fonts/misc
in_target fc-cache -f >/dev/null 2>&1 || true

# Nota su Mesa/LLVM: cage e foot disegnano via software (pixman) e non usano
# mai i driver 3D, ma libEGL di Mesa dipende da libgallium e questa da libLLVM
# già al caricamento: non si possono togliere senza rompere l'avvio grafico.
# Sono circa 220 MB non compressi (50-60 MB nella ISO). Verifica di integrità:
if in_target sh -c 'ldd /usr/bin/cage; ldd /usr/bin/foot' 2>&1 | grep -qi 'not found\|error'; then
	in_target sh -c 'ldd /usr/bin/cage; ldd /usr/bin/foot' 2>&1 | grep -i 'not found\|error' >&2
	die "cage/foot hanno dipendenze mancanti"
fi

# La configurazione del terminale deve essere valida per QUESTA versione di
# foot (i nomi delle sezioni cambiano tra una versione e l'altra).
# installatore grafico: il motore web deve aprirsi (senza schermo basta caricare i moduli); se no la live va lo stesso
if [ -e "$T/usr/local/bin/hml-installatore-grafico" ] && ! in_target python3 -c \
	"import gi; gi.require_version('Gtk', '3.0'); gi.require_version('WebKit2', '4.1'); from gi.repository import WebKit2" \
	>/dev/null 2>&1; then
	warn "WebKitGTK non si carica: tolgo l'installatore grafico (resta la guida testuale)"
	rm -f "$T/usr/local/bin/hml-installatore-grafico"
fi

sed 's/@FONTPX@/16/' "$T/etc/hackmate-live/foot.ini" >"$T/tmp/foot-check.ini"
in_target foot --check-config --config=/tmp/foot-check.ini || die "foot.ini non valido per questa versione di foot"
rm -f "${T:?}/tmp/foot-check.ini"

# --- Firmware -------------------------------------------------------------
# Restano solo i firmware di rete (cavo e Wi-Fi). Via Bluetooth, audio DSP,
# fotocamere, acceleratori e schede di rete da server.
log "Firmware: tengo solo quello delle schede di rete"
fw="$T/lib/firmware"
if [ -d "$fw/intel" ]; then
	for d in "$fw"/intel/*; do
		[ -e "$d" ] || continue
		case "$(basename "$d")" in
			iwlwifi*) ;;
			*) rm -rf "${d:?}" ;;
		esac
	done
fi
find "$fw" -type f \( -name 'ibt-*' -o -name 'BT_RAM_CODE*' -o -name 'BCM-*.hcd*' \
	-o -name 'BCM4*.hcd*' -o -name 'mt8*' \) -delete 2>/dev/null || true
prune lib/firmware/dell lib/firmware/LENOVO lib/firmware/synaptics \
	lib/firmware/rtl_bt lib/firmware/mediatek/sof lib/firmware/mediatek/sof-tplg \
	lib/firmware/mediatek/mt8173 lib/firmware/mediatek/mt8183 lib/firmware/mediatek/mt8186 \
	lib/firmware/mediatek/mt8188 lib/firmware/mediatek/mt8192 lib/firmware/mediatek/mt8195 \
	lib/firmware/mediatek/mt8196
find "$fw" -type d -empty -delete 2>/dev/null || true

# --- Moduli del kernel ------------------------------------------------------
# Via i sottosistemi che non servono a questo scopo. I driver video "veri"
# di AMD/NVIDIA richiedono firmware che non includiamo: il sistema usa lo
# schermo preparato dal firmware (simpledrm), che funziona ovunque.
log "Moduli del kernel: rimuovo i sottosistemi non necessari"
k="lib/modules/$kver/kernel"
prune "$k/drivers/media" "$k/drivers/infiniband" "$k/drivers/isdn" "$k/drivers/iio" \
	"$k/drivers/staging/media" "$k/drivers/gpu/drm/amd" "$k/drivers/gpu/drm/nouveau" \
	"$k/drivers/gpu/drm/radeon" "$k/drivers/gpu/drm/xe" "$k/sound/soc" \
	"$k/drivers/net/ethernet/mellanox" "$k/drivers/net/ethernet/chelsio" \
	"$k/drivers/net/ethernet/netronome" "$k/drivers/net/ethernet/qlogic" \
	"$k/drivers/net/ethernet/sfc" "$k/drivers/net/ethernet/huawei" \
	"$k/drivers/target" "$k/drivers/scsi/lpfc" "$k/drivers/scsi/qla2xxx" \
	"$k/drivers/scsi/qla4xxx" "$k/drivers/scsi/bfa" "$k/drivers/comedi" \
	"$k/fs/ocfs2" "$k/fs/gfs2" "$k/fs/ceph" "$k/fs/afs" "$k/fs/nfsd" "$k/fs/smb" \
	"$k/fs/xfs" "$k/fs/btrfs" "$k/fs/f2fs" "$k/fs/jfs" "$k/fs/ubifs" \
	"$k/net/ceph" "$k/net/sunrpc" "$k/net/tipc" "$k/net/sctp" "$k/net/openvswitch"
# Collegamento al kernel in /boot, ora non più valido.
rm -f "${T:?}/lib/modules/$kver/vmlinuz"
in_target depmod "$kver"

log "Precompilo i sorgenti Python (avvio più rapido)"
in_target python3 -m compileall -q /opt/hackmate/src /usr/local/lib/hackmate-live >/dev/null 2>&1 || true

# OpenRC a ogni avvio ricalcola le dipendenze tra i servizi ("Caching service
# dependencies"): su un sistema live il risultato è sempre lo stesso, quindi
# lo calcoliamo qui una volta. All'avvio init.sh copia /var/cache/rc in /run/openrc.
# Deve restare l'ultima operazione che tocca /etc/init.d e /etc/conf.d.
log "Precalcolo le dipendenze dei servizi OpenRC"
mount -t tmpfs tmpfs "$T/run"
if in_target rc-update -u >/dev/null 2>&1 && [ -s "$T/run/openrc/deptree" ]; then
	mkdir -p "$T/var/cache/rc"
	cp -p "$T/run/openrc/deptree" "$T/var/cache/rc/"
	[ -f "$T/run/openrc/depconfig" ] && cp -p "$T/run/openrc/depconfig" "$T/var/cache/rc/"
else
	warn "cache delle dipendenze OpenRC non generata (l'avvio sarà solo un po' più lento)"
fi
umount "$T/run"

after=$(du -sm "$T" 2>/dev/null | cut -f1)
log "Rootfs: ${before} MB -> ${after} MB"
