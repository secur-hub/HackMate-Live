# HackMate (F45g): i controlli di Centro di Controllo, letto da prova.sh (modo suono, parti -controlli). Sul PC con HD 530
# (copia d7a1104) DisplayControls, ScreenshotControls e WindowManagerControlsExtension cadono insieme a ogni avvio, lanciati
# da chronod: _assertionFailure in WidgetKit («Can't create CHSIntentReference from ...Intent»). Qui: nessun pannello, niente
# Meteo, solo l'attesa fino a 6 minuti dall'avvio, guardando siriactionsd (Comandi rapidi) e chi cade. Con -nosiri il
# servizio di siriactionsd è stato spostato in .off nel disco prima dell'avvio, come faceva la copia d7a1104 (fix273sa).
# Poi com.apple.AppleUserHIDDrivers: a quali dispositivi si attacca (nomi delle voci), e se parte. Solo testo.
cr() { /bin/ls /Library/Logs/DiagnosticReports /Users/*/Library/Logs/DiagnosticReports 2>/dev/null | grep -cE "^$1-.*\.ips\$"; }
cstato() {
  s=$(/bin/launchctl print "gui/$n/com.apple.siriactionsd" 2>&1 | grep -E '^[[:space:]]*(state|pid|runs|last exit code|last terminating signal) =' | sed 's/^[[:space:]]*//' | tr '\n' ';')
  f=$(/bin/ls /System/Library/LaunchAgents 2>/dev/null | grep -i siriactions | tr '\n' ' ')
  q=$(/bin/ps -axo comm 2>/dev/null | grep -E 'Controls|ControlsExtension|siriactionsd|chronod|ControlCenter$' | sed 's|.*/||' | sort | uniq -c | tr -s ' ' | tr '\n' ';')
  r=; for x in DisplayControls ScreenshotControls WindowManagerControlsExtension ControlCenter siriactionsd; do r="$r$x=$(cr $x) "; done
  echo "HMLBN controlli $1 a $(dall) s: siriactionsd [${s:-nessun servizio}] file [$f] processi [$q] rapporti [$r]"; }
riapri; u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
if [ "$u" = root ] || [ -z "$n" ]; then echo "HMLBN ESITO controlli: nessuno alla scrivania"
else
  cstato inizio
  while [ "$(dall)" -lt 360 ]; do sleep 30; riapri; cstato attesa; done
  sleep 30; cstato fine
  # il messaggio di WidgetKit, chronod e siriactionsd nel registro (senza indirizzi)
  fermo 180 /usr/bin/log show --last boot --style compact --predicate 'eventMessage CONTAINS "CHSIntentReference" OR eventMessage CONTAINS "VoiceShortcut" OR (process == "siriactionsd" AND messageType >= 16) OR (process == "chronod" AND (eventMessage CONTAINS[c] "control" AND (messageType == error OR messageType == fault)))' 2>/dev/null \
    | cut -c25- | sed -E 's/0x[0-9a-f]{8,}/N/g; s/[0-9A-F]{8}-[0-9A-F-]{27}/UUID/g' | awk '!v[$0]++' | head -60 | p controlli-registro
  fermo 180 /usr/bin/log show --last boot --style compact --predicate 'process == "DisplayControls" OR process == "ScreenshotControls" OR process == "WindowManagerControlsExtension"' 2>/dev/null \
    | cut -c25- | sed -E 's/0x[0-9a-f]{8,}/N/g; s/[0-9A-F]{8}-[0-9A-F-]{27}/UUID/g; s/\[[0-9]+:[0-9a-f]+\]/[N]/' | awk '!v[$0]++' | head -50 | p controlli-estensioni
  for x in DisplayControls ScreenshotControls WindowManagerControlsExtension; do a=$(cr $x)
    echo "HMLBN ESITO controlli $x: cadute $a, $([ "$(/usr/bin/log show --last boot --style compact --predicate "process == \"$x\"" 2>/dev/null | wc -l | tr -d ' ')" -gt 1 ] && echo partito || echo 'mai partito')"; done
  k=$(/bin/launchctl print "gui/$n/com.apple.siriactionsd" 2>&1 | grep -m1 -E '^[[:space:]]*state =' | sed 's/.*= //')
  echo "HMLBN ESITO controlli siriactionsd: ${k:-nessun servizio}, rapporti $(cr siriactionsd); ControlCenter: rapporti $(cr ControlCenter), $(vivo ControlCenter && echo acceso || echo spento)"
  # F45g: com.apple.AppleUserHIDDrivers (cade sul PC con HD 530 prima di partire): a che cosa si attacca, e se qui parte
  d=/System/Library/DriverExtensions/com.apple.AppleUserHIDDrivers.dext/Info.plist
  /usr/bin/plutil -p "$d" 2>/dev/null | grep -E '^ {4}"[^"]+" => \{|"(IOProviderClass|IOClass|IOUserClass|DeviceUsagePage|DeviceUsage|PrimaryUsagePage|PrimaryUsage|Transport|VendorID|ProductID|bInterfaceClass|bInterfaceSubClass|bInterfaceProtocol)"' | sed 's/^ *//' | head -120 | p hid-voci
  /usr/sbin/ioreg -w0 -r -c IOUserServer -d 1 2>/dev/null | grep -- '+-o' | sed 's/.*+-o //; s/  <.*//' | p hid-dext
  echo "HMLBN ESITO controlli AppleUserHIDDrivers: rapporti $(cr com.apple.AppleUserHIDDrivers)"
fi
