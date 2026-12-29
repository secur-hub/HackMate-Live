#!/bin/bash
# prova.sh CARTELLA: l'app con .dmg diversi, sul Mac di GitHub
cd "$1" || exit 1; A="$PWD/Apri DMG.app"; X="$A/Contents/MacOS/apri-dmg"; M=0
esito() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "MALE  $1: «$2» invece di «$3»"; M=1; fi; }
aspetta() { for i in $(seq $1); do eval "$2" && return 0; sleep 1; done; return 1; }
mkdir n big; echo ciao > n/ciao.txt; osacompile -o n/Piccola.app -e 'do shell script "touch /tmp/piccola-partita"'; ln -s /Applications n/Applications; head -c 900000000 /dev/urandom > big/dati.bin
c() { hdiutil create -quiet "$@"; }
c -fs HFS+ -volname ProvaHFS -format UDZO -srcfolder n "hfs più spazi.dmg"; c -fs APFS -volname ProvaAPFS -format ULFO -srcfolder n apfs.dmg; c -fs HFS+ -volname ProvaBZ -format UDBZ -srcfolder n bz.dmg
c -fs APFS -volname ProvaGrande -format UDRO -srcfolder big grande.dmg; printf 'segreta-prova' | c -encryption AES-256 -stdinpass -fs APFS -volname ProvaPW -format UDZO -srcfolder n pw.dmg
xattr -w com.apple.quarantine '0081;00000000;Safari;' bz.dmg; head -c $(( $(stat -f %z apfs.dmg) / 2 )) apfs.dmg > rotto.dmg; ls -l *.dmg
lim() { perl -e 'alarm shift; exec @ARGV' "$@"; }
chiudi() { lim 20 osascript -l JavaScript -e 'ObjC.import("AppKit"); var l = $.NSRunningApplication.runningApplicationsWithBundleIdentifier("io.github.secur-hub.apri-dmg"); for (var i = 0; i < l.count; i++) l.objectAtIndex(i).terminate; l.count'; }
foto() { echo "== ancora viva"; ps -axo pid,ppid,stat,etime,command | grep -E 'apri-dmg|diskutil|diskimages' | grep -v grep | cut -c1-150
  sample apri-dmg 1 -file foto.txt >/dev/null 2>&1; sed -n '/Call graph/,/Total number/p' foto.txt | grep -E 'Thread_|apri-dmg|NSApp|DADisk|DASession|NSConcreteTask|terminate|runModal|LaunchServices|Workspace' | cut -c1-170 | head -40
  log show --last 25s --style compact --predicate 'process == "apri-dmg" AND (eventMessage CONTAINS "chiusura" OR eventMessage CONTAINS "diskutil")' 2>/dev/null | tail -n +2 | cut -c1-200; }
impronta() { (cd "$1" && find . \( -name .Trashes -o -name .fseventsd -o -name .DS_Store \) -prune -o -type f -exec shasum -a 256 {} + -o -type l -exec sh -c 'echo "$1 -> $(readlink "$1")"' x {} \; 2>/dev/null | sort); }
prova() { local f="$1"; printf '%s' "$2" | "$X" --prova "$f" > o.txt 2>&1 & P=$!; aspetta 60 'grep -q montato o.txt || ! kill -0 $P 2>/dev/null'; cat o.txt | cut -c1-200; }
for z in "hfs più spazi.dmg:ProvaHFS" apfs.dmg:ProvaAPFS bz.dmg:ProvaBZ grande.dmg:ProvaGrande; do f=${z%:*} v=/Volumes/${z#*:}; prova "$f"; c1=n; [ "$f" = grande.dmg ] && c1=big; diff <(impronta $c1) <(impronta $v) | head -3 > diff.txt; cat diff.txt; esito "$f montato" "$([ -d $v ] && echo si)" si; esito "$f uguale" "$(wc -l < diff.txt | tr -d ' ')" 0
 lim 30 diskutil eject $v > /dev/null; aspetta 10 '! kill -0 $P 2>/dev/null'; esito "$f: espulso, processo finito" "$(tail -1 o.txt)" espulso; done 2>&1
prova pw.dmg segreta-prova; esito "password giusta" "$([ -f /Volumes/ProvaPW/ciao.txt ] && echo si)" si; lim 30 diskutil eject /Volumes/ProvaPW >/dev/null; sleep 2
prova pw.dmg sbagliata; esito "password sbagliata rifiutata" "$([ -d /Volumes/ProvaPW ] && echo si)" ""
prova rotto.dmg; esito "file rotto rifiutato" "$(grep -c montato o.txt)" 0
echo "== app: due insieme, poi doppio clic"; lim 30 open -a "$A" apfs.dmg bz.dmg; aspetta 40 '[ -d /Volumes/ProvaAPFS ] && [ -d /Volumes/ProvaBZ ]'; esito "due insieme" "$(ls /Volumes | grep -cE 'ProvaAPFS|ProvaBZ')" 2
curl -s -o /dev/null -w '%{http_code}\n' "http://127.0.0.1:$(lsof -nP -iTCP -sTCP:LISTEN -a -c apri-dmg | grep -oE '127.0.0.1:[0-9]+' | cut -d: -f2)/altro.dmg" > h.txt; esito "senza il nome a caso: 404" "$(cat h.txt)" 404
esito "ascolta solo su 127.0.0.1" "$(lsof -nP -iTCP -sTCP:LISTEN -a -c apri-dmg | tail -n +2 | grep -vc 127.0.0.1)" 0
T=$(date +%s); lim 60 n/Piccola.app/Contents/MacOS/applet >/dev/null 2>&1; echo "== controprova, mai passato dal disco: esce $?, partito $([ -e /tmp/piccola-partita ] && echo si || echo no), $(( $(date +%s) - T )) s"; rm -f /tmp/piccola-partita
esito "un programma copiato dal disco parte" "$(cp -R /Volumes/ProvaAPFS/Piccola.app copiata.app; xattr -dr com.apple.quarantine copiata.app 2>/dev/null; lim 60 copiata.app/Contents/MacOS/applet >/dev/null 2>&1; [ -e /tmp/piccola-partita ] && echo si)" si; sleep 2
lim 30 diskutil eject /Volumes/ProvaAPFS >/dev/null; sleep 9; esito "resta accesa per l'altro" "$(pgrep -x apri-dmg >/dev/null && cat /Volumes/ProvaBZ/ciao.txt)" ciao
lim 30 diskutil eject /Volumes/ProvaBZ >/dev/null; aspetta 15 '! pgrep -xq apri-dmg'; esito "si chiude da sola" "$(pgrep -x apri-dmg)" ""
"$X" --chi; lim 40 "$X" --predefinita; "$X" --chi; echo "== (il cambio chiede conferma a chi è davanti allo schermo)"
lim 30 open -a "$A" "hfs più spazi.dmg"; aspetta 30 '[ -d /Volumes/ProvaHFS ] && pgrep -xq apri-dmg'; esito "riaperta dopo la chiusura" "$(pgrep -xq apri-dmg && ls /Volumes | grep -c ProvaHFS)" 1
T=$(date +%s); chiudi; aspetta 6 '! pgrep -xq apri-dmg' || foto; aspetta 40 '! pgrep -xq apri-dmg'; echo "== chiusa in $(( $(date +%s) - T )) s"; esito "uscita: espelle prima" "$(ls /Volumes | grep -c ProvaHFS)" 0
lim 30 open -a "$A" "hfs più spazi.dmg"; aspetta 30 '[ -d /Volumes/ProvaHFS ]'; (cd /Volumes/ProvaHFS && exec sleep 60) & sleep 2; T=$(date +%s); chiudi; aspetta 6 '! pgrep -xq apri-dmg' || foto; aspetta 40 '! pgrep -xq apri-dmg'; echo "== chiusa in $(( $(date +%s) - T )) s"; esito "uscita con il disco in uso" "$(pgrep -x apri-dmg; ls /Volumes | grep ProvaHFS)" ""
lim 40 "$X" --ripristina; esito "ritorno ad Apple" "$("$X" --chi | grep -c DiskImageMounter)" 1
exit $M
