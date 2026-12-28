# Parte di prova.sh, letta da lì: FAT32 pulite con tabella MBR (una già inserita all'avvio) e chiavette con il segno «non espulsa».
# Per ognuna: si apre da sola? Che dice il controllo veloce, senza scrivere? Si apre a mano, in sola lettura? E diskarbitrationd?
# I dischi si cercano in /dev: se diskarbitrationd si ferma, diskutil non li mostra.
nomi_dev() { /bin/ls /dev | grep -E '^disk[0-9]+(s[0-9]+)?$' | sort; }
nuovo_dev() { nomi_dev | grep -vxFf /tmp/hml-prima | grep s1 | head -1; }
da_solo() { montato "$1" && echo "HMLBN ESITO $1 aperta da sola SI ($(/sbin/mount | grep " on /Volumes/$1 " | sed 's/^[^(]*//'))" || echo "HMLBN ESITO $1 aperta da sola NO"; }
registro() { # registro NOME MINUTI: che cosa ha fatto diskarbitrationd (i nomi dei dischi lì sono nascosti da macOS)
  fermo 90 /usr/bin/log show --last "$2m" --info --debug --style compact --predicate 'process == "diskarbitrationd" OR process BEGINSWITH "com.apple.fskit"' 2>/dev/null \
    | grep -E 'created disk|removed disk|probed disk|staged|check resource|FSKit check|disk peek|disk appeared|repair|mounted|unable|error' | grep -v 'idle' \
    | sed -E 's/^[0-9-]+ //; s/\[[0-9a-f:]+\]//; s/[0-9A-F]{8}-[0-9A-F-]{27}/ID/g; s/  +/ /g' | tail -40 | cut -c1-215 | p "$1"; }
controllo() { # controllo NOME PARTIZIONE: il controllo veloce di Apple, senza scrivere
  case $1 in HMLEX*) c=fsck_exfat ;; *) c=fsck_msdos ;; esac
  [ -x /sbin/$c ] && echo "HMLBN ESITO $1 $c presente SI" || { echo "HMLBN ESITO $1 $c presente NO"; return; }
  /usr/bin/file /sbin/$c | sed 's/.*: //' | head -3 | p "$1"
  /sbin/$c -n -q /dev/r$2 >/tmp/hml-f 2>&1; r=$?; head -5 /tmp/hml-f | p "$1"
  # 137 = ucciso all'avvio (firma o elenco di fiducia), 126 e 127 = non è partito
  case $r in 126|127|137) echo "HMLBN ESITO $1 $c parte NO (uscita $r)" ;; *) echo "HMLBN ESITO $1 $c parte SI, uscita $r" ;; esac; }
a_mano() { # a_mano NOME PARTIZIONE: sola lettura, su una cartella nostra
  case $1 in HMLEX*) t=exfat ;; *) t=msdos ;; esac; m=/tmp/hml-mano; mkdir -p $m
  fermo 60 /sbin/mount -t $t -o rdonly /dev/$2 $m 2>&1 | p "$1"
  if /sbin/mount | grep -q " on .*$m "; then
    [ "$(impronta $m/leggi.bin)" = "$(awk -v n="$1" '$1 == n {print $2}' $Q/attese)" ] && echo "HMLBN ESITO $1 a mano SI" || echo "HMLBN ESITO $1 a mano SI, ma il file è diverso"
    fermo 60 /sbin/umount $m 2>&1 | p "$1"
  else echo "HMLBN ESITO $1 a mano NO"; fi; }
sporca() { # sporca NOME [PARTIZIONE se c'era già]
  n=$1; d=${2:-}
  if [ -z "$d" ]; then
    nomi_dev >/tmp/hml-prima; echo "HMLBN PRONTO $n"
    i=0; while [ $i -lt 90 ] && [ -z "$(nuovo_dev)" ]; do sleep 2; i=$((i + 2)); done
    d=$(nuovo_dev); [ -n "$d" ] && echo "HMLBN ESITO $n vista dal kernel SI ($d)" || { echo "HMLBN ESITO $n vista dal kernel NO"; return; }
  fi
  aspetta 60 montato "$n"; da_solo "$n"
  /usr/sbin/diskutil list 2>/dev/null | grep -q " $d\$" && echo "HMLBN ESITO $n vista da diskutil SI" || echo "HMLBN ESITO $n vista da diskutil NO"
  registro "$n" 3; controllo "$n" "$d"
  montato "$n" && { fermo 60 /usr/sbin/diskutil unmount "$d" 2>&1 | p "$n"; }
  a_mano "$n" "$d"; }
# quella inserita prima di accendere: se si apre solo lei, il guasto è nell'inserimento a caldo
D0=$(for x in $(nomi_dev | grep s1); do fermo 20 /usr/sbin/diskutil info $x 2>/dev/null | grep -q 'HMLBOOT' && echo $x; done | head -1)
[ -n "$D0" ] || D0=$(for x in $(nomi_dev | grep 's1$'); do /bin/dd if=/dev/r$x bs=512 count=1 2>/dev/null | grep -aq HMLBOOT && echo $x; done | head -1)
[ -n "$D0" ] && { echo "HMLBN ESITO HMLBOOT vista dal kernel SI ($D0)"; sporca HMLBOOT "$D0"; } || echo "HMLBN ESITO HMLBOOT vista dal kernel NO"
for n in HMLMBR HMLFATSP HMLEXSP; do riapri; sporca $n; done
/bin/ps -axo comm | grep -q '/diskarbitrationd$' && echo "HMLBN ESITO diskarbitrationd vivo alla fine SI" || echo "HMLBN ESITO diskarbitrationd vivo alla fine NO"
