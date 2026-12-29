#!/bin/sh
# La prova dei driver AMD (RX 570) sul «PC B85», per UN avvio solo. Sta solo nella chiavetta separata per la RX 570.
#   sudo /usr/local/hackmate/prova-rx570.sh            prepara la prova, chiede SI e riavvia
#   sudo /usr/local/hackmate/prova-rx570.sh annulla    toglie una prova preparata e non ancora partita
#   sudo /usr/local/hackmate/prova-rx570.sh stato      con che cosa è partito macOS adesso (niente numeri di serie)
# Copia la collezione con i driver AMD nella partizione EFI di questo stesso disco come \anathema\xkc-try.bin: il
# caricatore di Anathema la usa una volta e la rinomina xkc-tried.bin prima di partire. \anathema\xkc.bin, quella stabile,
# non si tocca mai. Insieme mette xreport (il rapporto, e il riavvio da solo dopo un panic) e xwatchdog-try: dopo quei
# secondi macOS si riavvia SEMPRE, anche se la prova va bene. Gli altri dischi non si aprono.
PATH=/usr/sbin:/usr/bin:/sbin:/bin; export PATH
Q=${HML_RX570:-/usr/local/hackmate/rx570}; SECONDI=1200
ferma() { echo "$*"; chiudi; exit 1; }
chiudi() { [ -z "$m" ] || { umount "$m" 2>/dev/null; rmdir "$m" 2>/dev/null; m=; }; }
apri() { # la partizione EFI del disco da cui è partito macOS: è la sua sola se dentro c'è il nostro caricatore
	d=$(diskutil info / 2>/dev/null | awk -F: '/APFS Physical Store/ {gsub(/ /, "", $2); print $2; exit}')
	[ -n "$d" ] || ferma "Non trovo il disco di macOS. Non ho cambiato niente."
	m=$(mktemp -d /private/tmp/hml-efi.XXXXXX) || { m=; ferma "Non riesco a creare una cartella. Non ho cambiato niente."; }
	mount -t msdos -o "$1,nobrowse" "/dev/${d%s[0-9]*}s1" "$m" 2>/dev/null || { rmdir "$m"; m=; ferma "La partizione di avvio non si apre. Non ho cambiato niente."; }
	A=$m/anathema; [ -s "$A/xkc.bin" ] || ferma "In questa partizione non c'è il caricatore di Anathema. Non ho cambiato niente."; }
scheda() { ioreg -rw0 -l -c IOPCIDevice 2>/dev/null | grep -qi 'pci1002,67df'; }
impronta() { shasum -a 256 "$1" 2>/dev/null | cut -c1-64; }

m=
[ "$(id -u)" = 0 ] || { echo "Scrivi «sudo» davanti al comando."; exit 1; }
case ${1:-} in
''|adesso) ;;
annulla)
	apri rw; rm -f "$A/xkc-try.bin" "$A/xkc-try.tmp" "$A/xwatchdog-try"; sync
	[ ! -e "$A/xkc-try.bin" ] || ferma "Non sono riuscito a togliere la prova."
	chiudi; echo "Prova tolta. Al prossimo avvio parte macOS normale."; exit 0 ;;
stato)
	k=$(kmutil showloaded 2>/dev/null || kextstat 2>/dev/null)
	# kmutil può non rispondere con questa collezione: allora si guarda chi si è agganciato alla scheda
	r=$(ioreg -rw0 -l -c IOAccelerator 2>/dev/null)
	if echo "$k" | grep -q 'com.apple.kext.AMDRadeonX4000' || echo "$r" | grep -q AMDRadeonX4000; then echo "Driver AMD: SI (questo è l'avvio di prova)"; else echo "Driver AMD: NO (questo è l'avvio normale)"; fi
	echo "Acceleratore: $(echo "$r" | sed -n 's/.*+-o \([A-Za-z0-9_]*\).*/\1/p' | sort -u | tr '\n' ' ')"
	echo "Driver Metal: $(echo "$r" | sed -n 's/.*"MetalPluginName" = "\([^"]*\)".*/\1/p' | sort -u | tr '\n' ' ')"
	system_profiler SPDisplaysDataType 2>/dev/null | grep -E 'Chipset|Metal|Resolution|Risoluzione|VRAM|UI Looks|Main Display|Schermo principale' | sed 's/^ */   /'
	echo "Acceso da: $(uptime | sed 's/.*up *//; s/,* *[0-9]* user.*//')"; exit 0 ;;
*) echo "Non conosco «$1»: lascia vuoto, oppure «annulla» o «stato»."; exit 1 ;;
esac

scheda || ferma "Qui non vedo una RX 570 (1002:67df). La prova è solo per quel PC: non ho cambiato niente."
[ -s "$Q/xkc-amd.bin" ] && [ "$(impronta "$Q/xkc-amd.bin")" = "$(cat "$Q/xkc-amd.sha256" 2>/dev/null)" ] || ferma "Il file dei driver AMD manca o è rovinato. Non ho cambiato niente."
if [ "${1:-}" != adesso ]; then
	echo "Il PC si riavvia UNA volta con i driver AMD. Salva e chiudi tutto."
	echo "Dopo circa $((SECONDI / 60)) minuti si riavvia da solo, anche se va tutto bene, e torna macOS normale."
	printf 'Scrivi SI per cominciare: '; read -r r; case $r in SI|si|Si|sì|Sì|SÌ) ;; *) echo "Non ho cambiato niente."; exit 0 ;; esac
fi
apri rw; rm -f "$A/xkc-tried.bin" "$A/xkc-try.bin" "$A/xkc-try.tmp"
# il posto per due copie (il caricatore scrive xkc-tried.bin prima di togliere xkc-try.bin) e 8 MB per i registri
serve=$(($(stat -f %z "$Q/xkc-amd.bin") / 512 + 16384)); libero=$(df -k "$m" | awk 'NR == 2 {print $4}')
[ "${libero:-0}" -ge "$serve" ] || ferma "Nella partizione di avvio non c'è posto ($libero KB, ne servono $serve). La prova non parte."
# prima il guardiano e il rapporto, per ultima la collezione, con un cambio di nome: a metà non c'è niente da avviare
printf '%s\n' "$SECONDI" >"$A/xwatchdog-try" && printf '1\n' >"$A/xreport" && cp "$Q/xkc-amd.bin" "$A/xkc-try.tmp" && sync \
	&& cmp -s "$Q/xkc-amd.bin" "$A/xkc-try.tmp" && [ "$(cat "$A/xwatchdog-try")" = "$SECONDI" ] && mv "$A/xkc-try.tmp" "$A/xkc-try.bin" \
	|| { rm -f "$A/xkc-try.tmp" "$A/xkc-try.bin" "$A/xwatchdog-try"; ferma "Non sono riuscito a preparare la prova. Al prossimo avvio parte macOS normale."; }
sync; chiudi
echo "Prova pronta: il PC si riavvia adesso."
/sbin/shutdown -r now
