#!/bin/sh
# HackMate: correzione di Meteo per la grafica Intel con Metal (HMLMetalAdattatore con i ripieghi delle texture accesi).
# Da lanciare come root nella shell della live (F9), dalla cartella del kit sulla chiavetta:
#     sh hml-meteo.sh applica      salva l'adattatore di adesso nel kit e mette quello nuovo nel disco di macOS
#     sh hml-meteo.sh ripristina   rimette l'adattatore salvato
#     sh hml-meteo.sh stato        dice quale adattatore c'è nel disco di macOS
# Cambia un solo file nel volume M27 del disco di macOS: /usr/lib/HMLMetalAdattatore.dylib (un file nostro, non di
# Apple), con anathema-media apfs-edit della chiavetta completa (ogni scrittura è una transazione: se si interrompe il
# volume resta com'era). La lista di fiducia non si tocca: l'adattatore non c'è mai stato (è firmato ad hoc e lo
# carica il driver Metal). Variabili per le prove: HML_DISCO (il disco, es. /dev/sda), HML_AM (anathema-media
# eseguibile così com'è, senza chroot).
set -eu
KIT=$(cd "$(dirname "$0")" && pwd)
NUOVO=$KIT/HMLMetalAdattatore.dylib
ORIG=$KIT/originale-HMLMetalAdattatore.dylib
F=/usr/lib/HMLMetalAdattatore.dylib
die() { echo "ERRORE: $*" >&2; exit 1; }
sha() { sha256sum "$1" | cut -c1-64; }
[ "$(id -u)" = 0 ] || die "serve root (nella shell della live lo si è già)"
case ${1:-} in applica|ripristina|stato) ;; *) sed -n '2,7p' "$0"; exit 2 ;; esac
[ "$(sha "$NUOVO")" = "$(cut -c1-64 "$KIT/HMLMetalAdattatore.dylib.sha256")" ] || die "l'adattatore del kit non ha l'impronta giusta: ricopia il kit"

# anathema-media: quello passato, oppure quello della chiavetta completa (partizione HML-MACOS27, Alpine con gli attrezzi)
if [ -n "${HML_AM:-}" ]; then
	am() { "$HML_AM" apfs-edit "$@"; }; TMP=$(mktemp -d); DENTRO=$TMP
else
	P=$(blkid -L HML-MACOS27 2>/dev/null || findfs LABEL=HML-MACOS27 2>/dev/null || true); [ -n "$P" ] || die "manca la partizione HML-MACOS27 della chiavetta completa"
	R=$(awk -v p="$P" '$1 == p {print $2; exit}' /proc/mounts)
	if [ -z "$R" ]; then R=/mnt/hml-kit-meteo; mkdir -p $R; mount -t ext4 "$P" $R; fi
	A=$R/alpine; [ -x $A/work/metal/anathema-media ] || die "manca anathema-media nella chiavetta completa ($A/work/metal)"
	grep -q " $A/dev " /proc/mounts || mount --rbind /dev $A/dev
	am() { env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin chroot "$A" /work/metal/anathema-media apfs-edit "$@"; }
	TMP=$A/work/.kit-meteo; DENTRO=/work/.kit-meteo; rm -rf "$TMP"; mkdir -p "$TMP"
fi
trap 'rm -rf "$TMP"' EXIT
# quale chiavetta: la versione di Anathema con cui è fatta (1.12 = d7a1104, 1.13 = 0.1.5, 070cf06)
V=${A:-}/work/m27/corredo/anathema; [ -f "$V" ] || V=/work/m27/corredo/anathema
rev=$(head -n1 "$V" 2>/dev/null | cut -c1-7)
case $rev in d7a1104) qv="HackMate 1.12 (Anathema d7a1104)" ;; 070cf06) qv="HackMate 1.13 (Anathema 0.1.5, 070cf06)" ;; "") qv="sconosciuta (manca $V)" ;; *) qv="Anathema $rev" ;; esac
echo "chiavetta: $qv"

# il disco di macOS: la prima partizione con un volume M27 che apfs-edit può cambiare
dove=
for d in ${HML_DISCO:-$(lsblk -dnpo NAME,TYPE | awk '$2 == "disk" {print $1}')}; do
	for n in 1 2 3 4 5 6; do
		r=$(am "$d@p$n" 2>&1 || true)
		if echo "$r" | grep -q M27; then
			echo "$r" | grep -q 'not editable' && { echo "$d@p$n: volume M27 non modificabile: $(echo "$r" | grep 'not editable')"; continue; }
			dove=$d@p$n; break 2
		fi
	done
done
[ -n "$dove" ] || die "nessun disco con macOS 27 (volume M27) modificabile: macOS va spento bene prima (non sospeso)"
echo "disco di macOS: $dove"
am "$dove" --volume M27 get $F --out "$DENTRO/adesso" >/dev/null || die "nel disco non c'è $F (Metal non era installato?)"
ADESSO=$(sha "$TMP/adesso")
echo "adattatore nel disco: $ADESSO"
case $1 in
stato) [ "$ADESSO" = "$(sha "$NUOVO")" ] && echo "è quello del kit (correzione applicata)" || echo "non è quello del kit" ;;
applica)
	[ "$ADESSO" != "$(sha "$NUOVO")" ] || { echo "la correzione c'è già"; exit 0; }
	[ -f "$ORIG" ] || { cp "$TMP/adesso" "$ORIG"; sha "$ORIG" > "$ORIG.sha256"; echo "originale salvato: $ORIG"; }
	cp "$NUOVO" "$TMP/nuovo"
	am "$dove" --volume M27 put $F --from "$DENTRO/nuovo" --mode 755 --owner 0:0 | tail -2
	am "$dove" --volume M27 get $F --out "$DENTRO/dopo" >/dev/null
	[ "$(sha "$TMP/dopo")" = "$(sha "$NUOVO")" ] || die "dopo la scrittura l'impronta non torna: rilancia «sh hml-meteo.sh ripristina»"
	echo "FATTO: correzione applicata, impronta $(sha "$NUOVO"). Riavvia macOS." ;;
ripristina)
	[ -f "$ORIG" ] || die "nel kit non c'è l'originale salvato ($ORIG)"
	[ "$(sha "$ORIG")" = "$(cut -c1-64 "$ORIG.sha256")" ] || die "l'originale salvato non ha l'impronta giusta"
	cp "$ORIG" "$TMP/nuovo"
	am "$dove" --volume M27 put $F --from "$DENTRO/nuovo" --mode 755 --owner 0:0 | tail -2
	am "$dove" --volume M27 get $F --out "$DENTRO/dopo" >/dev/null
	[ "$(sha "$TMP/dopo")" = "$(sha "$ORIG")" ] || die "dopo la scrittura l'impronta non torna"
	echo "FATTO: adattatore originale rimesso, impronta $(sha "$ORIG"). Riavvia macOS." ;;
esac
