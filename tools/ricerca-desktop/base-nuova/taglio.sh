#!/usr/bin/env bash
# Corrente tolta mentre il caricatore scrive \anathema\usbseen.txt: la partizione EFI e tutti gli altri file devono restare
# sani. Ogni taglio parte dalla stessa partizione in ordine. Vuole root. Solo file finti, niente macOS.
#   taglio.sh base DISCO CARTELLA [SEEN]     (con SEEN come usbseen.txt di prima) copia la partizione EFI, la mette in ordine e ne prende le impronte
#   taglio.sh rimetti DISCO CARTELLA         rimette nel disco la partizione di partenza
#   taglio.sh controlla DISCO CARTELLA NOME  dopo un taglio: esce con 1 se la FAT o un altro file sono rovinati
#   taglio.sh stato IMMAGINE CARTELLA        lo stesso controllo su una partizione sola (passi.py)
#   taglio.sh attrezzo DISCO CARTELLA        il controllo stesso: due danni messi apposta si devono vedere
# Possono cambiare solo usbseen.txt e i registri (*.log), che il caricatore scrive a ogni avvio. Il segno «non chiuso bene»
# nel settore di avvio non è un danno: si dice e basta. Tutto il resto che dice fsck lo è, anche solo spazio perso.
set -euo pipefail
CHE=$1 D=$2 C=$3
[ "$CHE" = stato ] || {      # l'immagine di «stato» è già la partizione
INIZIO=$(sgdisk -i 1 "$D" | awk '/^First sector/{print $3}') QUANTI=$(sgdisk -i 1 "$D" | awk '/^Partition size/{print $3}')
[ "$(dd if="$D" bs=512 skip="$INIZIO" count=1 status=none | od -An -tx1 -j510 | tr -d ' ')" = 55aa ] && dd if="$D" bs=512 skip="$INIZIO" count=1 status=none | grep -aq FAT32 \
  || { echo "al settore $INIZIO, l'inizio della partizione 1 nella tabella, non c'è una FAT32"; exit 1; }
}
prendi() { dd if="$D" of="$1" bs=1M iflag=skip_bytes,count_bytes skip=$((INIZIO * 512)) count=$((QUANTI * 512)) status=none; }
metti() { dd if="$1" of="$D" bs=1M oflag=seek_bytes seek=$((INIZIO * 512)) conv=notrunc status=none; }
impronte() { # impronte IMMAGINE USCITA: nome e SHA-256 di ogni file che non deve cambiare
  local m rc=0; m=$(mktemp -d); mount -o loop,ro "$1" "$m" || { rmdir "$m"; return 1; }
  (cd "$m" && find . -type f ! -iname '*.log' ! -iname usbseen.txt -print0 | sort -z | xargs -0 sha256sum) >"$2" || rc=1
  umount "$m"; rmdir "$m"; [ $rc = 0 ] && [ -s "$2" ]; }
guarda() { # guarda IMMAGINE: 0 se la FAT è sana e gli altri file sono quelli di prima
  local male=0
  [ "$(od -An -tu1 -j65 -N1 "$1" | tr -d ' ')" = 0 ] || echo "  segno «non chiuso bene»: c'è"
  cp "$1" "$C/senza-segno.raw"; for s in 65 $((6 * 512 + 65)); do printf '\0' | dd of="$C/senza-segno.raw" bs=1 seek=$s conv=notrunc status=none; done
  fsck.vfat -n "$C/senza-segno.raw" >"$C/fsck.txt" 2>&1 || { echo "  FAT rovinata:"; sed 's/^/    /' "$C/fsck.txt" | head -20; male=1; }
  if impronte "$1" "$C/dopo.txt"; then diff "$C/prima.txt" "$C/dopo.txt" >"$C/diff.txt" || { echo "  altri file cambiati:"; cut -c1-160 "$C/diff.txt" | head -10; male=1; }
  else echo "  altri file: non si leggono"; male=1; fi
  return $male; }
case $CHE in
stato) guarda "$D" ;;
base)
  mkdir -p "$C"; prendi "$C/base.raw"; mdel -i "$C/base.raw" ::/anathema/usbseen.txt 2>/dev/null || true
  [ -z "${4:-}" ] || mcopy -i "$C/base.raw" "$4" ::/anathema/usbseen.txt
  fsck.vfat -a "$C/base.raw" >"$C/fsck.txt" 2>&1 || true; fsck.vfat -n "$C/base.raw" || { echo "la partizione di partenza non è in ordine"; exit 1; }
  impronte "$C/base.raw" "$C/prima.txt"; echo "partenza in ordine, $(wc -l <"$C/prima.txt") file da confrontare"; metti "$C/base.raw" ;;
rimetti) metti "$C/base.raw" ;;
controlla)
  prendi "$C/ora.raw"; f=$C/seen.txt; rm -f "$f"
  if ! mcopy -n -i "$C/ora.raw" ::/anathema/usbseen.txt "$f" 2>/dev/null; then s=manca
  elif [ ! -s "$f" ]; then s=vuoto; elif [ "$(tail -c1 "$f" | od -An -tx1 | tr -d ' ')" = 0a ]; then s=intero; else s=a-metà; fi
  echo "$s" >>"$C/stati"; echo "taglio $4: usbseen.txt $s"
  if guarda "$C/ora.raw"; then echo "ESITO taglio $4: FAT e altri file sani SI"; else echo "ESITO taglio $4: FAT e altri file sani NO"; exit 1; fi ;;
attrezzo)
  cp "$C/base.raw" "$C/finto.raw"; guarda "$C/finto.raw" || { echo "la partenza non passa il suo controllo"; exit 1; }
  # la prima voce libera della FAT segnata come usata da nessuno, nelle due copie: spazio perso
  python3 -I - "$C/finto.raw" <<'P'
import struct, sys
with open(sys.argv[1], "r+b") as f:
    b = f.read(512); ris, n, fat = struct.unpack_from("<H", b, 14)[0], b[16], struct.unpack_from("<I", b, 36)[0]
    f.seek(ris * 512); t = struct.unpack(f"<{fat * 128}I", f.read(fat * 512)); k = t.index(0, 3)
    for i in range(n): f.seek((ris + i * fat) * 512 + k * 4); f.write(struct.pack("<I", 0x0FFFFFFF))
P
  guarda "$C/finto.raw" >/dev/null && { echo "il controllo non vede una FAT rovinata"; exit 1; }
  cp "$C/base.raw" "$C/finto.raw"; echo cambiato >"$C/x"; mcopy -o -i "$C/finto.raw" "$C/x" ::/anathema/xargs.txt
  guarda "$C/finto.raw" >/dev/null && { echo "il controllo non vede un file cambiato"; exit 1; }
  rm -f "$C/finto.raw"; echo "ESITO il controllo vede i danni messi apposta SI" ;;
esac
