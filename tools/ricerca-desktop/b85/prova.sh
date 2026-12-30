#!/bin/sh
# HackMate, C1: che cosa vede e fa macOS 27 sul PC B85 finto senza grafica Intel. Servizio di launchd messo solo nel
# disco della prova. Tutto sulla console (seriale), righe HMLB85. Niente numeri di serie né indirizzi della scheda.
riapri() { exec >/dev/console 2>&1; }
riapri
p() { while IFS= read -r l || [ -n "$l" ]; do printf 'HMLB85 %s %.230s\n' "$1" "$l"; done; }
pulito() { grep -v -i -E 'ether |lladdr|MACAddress|Serial|UUID'; }
dall() { /bin/ps -o etime= -p 1 2>/dev/null | awk -F'[-:]' '{n=NF; s=$n+60*$(n-1); if (n>=3) s+=3600*$(n-2); print s}'; }
fermo() { # fermo SECONDI COMANDO...
  t=$1; shift; "$@" & q=$!; i=0
  while kill -0 $q 2>/dev/null; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || { kill -9 $q; echo "FERMATO dopo $t s"; break; }; done
  wait $q 2>/dev/null; echo "uscita $? dopo $i s"; }
vivo() { /bin/ps -axo comm 2>/dev/null | grep -q "/$1\$"; }
echo "HMLB85 inizio a $(dall) s"
/usr/sbin/sysctl hw.ncpu hw.activecpu hw.physicalcpu hw.logicalcpu machdep.cpu.brand_string kern.bootargs 2>/dev/null | p cpu
visti=; i=0
while [ $i -lt 240 ]; do
  riapri; t=$(dall)
  for x in WindowServer loginwindow SecurityAgent Dock Finder; do
    case " $visti " in *" $x "*) ;; *) if vivo $x; then visti="$visti $x"; echo "HMLB85 acceso $x a $t s"; fi ;; esac
  done
  [ $((i % 6)) != 0 ] || echo "HMLB85 stato t=$t attivi=$(/usr/sbin/sysctl -n hw.activecpu) carico=$(/usr/sbin/sysctl -n vm.loadavg)"
  case "$visti" in *Finder*) break ;; esac
  sleep 10; i=$((i + 1))
done
case "$visti" in *Finder*) echo "HMLB85 ESITO scrivania SI a $(dall) s" ;; *) echo "HMLB85 ESITO scrivania NO dopo $(dall) s" ;; esac
sleep 60; riapri
echo "HMLB85 passo driver"
/usr/sbin/kextstat -l 2>/dev/null | awk '{print $6, $7}' | grep -i -E 'intel|hackmate|anathema|hda|audio|network' | p kext
for c in AppleIntelFramebuffer IntelAccelerator HMLGraficaIntel IOAccelerator IOFramebuffer IODisplayConnect; do
  echo "$c: $(/usr/sbin/ioreg -w0 -r -c $c 2>/dev/null | grep -c -- "+-o")"; done | p istanze
/usr/sbin/ioreg -w0 -r -c IOAccelerator -d 1 2>/dev/null | grep -- '+-o' | sed 's/<class/ classe/' | p accel
fermo 120 /usr/sbin/system_profiler SPDisplaysDataType 2>&1 | pulito | p schermo
echo "HMLB85 passo rete"
for i in $(/sbin/ifconfig -l); do case $i in en*) ;; *) continue ;; esac
  a=$(/usr/sbin/ipconfig getifaddr "$i" 2>/dev/null)
  echo "$i indirizzo ${a:-nessuno} $(/sbin/ifconfig "$i" | grep -E 'status|media' | tr '\n\t' '  ')" | p if
  [ -n "$a" ] || continue
  for n in 1 2 3; do
    /usr/bin/curl -sS --max-time 180 --interface "$i" -o /tmp/hml.bin -w 'scaricati %{size_download} byte a %{speed_download} byte/s' http://10.0.2.2:8080/prova.bin 2>&1 | p "locale $n"; echo
    echo "impronta $(/usr/bin/shasum -a 256 /tmp/hml.bin 2>/dev/null | cut -c1-16)" | p "locale $n"; done
  rm -f /tmp/hml.bin
  for u in https://github.com/ https://www.apple.com/; do /usr/bin/curl -sS --max-time 60 -o /dev/null -w '%{http_code} in %{time_total} s' $u 2>&1 | p "web $u"; echo; done
done
/usr/sbin/ioreg -w0 -r -c AnathemaRE -d 1 2>/dev/null | grep 'AnathemaRE state' | p re
echo "HMLB85 passo audio"
fermo 120 /usr/sbin/system_profiler SPAudioDataType 2>&1 | pulito | p audio
/usr/sbin/ioreg -w0 -r -l -c IOAudioHDAController 2>/dev/null | grep -E '"IOAudioHDA[A-Za-z]*Wait"' | p attesa
fermo 90 /usr/bin/afplay /usr/local/hml-b85/tono.wav 2>&1 | p suono
echo "HMLB85 passo usb e dischi"
/usr/sbin/ioreg -w0 -p IOUSB -l 2>/dev/null | grep -E '\+-o|"(PortNum|Device Speed)"' | sed 's/<class.*//' | p usb
/usr/sbin/diskutil list 2>&1 | grep -v -i uuid | p dischi
/bin/df -h / 2>&1 | p spazio
echo "HMLB85 passo programmi"
u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
if [ "${n:-0}" -ge 500 ]; then
  for x in TextEdit Safari; do
    /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a $x 2>&1 | p "$x"
    sleep 60; vivo $x && echo "HMLB85 ESITO $x aperto e vivo dopo 60 s" || echo "HMLB85 ESITO $x NO"; done
  # il programma messo dalla live in /Applications (HML_NEL_DISCO): si apre come con un doppio clic?
  /bin/cat /usr/local/hackmate-prova/nota.txt 2>&1 | p nel; /bin/ls -ld "/Applications/HackMate Prova.app/Contents/MacOS/avvia" 2>&1 | p nel
  /bin/rm -f /tmp/hml-nel-aperto; /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open "/Applications/HackMate Prova.app" 2>&1 | p nel
  sleep 30; [ -s /tmp/hml-nel-aperto ] && echo "HMLB85 ESITO programma aggiunto aperto" || echo "HMLB85 ESITO programma aggiunto NON aperto"
fi
/bin/ls /Library/Logs/DiagnosticReports 2>/dev/null | grep -E '\.(ips|panic)$' | sed -E 's/-[0-9]{4}.*//' | sort | uniq -c | p arresti
# macOS allargato a tutto il disco già in questo avvio? (il servizio riprova da solo: si aspetta che dica com'è finita)
D=/Library/Logs/HackMate/allarga-disco.log; i=0
while ! grep -qE 'Il servizio si toglie|riprovo al prossimo avvio' $D 2>/dev/null && [ $i -lt 120 ]; do sleep 10; i=$((i + 1)); done
grep -E 'inizio:|tentativo|esito|Error|error|metà|più lunga|toglie|riprovo' $D 2>/dev/null | p allarga
if grep -q 'Fatto: macOS ora usa tutto il disco' $D 2>/dev/null; then
  echo "HMLB85 ESITO disco allargato SI, $(grep -c 'tentativo .* di ' $D) tentativi, contenitore $(/usr/sbin/diskutil info / | sed -n 's/^ *Container Total Space: *//p' | cut -c1-40)"
else echo "HMLB85 ESITO disco allargato NO"; fi
echo "HMLB85 ESITO processori $(/usr/sbin/sysctl -n hw.activecpu)"
echo "HMLB85 CHIUSO a $(dall) s"
sleep 20; /sbin/shutdown -h now
