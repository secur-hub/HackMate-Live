#!/bin/sh
# «Chiavetta completa»: un'immagine da scrivere con balenaEtcher che contiene la live di HackMate-Live e, in una
# partizione in più (ext4, etichetta HML-MACOS27), macOS 27 già costruito con Anathema insieme a un piccolo Alpine con
# gli attrezzi per installarlo. Si avvia la chiavetta, parte Linux, la guida trova macOS 27 sulla chiavetta e lo
# installa sul disco che scegli (SSD, disco interno o esterno), senza Internet e senza area di lavoro sul disco fisso.
#
#   chiavetta-completa.sh ISO DATI IMMAGINE
#     ISO       la ISO di HackMate-Live (ibrida: si scrive così com'è all'inizio dell'immagine)
#     DATI      la cartella da mettere nella partizione: DATI/alpine (Alpine con gli attrezzi) e dentro
#               DATI/alpine/work/m27 (deb/pipe273.target.qcow2, stick/stick.img, credentials, target_uuid)
#     IMMAGINE  il file .img da creare
#
# Servono sgdisk e mkfs.ext4 (e2fsprogs con -d). Non monta nulla: il file system si crea direttamente nel file.
set -eu
ISO=$1; DATI=$2; IMG=$3
LABEL=HML-MACOS27
MIB=1048576
[ -f "$ISO" ] || { echo "manca la ISO: $ISO" >&2; exit 2; }
[ -f "$DATI/alpine/etc/alpine-release" ] || { echo "manca l'Alpine in $DATI/alpine" >&2; exit 2; }
[ -f "$DATI/alpine/work/m27/deb/pipe273.target.qcow2" ] && [ -f "$DATI/alpine/work/m27/stick/stick.img" ] \
	|| { echo "manca macOS 27 in $DATI/alpine/work/m27" >&2; exit 2; }

iso_bytes=$(stat -c %s "$ISO")
start=$(( (iso_bytes + MIB - 1) / MIB * MIB ))           # la partizione parte al primo MiB dopo la ISO
need=$(du -sb "$DATI" | cut -f1)
# spazio per i metadati di ext4 e per i registri delle installazioni: +3% e almeno 512 MiB in più
part=$(( (need + need * 3 / 100 + 512 * MIB + MIB - 1) / MIB * MIB ))
total=$(( start + part + MIB ))                           # 1 MiB in fondo per la copia della tabella GPT

rm -f "$IMG"
truncate -s "$total" "$IMG"
dd if="$ISO" of="$IMG" bs=4M conv=notrunc status=none
sgdisk -e "$IMG" >/dev/null                               # la tabella GPT della ISO ora arriva fino in fondo
n=$(sgdisk -p "$IMG" | awk '/^ +[0-9]+ /{n=$1} END{print n+1}')
sgdisk -n "$n:$((start / 512)):$(( (start + part) / 512 - 1 ))" -t "$n:8300" -c "$n:$LABEL" "$IMG" >/dev/null
mkfs.ext4 -q -F -m 0 -L "$LABEL" -d "$DATI" -E "offset=$start,nodiscard" "$IMG" "$((part / 1024))k"
sgdisk -v "$IMG" | tail -1
echo "immagine: $IMG ($((total / MIB)) MiB; partizione $n $LABEL da $((part / MIB)) MiB)"
