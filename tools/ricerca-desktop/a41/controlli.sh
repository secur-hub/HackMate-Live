#!/bin/sh
# HackMate, A41 (tools/ricerca-desktop/a41): controlli della chiavetta con Safari e disco intero, nel simulatore.
# Servizio di launchd messo nel disco solo dalle prove (prova-igpu-macos, input disco). Scrive sulla console (quindi
# sulla seriale) righe che cominciano con HMLA41: Safari (dove sta, versione, se il programma parte), il disco (df,
# diskutil, il registro di allarga-disco), la rete (indirizzo DHCP), i processori. Niente numeri di serie né indirizzi
# MAC: dell'indirizzo IP si scrive solo se c'è e la sua rete (10.0.2.x è quella finta di QEMU).
PATH=/usr/bin:/bin:/usr/sbin:/sbin
riapri() { exec >/dev/console 2>&1; }
riapri
p() { while IFS= read -r l; do echo "HMLA41 $1 $l"; done; }
dall() { /bin/ps -o etime= -p 1 2>/dev/null | awk -F'[-:]' '{n=NF; s=$n+60*$(n-1); if (n>=3) s+=3600*$(n-2); print s}'; }
S=/System/Cryptexes/App/System/Applications/Safari.app
giro() {
	riapri
	t=$(dall)
	echo "HMLA41 giro a $t s dall'avvio"
	# Safari: il collegamento in /Applications e il pacchetto nella cryptex App
	ls -ld /Applications/Safari.app 2>&1 | awk '{$3=$4=""; print}' | p "safari t=$t"
	for f in /Applications/Safari.app/Contents/MacOS/Safari "$S/Contents/MacOS/Safari"; do
		if [ -e "$f" ]; then echo "presente $f ($(stat -f %z "$f" 2>/dev/null) byte, $(file -b "$f" 2>/dev/null | cut -c1-90))"
		else echo "MANCA $f"; fi
	done | p "safari t=$t"
	echo "versione $(defaults read /Applications/Safari.app/Contents/Info CFBundleShortVersionString 2>&1 | head -1)" | p "safari t=$t"
	# il disco
	df -k / 2>&1 | p "df t=$t"
	diskutil info / 2>&1 | grep -E 'Container Total Space|Container Free Space|APFS Physical Store|Part of Whole|Volume Name' | p "diskutil t=$t"
	diskutil list 2>&1 | grep -E 'GUID_partition_scheme|Apple_APFS|EFI|APFS Container Scheme|Physical Store|^/dev' | p "lista t=$t"
	[ -f /Library/Logs/HackMate/allarga-disco.log ] && sed 's/^/registro: /' /Library/Logs/HackMate/allarga-disco.log | tail -40 | p "allarga t=$t"
	echo "servizio: plist $([ -f /Library/LaunchDaemons/org.hackmate.allarga-disco.plist ] && echo presente || echo tolto), script $([ -f /usr/local/hackmate/allarga-disco.sh ] && echo presente || echo tolto)" | p "allarga t=$t"
	# la rete
	ip=$(ipconfig getifaddr en0 2>/dev/null)
	echo "en0: ${ip:+indirizzo ${ip%.*}.x}${ip:-nessun indirizzo}; router $(ipconfig getoption en0 router 2>/dev/null | sed 's/\.[0-9]*$/.x/')" | p "rete t=$t"
	echo "processori: hw.ncpu=$(sysctl -n hw.ncpu) hw.activecpu=$(sysctl -n hw.activecpu)" | p "cpu t=$t"
}
sleep 240
giro
# Safari parte? Senza un utente collegato non può aprire finestre: si guarda solo se il programma si carica (librerie,
# firma, AnathemaAMFI) e resta acceso 40 secondi, o come esce.
if [ -x "$S/Contents/MacOS/Safari" ]; then
	"$S/Contents/MacOS/Safari" >/tmp/hml-safari.txt 2>&1 &
	pid=$!
	sleep 40
	if kill -0 "$pid" 2>/dev/null; then echo "HMLA41 safari-avvio: il programma è ancora acceso dopo 40 s (pid $pid)"; kill "$pid" 2>/dev/null
	else wait "$pid"; echo "HMLA41 safari-avvio: il programma è uscito con $?"; fi
	head -c 3000 /tmp/hml-safari.txt | p "safari-avvio"
fi
i=0
while [ $i -lt 5 ]; do sleep 300; giro; i=$((i + 1)); done
echo "HMLA41 fine a $(dall) s"
