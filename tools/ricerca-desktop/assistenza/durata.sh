#!/bin/sh
# Chiavette FAT32 inserite a macOS 27 acceso, nel simulatore: si montano ancora dopo ore, o dopo un guasto? Su un PC vero hanno
# smesso. Servizio di launchd messo SOLO nel disco della prova. Da fuori chiavette.py inserisce e toglie, leggendo queste righe.
#   parti = durata: a 3, 20, 60, 120 e 165 minuti dall'accensione      parti = guasti: dopo ognuno degli eventi sospetti
exec >/dev/console 2>&1
d() { exec >/dev/console 2>&1; echo "HMLASSIST $*"; }
p() { while IFS= read -r l || [ -n "$l" ]; do printf 'HMLASSIST %s %.230s\n' "$1" "$l"; done; }
vivo() { /bin/ps -axo comm 2>/dev/null | grep -q "/$1\$"; }
limite() { /usr/bin/perl -e 'alarm shift; exec @ARGV' "$@" 2>&1; }
T=/usr/local/hml-prova; L=/private/tmp/hml-log; parti=$(cat $T/parti)
acceso() { echo $(( ($(date +%s) - $(/usr/sbin/sysctl -n kern.boottime | sed 's/^{ sec = \([0-9]*\).*/\1/')) / 60 )); }
demone() { /usr/bin/pgrep -x diskarbitrationd | tr '\n' ' '; }
dischi() { ls /dev/ | grep '^disk[0-9]*$' | sort; }
i=0; while ! vivo Finder && [ $i -lt 240 ]; do sleep 5; i=$((i + 1)); done
vivo Finder && d "ESITO scrivania SI" || d "ESITO scrivania NO"
u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u")
utente() { /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" -H "$@" 2>&1; }
/usr/bin/pmset -a displaysleep 0 sleep 0 disksleep 0 | p energia
utente /usr/bin/defaults -currentHost write com.apple.screensaver idleTime 0 | p salvaschermo
/usr/bin/sw_vers -buildVersion | p sistema; d "diskarbitrationd all'inizio: $(demone)"

N=0; D=; rotto=
inserisci() {    # inserisci IMMAGINE: chiede da fuori, aspetta il disco in /dev. Il nome del disco va in D
  N=$((N + 1)); prima=$(dischi); D=; i=0
  while [ -z "$D" ] && [ $i -lt 45 ]; do
    [ $((i % 15)) = 0 ] && d "INSERISCI $N $1"
    sleep 1; i=$((i + 1)); D=$(dischi | grep -vxF "$prima" | head -1)
  done
}
togli() {        # sempre: dopo «eject» il disco non è più in /dev ma la chiavetta è ancora nella presa (run 52421177452)
  d "TOGLI $N"; i=0; while [ -n "$D" ] && [ -e "/dev/$D" ] && [ $i -lt 45 ]; do sleep 1; i=$((i + 1)); done; sleep 8
}
espelli() { limite 60 /usr/sbin/diskutil eject "$D" | p espulsa; togli; }
prova() {        # prova TITOLO IMMAGINE ETICHETTA: una riga sola con tutti i numeri. Lascia la chiavetta inserita
  quando=$(date '+%Y-%m-%d %H:%M:%S'); da=$(date +%s); pid=$(demone); min=$(acceso)
  inserisci "$2"; s=0; monta=NO
  while [ $s -lt 60 ]; do /sbin/mount | grep -q " on /Volumes/$3 " && { monta=SI; break; }; sleep 1; s=$((s + 1)); done
  tot=$(($(date +%s) - da)); sleep 4
  limite 120 /usr/bin/log show --start "$quando" --info --debug --style compact --predicate 'process == "diskarbitrationd"' > $L
  c() { grep -c "$1" $L; }
  peek=$(c 'dispatched callback.*kind = disk peek'); app=$(c 'dispatched callback.*kind = disk appeared, disk')
  if [ "$app" -gt 0 ]; then dove=appeared; elif [ "$peek" -gt 0 ]; then dove=fermo-dopo-peek; else dove=senza-peek; fi
  d "ESITO $1 minuto=$min disco=${D:-NESSUNO} $dove montata=$monta secondi=$tot righe-log=$(wc -l < $L | tr -d ' ') probed=$(c 'probed disk.*success') peek=$peek appeared=$app stesso-demone=$([ "$pid" = "$(demone)" ] && echo SI || echo NO)"
  [ $monta = SI ]
}
blocco() {       # si è fermato: stato del demone, montaggio a mano, exFAT, poi il demone riavviato
  rotto=1; d "--- blocco: diskarbitrationd $(demone)"
  /bin/ps -axo pid,etime,time,state,ucomm | grep -E 'diskarb|fskit|lifs|mds$|Finder$' | p stato
  grep -E 'peek|appeared|probed|staged|mount|session|error|Completed|stall|timeout|unrespons' $L | sed -E 's/^[0-9-]+ //' | head -60 | p registro
  limite 40 /usr/bin/sample diskarbitrationd 2 -mayDie -file /private/tmp/hml-pila >/dev/null; sed -n '/^Call graph/,/^Total number/p' /private/tmp/hml-pila | head -70 | p pila
  s1=$(ls /dev/ | grep "^${D}s[0-9]*\$" | head -1); mkdir -p /private/tmp/hml-mano
  limite 60 /sbin/mount -t msdos -o rdonly "/dev/$s1" /private/tmp/hml-mano | p mount-a-mano
  /sbin/mount | grep -q hml-mano && { d "ESITO $1-mount-a-mano SI"; /sbin/umount /private/tmp/hml-mano; } || d "ESITO $1-mount-a-mano NO"
  limite 60 /usr/sbin/diskutil list "$D" | p diskutil-list; limite 90 /usr/sbin/diskutil mount "$s1" | p diskutil-mount
  /sbin/mount | grep -q "/dev/$s1 " && d "ESITO $1-diskutil-mount SI" || d "ESITO $1-diskutil-mount NO"
  espelli; prova "$1-exfat" esfat.raw ESFAT; espelli
  d "riavvio diskarbitrationd"; /usr/bin/killall diskarbitrationd; sleep 20
  prova "$1-dopo-riavvio-del-demone" mbr.raw CALDA; espelli
}
fat() { if prova "$1" mbr.raw CALDA; then espelli; else blocco "$1"; fi; }

if [ "$parti" = durata ]; then
  for m in 3 20 60 120 165; do
    while [ "$(acceso)" -lt $m ]; do sleep 10; done; fat "fat32-a-$m"
  done
  prova exfat-alla-fine esfat.raw ESFAT; espelli
else
  sleep 60; fat prima-di-tutto
  prova tolta-senza-espellere:prima mbr.raw CALDA; togli; /sbin/mount | grep -c '/Volumes/CALDA' | p resta-montata
  fat tolta-senza-espellere:rimessa; fat tolta-senza-espellere:dopo
  /usr/bin/curl -fsS -o /private/tmp/prova.dmg http://10.0.2.2:8080/prova.dmg | p curl
  head -c 300000 /private/tmp/prova.dmg > /private/tmp/rotto.dmg; chmod 644 /private/tmp/*.dmg
  for f in prova rotto; do
    utente /usr/bin/open "/private/tmp/$f.dmg" | p "open-$f"; sleep 25; ls /Volumes | grep -c IMMAGINE | p "dmg-$f-montato"
    utente /usr/bin/hdiutil attach "/private/tmp/$f.dmg" | tail -3 | p "hdiutil-$f"; sleep 5
    v=$(/sbin/mount | sed -n 's/^\(.*\) on \/Volumes\/IMMAGINE.*/\1/p' | head -1); [ -z "$v" ] || limite 60 /usr/sbin/diskutil eject "$v" | p "dmg-$f-espulso"
    /usr/bin/killall DiskImageMounter 2>/dev/null; fat "dopo-dmg-$f"
  done
  /usr/bin/pmset displaysleepnow; sleep 180; /usr/bin/caffeinate -u -t 5; sleep 10; fat dopo-schermo-spento
  d DORMI; sync; sleep 3; /usr/bin/pmset sleepnow | p stop; sleep 45
  /usr/bin/pmset -g log 2>/dev/null | grep -E ' (Sleep|Wake|DarkWake) ' | tail -4 | p stop; /usr/bin/caffeinate -u -t 5; fat dopo-stop
fi
[ -n "$rotto" ] && d "ESITO si-e-mai-fermato SI" || d "ESITO si-e-mai-fermato NO"
d "diskarbitrationd alla fine: $(demone), acceso da $(acceso) minuti"
d CHIUSO; sync; sleep 10; /sbin/shutdown -h now
