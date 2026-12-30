# Parte di prova.sh, letta da lì: fin dove arriva macOS con una chiavetta (calda, accesa) e con un file .dmg (dmg).
# Perché su un PC vero una chiavetta vista dal kernel non si monti da sola non è ancora noto: qui si vede a che punto si ferma.
# I dischi si cercano in /dev, non con diskutil, che non mostra quelli che diskarbitrationd non ha finito di guardare.
nomi_dev() { /bin/ls /dev | grep -E '^disk[0-9]+(s[0-9]+)?$' | sort; }
nuovi_dev() { nomi_dev | grep -vxFf /tmp/hml-prima; }
volume_di() { /sbin/mount | grep " on /Volumes/$1 " | sed 's/^[^(]*//'; }
dico() { # dico «che cosa» COMANDO...: una riga ESITO con SI o NO
  w=$1; shift; "$@" >/dev/null 2>&1 && echo "HMLBN ESITO $w SI" || echo "HMLBN ESITO $w NO"; }
ora() { /bin/date '+%Y-%m-%d %H:%M:%S' >/tmp/hml-ora; }
due_volte() { echo "HMLBN $1"; sleep 2; echo "HMLBN $1"; }     # sulla seriale una riga può rovinarsi: l'host obbedisce una volta sola
righe() { sed -E 's/^[0-9-]+ //; s/\[[0-9a-f:]+\]//; s/[0-9A-F]{8}-[0-9A-F-]{27}/ID/g; s/id = 0*([0-9A-F]+):[0-9A-F]+/id \1/; s/  +/ /g' | awk '!v[$0]++' | head -$1 | cut -c1-215; }
registro() { # registro NOME RIGHE: diskarbitrationd da /tmp/hml-ora in poi, quante volte per passo (i nomi dei dischi li nasconde macOS)
  fermo 120 /usr/bin/log show --start "$(cat /tmp/hml-ora)" --info --debug --style compact --predicate 'process == "diskarbitrationd"' >/tmp/hml-da 2>/dev/null
  q() { grep -cE "$1" /tmp/hml-da; }
  echo "HMLBN ESITO $1 passi: creati $(q 'created disk'), letti $(q 'probed disk.*success'), peek $(q 'dispatched callback,.*disk peek'), appeared $(q 'dispatched callback,.*disk appeared'), montaggi $(q 'mounted disk')"
  grep -E 'created disk|removed disk|probed disk|staged|FSKit check|disk peek|disk appeared|repair|mounted|unable|error|eject|removed|lock|idle' /tmp/hml-da | righe "$2" | p "$1"; }
buono() { [ "$(impronta "$1/leggi.bin")" = "$(awk -v n="$2" '$1 == n {print $2}' $Q/attese)" ]; }    # buono CARTELLA VOLUME

guarda_chiavetta() { # guarda_chiavetta PROVA VOLUME PARTIZIONE
  aspetta 90 montato "$2"; dico "$1 aperta da sola" montato "$2"; volume_di "$2" | p "$1"
  /usr/sbin/diskutil list >/tmp/hml-l 2>/dev/null; dico "$1 vista da diskutil" grep -q " $3\$" /tmp/hml-l
  montato "$2" && dico "$1 lettura" buono "/Volumes/$2" "$2"
  registro "$1" 30; }
a_mano() { # a_mano PROVA VOLUME PARTIZIONE: controllo veloce di Apple e montaggio a mano, senza scrivere. Per ultimi: possono smuovere le cose
  case $2 in HMLEX*) t=exfat ;; *) t=msdos ;; esac; m=/tmp/hml-mano; mkdir -p $m
  /sbin/fsck_$t -n -q "/dev/r$3" >/tmp/hml-f 2>&1; echo "HMLBN $1 controllo veloce: uscita $?"; head -3 /tmp/hml-f | p "$1"
  montato "$2" && fermo 60 /usr/sbin/diskutil unmount "$3" 2>&1 | p "$1"
  fermo 60 /sbin/mount -t $t -o rdonly "/dev/$3" $m 2>&1 | p "$1"
  dico "$1 si apre a mano" buono $m "$2"
  fermo 60 /sbin/umount $m >/dev/null 2>&1; }
bloccato() { /usr/sbin/ioreg -l -w0 -n Root -d 1 2>/dev/null | grep -q '"IOConsoleLocked" = Yes'; }      # lo schermo chiede la password
come_sta() { bloccato && echo "schermo bloccato" || echo "schermo aperto"; }
spia() { # /dev cinque volte al secondo finché c'è /tmp/hml-spia-va: un disco che macOS espelle subito dura poco più di un secondo
  a=$(cat /tmp/hml-prima); while [ -e /tmp/hml-spia-va ]; do b=$(nomi_dev); [ "$b" = "$a" ] || { echo "$(/bin/date +%H:%M:%S) $(echo $b)"; a=$b; }; sleep 0.2; done >/tmp/hml-spia; }
perche_no() { # perche_no PROVA: a che punto è diskarbitrationd e chi parla di espulsione (niente UUID o numeri di serie)
  fermo 120 /usr/bin/log show --start "$(cat /tmp/hml-ora)" --info --debug --style compact --predicate 'process != "log" AND process != "kernel" AND eventMessage CONTAINS[c] "eject"' 2>/dev/null \
    | righe 25 | p "$1 espulsione"
  echo "/dev adesso: $(nomi_dev | tr '\n' ' ')" | p "$1"
  /usr/sbin/ioreg -w0 -l -r -c IOBlockStorageDriver 2>/dev/null | grep -E '\+-o |"(BSD Name|Content|Open|Size)" =' | sed 's/<class.*//' | tail -40 | cut -c1-150 | p "$1"
  /bin/ps -axo pid,stat,etime,command 2>/dev/null | grep -E '[f]sck|[f]skit|[d]iskarb' | cut -c1-150 | p "$1"
  fermo 40 /usr/sbin/diskutil list 2>&1 | grep -v -i uuid | p "$1"
  registro "$1" 40; }
inserita() { # inserita PROVA VOLUME NUMERO [mano]: l'host infila la chiavetta quando legge METTI e la toglie quando legge TOGLI
  riapri; nomi_dev >/tmp/hml-prima; ora; : >/tmp/hml-spia-va; spia & echo "HMLBN $1: a $(dall) s dall'accensione, $(come_sta)"; due_volte "METTI $2 $3"
  i=0; while [ $i -lt 60 ] && ! nuovi_dev | grep -q s1; do sleep 2; i=$((i + 2)); done
  rm -f /tmp/hml-spia-va; sleep 1; p "$1 /dev" </tmp/hml-spia
  d=$(nuovi_dev | grep s1 | head -1); [ -n "$d" ] || {
    if grep -oE 'disk[0-9]+s1( |$)' /tmp/hml-spia | tr -d ' ' | grep -qvxFf /tmp/hml-prima; then echo "HMLBN ESITO $1 vista ma sparita da sola SI"; else echo "HMLBN ESITO $1 mai comparsa in /dev SI"; fi
    perche_no "$1"; [ -z "${RESTA:-}" ] || return 1; due_volte "TOGLI $3"; return 1; }
  echo "HMLBN ESITO $1 vista dal kernel SI ($d)"
  guarda_chiavetta "$1" "$2" "$d"; [ -z "${4:-}" ] || a_mano "$1" "$2" "$d"
  [ -z "${RESTA:-}" ] || montato "$2" || return 1
  montato "$2" && fermo 60 /usr/sbin/diskutil eject "$d" 2>&1 | p "$1"
  due_volte "TOGLI $3"; sleep 15; }

un_dmg() { # un_dmg STRADA VOLUME COMANDO...: aggancio (un disco nuovo in /dev) e montaggio (il volume aperto) detti a parte
  s="$2 $1"; v=$2; shift 2; riapri; nomi_dev >/tmp/hml-prima; ora
  fermo 120 "$@" 2>&1 | tail -4 | p "$s"
  i=0; while [ $i -lt 60 ] && ! montato "$v"; do sleep 3; i=$((i + 3)); done
  d=$(nuovi_dev | head -1); dico "$s agganciato" [ -n "$d" ]; dico "$s montato" montato "$v"
  montato "$v" && grep -q "^$v " $Q/attese && dico "$s lettura" buono "/Volumes/$v" "$v"
  registro "$s" 14
  fermo 60 /usr/bin/log show --start "$(cat /tmp/hml-ora)" --style compact --predicate 'process IN {"diskimages-helper", "DiskImageMounter", "hdiutil", "diskutil", "diskimagesiod"}' 2>/dev/null \
    | grep -iE 'error|fail|quarantine' | righe 8 | p "$s"
  [ -n "$d" ] || return 0
  fermo 60 /usr/bin/hdiutil detach "/dev/$d" -force 2>&1 | p "$s"; sleep 5
  [ ! -e "/dev/$d" ] || fermo 60 /usr/sbin/diskutil eject "$d" 2>&1 | p "$s"; }

case $MODO in
calda|calda-sveglia)
  # prima possibile, poi la stessa il più tardi che sta nella prova; quella non espulsa per ultima, solo per confronto.
  # Dopo venti minuti senza nessuno macOS blocca lo schermo: «calda» lo lascia fare, «calda-sveglia» no
  [ $MODO = calda ] || { U=$(/usr/bin/stat -f %Su /dev/console); N=$(/usr/bin/id -u "$U"); /bin/launchctl asuser "$N" /usr/bin/sudo -u "$U" /usr/bin/caffeinate -dimsu & }
  inserita subito HMLMBR 1; inserita exfat HMLEXFAT 2
  while a=$(dall); [ "$a" -lt 900 ]; do sleep 30; riapri; done; inserita mezza HMLMBR 3
  while a=$(dall); [ "$a" -lt 2700 ]; do sleep 30; riapri; [ $MODO = calda-sveglia ] || ! bloccato || break; done
  sleep 60; RESTA=1; inserita tardi HMLMBR 4; persa=$?; RESTA=      # non «r»: la usa anche fermo
  if [ $persa != 0 ] && bloccato; then      # l'host scrive la password: si apre quella rimasta infilata? e se macOS l'ha già espulsa, tolta e rimessa?
    for t in 2 3 4; do echo "HMLBN PRONTO ACCESSO$t"; i=0; while [ $i -lt 40 ] && bloccato; do sleep 5; i=$((i + 5)); done; bloccato || break; riapri; done
    echo "HMLBN tardi: adesso $(come_sta)"; aspetta 90 montato HMLMBR; dico "tardi aperta dopo aver sbloccato lo schermo" montato HMLMBR
    montato HMLMBR && dico "tardi lettura dopo aver sbloccato" buono /Volumes/HMLMBR HMLMBR || perche_no tardi
    montato HMLMBR && fermo 60 /usr/sbin/diskutil eject HMLMBR 2>&1 | p tardi
  fi
  [ $persa = 0 ] || { due_volte "TOGLI 4"; sleep 15; inserita rimessa-dopo HMLMBR 5; }
  inserita non-espulsa HMLFATSP 6 mano ;;
accesa)
  d=; for x in $(nomi_dev | grep 's1$'); do /bin/dd if="/dev/r$x" bs=512 count=1 2>/dev/null | grep -aq HMLMBR && d=$x; done
  if [ -n "$d" ]; then
    echo "HMLBN ESITO accesa vista dal kernel SI ($d)"
    /bin/date -r $(($(/bin/date +%s) - $(dall))) '+%Y-%m-%d %H:%M:%S' >/tmp/hml-ora      # il registro dall'accensione
    guarda_chiavetta accesa HMLMBR "$d"; montato HMLMBR && fermo 60 /usr/sbin/diskutil eject "$d" 2>&1 | p accesa
  else echo "HMLBN ESITO accesa vista dal kernel NO"; fi
  due_volte "TOGLI 0"; sleep 20; inserita rimessa HMLMBR 1 mano ;;
dmg)
  U=$(/usr/bin/stat -f %Su /dev/console); N=$(/usr/bin/id -u "$U")
  for f in HMLDMGH HMLDMGF; do
    fermo 120 /usr/bin/hdiutil verify $Q/$f.dmg 2>&1 | tail -2 | p "$f"
    un_dmg hdiutil $f /usr/bin/hdiutil attach -readonly $Q/$f.dmg
    un_dmg diskutil $f /usr/sbin/diskutil image attach $Q/$f.dmg
    # come uno scaricato da Internet: nella cartella dell'utente, con il segno di quarantena, aperto con il doppio clic
    c=/Users/$U/Downloads/$f.dmg; /bin/cp $Q/$f.dmg "$c"; /usr/sbin/chown "$U" "$c"; /bin/chmod 644 "$c"
    /usr/bin/sudo -u "$U" /usr/bin/xattr -w com.apple.quarantine '0081;00000000;Safari;' "$c" 2>&1 | p "$f"
    un_dmg doppio-clic $f /bin/launchctl asuser "$N" /usr/bin/sudo -u "$U" /usr/bin/open "$c"
  done
  # uno fatto da macOS stesso, per distinguere un difetto dei nostri .dmg da uno di hdiutil
  riapri; f=HMLDMGM; mkdir -p /tmp/hml-m; /bin/dd if=/dev/urandom of=/tmp/hml-m/leggi.bin bs=65536 count=32 2>/dev/null
  fermo 180 /usr/bin/hdiutil create -volname $f -fs HFS+ -format UDZO -srcfolder /tmp/hml-m $Q/$f.dmg 2>&1 | tail -3 | p "$f"
  dico "$f creato da macOS" [ -s $Q/$f.dmg ]
  if [ -s $Q/$f.dmg ]; then
    fermo 120 /usr/bin/hdiutil verify $Q/$f.dmg 2>&1 | tail -2 | p "$f"
    un_dmg hdiutil $f /usr/bin/hdiutil attach -readonly $Q/$f.dmg
    un_dmg diskutil $f /usr/sbin/diskutil image attach $Q/$f.dmg; rm -f $Q/$f.dmg
  fi ;;
esac
