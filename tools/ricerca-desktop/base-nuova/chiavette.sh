#!/usr/bin/env bash
# Le chiavette USB finte della prova: FAT32, exFAT, HFS+ semplice (senza diario) e NTFS, ognuna con un file da leggere.
#   sudo chiavette.sh crea CARTELLA                  le fa (NOME.raw) e scrive CARTELLA/attese («NOME sha256»)
#   sudo chiavette.sh guarda CARTELLA [SERIALE]      dopo macOS: file di prima e scritto.bin riletti da Linux, controllo del
#                                                    volume; con SERIALE confronta con le righe «HMLBN IMPRONTA»
# Con GRUPPO=dischi: HMLMBR (FAT32 pulita con tabella MBR), HMLEXFAT e HMLFATSP (FAT32 sana, con il segno di una chiavetta non espulsa).
#   sudo chiavette.sh dmg CARTELLA                   HMLDMGH.dmg (HFS+) e HMLDMGF.dmg (FAT), compressi, con un file da leggere
# Con GRUPPO=accese: HMLFATG (FAT32 pulita con tabella GPT, come quella della run 52554812438).
# Se Linux qui non sa aprire HFS+, il file di partenza manca (attese non ne parla) e resta il controllo di fsck.hfsplus.
set -uo pipefail
C=${2:?serve la cartella}; M=$(mktemp -d); L=
case ${GRUPPO:-pulite} in dischi) NOMI="HMLMBR HMLEXFAT HMLFATSP" ;; porte) NOMI=HMLFAT ;; accese) NOMI=HMLFATG ;; *) NOMI="HMLFAT HMLEXFAT HMLHFS HMLNTFS" ;; esac
QUI=$(cd "$(dirname "$0")" && pwd)
fine() { mountpoint -q "$M" && umount "$M"; [ -z "$L" ] || losetup -d "$L"; L=; }
trap 'fine; rmdir "$M"' EXIT
apri() { L=$(losetup -P --find --show "$C/$1.raw") || return 1; udevadm settle || true; [ -b "${L}p1" ]; }
monta() { # monta NOME ro|rw
  case $1 in HMLEX*) t=exfat ;; HMLHFS) t=hfsplus ;; HMLNTFS) t=ntfs-3g ;; *) t=vfat ;; esac
  mount -t $t -o "$2" "${L}p1" "$M" 2>"$C/err"; }
sha() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
case ${1:-} in
crea)
  : >"$C/attese"
  for n in $NOMI; do
    f=$C/$n.raw; rm -f "$f"; truncate -s 1G "$f"
    case $n in HMLHFS) tipo=af00 ;; *) tipo=0700 ;; esac
    case $n in
    HMLMBR) echo '2048,,c' | sfdisk -q --label dos "$f" ;;
    *) sgdisk -n 1:2048:0 -t 1:$tipo "$f" >/dev/null ;;
    esac; apri $n || { echo "$n: la partizione non si vede"; exit 1; }
    case $n in
    HMLEX*) mkfs.exfat -L $n "${L}p1" ;; HMLFAT*|HMLMBR) mkfs.vfat -F 32 -n $n "${L}p1" ;;
    HMLHFS) mkfs.hfsplus -v $n "${L}p1" ;; HMLNTFS) mkntfs -Q -q -L $n "${L}p1" ;; esac >"$C/err" 2>&1 || { cat "$C/err"; exit 1; }
    head -c 8388608 /dev/urandom >"$C/leggi.bin"
    if monta $n rw && cp "$C/leggi.bin" "$M/leggi.bin" 2>>"$C/err" && sync; then echo "$n $(sha "$C/leggi.bin")" >>"$C/attese"; echo "$n: pronta, con il file da leggere"
    else echo "$n: pronta, senza file di partenza: $(tr '\n' ' ' <"$C/err" | cut -c1-160)"; [ $n = HMLHFS ] || exit 1; fi
    mountpoint -q "$M" && umount "$M"
    case $n in *SP) python3 -I "$QUI/sporca.py" segna "${L}p1" || exit 1 ;; esac
    sync; fine
  done
  [ ! -f "$C/HMLNTFS.raw" ] || sha "$C/HMLNTFS.raw" >"$C/ntfs-prima" ;;
guarda)
  rc=0
  if [ "${GRUPPO:-}" = dischi ]; then      # qui conta che nessuno abbia rovinato i file; il segno si dice e basta
    for n in $NOMI; do
      apri $n || { rc=1; fine; continue; }
      echo "$n dopo: $(python3 -I "$QUI/sporca.py" guarda "${L}p1")"
      if monta $n ro && [ "$(sha "$M/leggi.bin")" = "$(awk -v n=$n '$1 == n {print $2}' "$C/attese")" ]; then echo "ESITO $n file di prima intatto SI"
      else echo "ESITO $n file di prima intatto NO"; rc=1; fi
      fine
    done; exit $rc
  fi
  for n in HMLFAT HMLEXFAT HMLHFS; do
    apri $n || { rc=1; continue; }
    case $n in HMLFAT) fsck.fat -n "${L}p1" ;; HMLEXFAT) fsck.exfat -n "${L}p1" ;; HMLHFS) fsck.hfsplus -n -f "${L}p1" ;; esac >"$C/err" 2>&1 \
      && echo "ESITO $n volume in ordine SI" || { echo "ESITO $n volume in ordine NO"; tail -5 "$C/err"; rc=1; }
    if monta $n ro; then
      a=$(awk -v n=$n '$1 == n {print $2}' "$C/attese"); [ -z "$a" ] || { [ "$(sha "$M/leggi.bin")" = "$a" ] && echo "ESITO $n file di prima intatto SI" || { echo "ESITO $n file di prima intatto NO"; rc=1; }; }
      if [ -n "${3:-}" ]; then
        a=$(tr -d '\r' <"$3" | grep -aoE "HMLBN IMPRONTA $n [0-9a-f]{64}$" | tail -1 | awk '{print $NF}')      # intera: il kernel può spezzare la riga
        if [ -n "$a" ] && [ "$(sha "$M/scritto.bin")" = "$a" ]; then echo "ESITO $n file di macOS letto da Linux SI"; else echo "ESITO $n file di macOS letto da Linux NO (attesa ${a:-non letta}, qui $(sha "$M/scritto.bin"))"; rc=1; fi
      fi
    else echo "$n: Linux qui non la apre, niente rilettura"; [ $n = HMLHFS ] || rc=1; fi
    fine
  done
  [ "$(sha "$C/HMLNTFS.raw")" = "$(cat "$C/ntfs-prima")" ] && echo "ESITO HMLNTFS non toccata SI" || echo "ESITO HMLNTFS non toccata NO"
  exit $rc ;;
dmg)
  : >"$C/attese"; head -c 3000000 /dev/urandom >"$C/leggi.bin"
  for n in HMLDMGH HMLDMGF; do
    truncate -s 48M "$C/$n.volume"
    case $n in HMLDMGH) t=hfsplus; mkfs.hfsplus -v $n "$C/$n.volume" ;; *) t=vfat; mkfs.vfat -n $n "$C/$n.volume" ;; esac >"$C/err" 2>&1 || { cat "$C/err"; exit 1; }
    if mount -t $t -o loop,rw "$C/$n.volume" "$M" 2>"$C/err" && cp "$C/leggi.bin" "$M/leggi.bin" 2>>"$C/err" && sync; then echo "$n $(sha "$C/leggi.bin")" >>"$C/attese"
    else echo "$n: vuoto ($(tr '\n' ' ' <"$C/err" | cut -c1-160))"; [ $t = hfsplus ] || exit 1; fi
    ! mountpoint -q "$M" || umount "$M"
    python3 -I "$QUI/fai-dmg.py" "$C/$n.volume" "$C/$n.dmg" || exit 1
    echo "$n.dmg: $(stat -c %s "$C/$n.dmg") byte"
  done ;;
*) echo "chiavette.sh crea|guarda|dmg CARTELLA (GRUPPO=dischi)"; exit 2 ;;
esac
