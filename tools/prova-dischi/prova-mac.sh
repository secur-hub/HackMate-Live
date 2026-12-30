#!/bin/sh
# Servizio di controllo, messo solo nel disco della prova del doppio avvio (F33c): macOS 27 installato nello spazio
# libero di un disco con altri sistemi arriva alla scrivania? Safari si apre? Che cosa vede dei dischi? Tutto sulla
# console (seriale), righe HMLDOPPIO. Niente numeri di serie né indirizzi della scheda di rete.
riapri() { exec >/dev/console 2>&1; }
riapri
p() { while IFS= read -r l || [ -n "$l" ]; do printf 'HMLDOPPIO %s %.230s\n' "$1" "$l"; done; }
dall() { /bin/ps -o etime= -p 1 2>/dev/null | awk -F'[-:]' '{n=NF; s=$n+60*$(n-1); if (n>=3) s+=3600*$(n-2); print s}'; }
vivo() { /bin/ps -axo comm 2>/dev/null | grep -q "/$1\$"; }
echo "HMLDOPPIO inizio a $(dall) s"
/usr/sbin/sysctl kern.bootargs hw.activecpu 2>/dev/null | p avvio
visti=; i=0
while [ $i -lt 240 ]; do
  riapri; t=$(dall)
  for x in WindowServer loginwindow Dock Finder; do
    case " $visti " in *" $x "*) ;; *) if vivo $x; then visti="$visti $x"; echo "HMLDOPPIO acceso $x a $t s"; fi ;; esac
  done
  case "$visti" in *Finder*) break ;; esac
  sleep 10; i=$((i + 1))
done
case "$visti" in *loginwindow*) echo "HMLDOPPIO ESITO loginwindow SI" ;; *) echo "HMLDOPPIO ESITO loginwindow NO" ;; esac
case "$visti" in *Finder*) echo "HMLDOPPIO ESITO scrivania SI a $(dall) s" ;; *) echo "HMLDOPPIO ESITO scrivania NO dopo $(dall) s" ;; esac
sleep 30; riapri
echo "HMLDOPPIO passo dischi"
/usr/sbin/diskutil list 2>&1 | grep -v -i uuid | p dischi
/bin/df -h / 2>&1 | p spazio
/usr/sbin/diskutil info / 2>/dev/null | grep -E 'Device Node|Part of Whole|Container Total Space|Volume Name' | p radice
u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
if [ "${n:-0}" -ge 500 ]; then
  /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a Safari 2>&1 | p Safari
  sleep 60; vivo Safari && echo "HMLDOPPIO ESITO Safari aperto e vivo dopo 60 s" || echo "HMLDOPPIO ESITO Safari NO"
else echo "HMLDOPPIO ESITO Safari NO (nessun utente alla scrivania)"; fi
# il servizio che allarga il contenitore: con altre partizioni sul disco non deve prendersi lo spazio degli altri
D=/Library/Logs/HackMate/allarga-disco.log; i=0
if [ -e /Library/LaunchDaemons/org.hackmate.allarga-disco.plist ] || [ -e $D ]; then
  while ! grep -qE 'Il servizio si toglie|riprovo al prossimo avvio' $D 2>/dev/null && [ $i -lt 60 ]; do sleep 10; i=$((i + 1)); done
  grep -E 'inizio:|tentativo|esito|Error|error|toglie|riprovo|Fatto' $D 2>/dev/null | p allarga
  /usr/sbin/diskutil list 2>&1 | grep -v -i uuid | p dischi-dopo
else echo "HMLDOPPIO allarga: servizio non presente"; fi
/bin/ls /Library/Logs/DiagnosticReports 2>/dev/null | grep -E '\.(ips|panic)$' | sed -E 's/-[0-9]{4}.*//' | sort | uniq -c | p arresti
echo "HMLDOPPIO CHIUSO a $(dall) s"
sleep 20; /sbin/shutdown -h now
