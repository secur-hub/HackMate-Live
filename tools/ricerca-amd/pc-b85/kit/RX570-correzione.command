#!/bin/sh
# RX570-correzione.command: la correzione per la RX 570 del «PC B85», da lanciare dal macOS 27 del disco USB della prova
# (chiavetta-rx570-b85). Si apre con un doppio clic dalla Scrivania; se non parte: Terminale, «sh ~/Desktop/RX570-correzione.command».
#
#   (niente)     la prima volta prepara la prova «una volta sola» con la correzione e riavvia; dopo la prova raccoglie
#                i risultati in RX570-risultati.zip sulla Scrivania
#   raccogli     fa lo zip dei risultati sulla Scrivania
#   stato        con che cosa è partito macOS adesso e a che punto è la prova
#   ripristina   toglie tutto quello che ha messo questo file (prima salva lo zip, se ci sono risultati non raccolti)
#   Solo per chi aiuta da lontano: «variante N» prepara un'altra prova (1 = la correzione, 2 = driver AMD come nella prima
#   prova, solo con la diagnosi), «ancora» ripete la variante 1 dopo una prova già fatta.
#
# Che cosa fa la correzione (variante 1): parte con i driver AMD come nella prova di prima, ma senza l'acceleratore AMD
# (com.apple.kext.AMDRadeonX4000): restano controller, framebuffer e uscite della scheda, la scrivania si disegna senza
# Metal come nell'avvio normale. Così si separa «l'uscita HDMI non manda il segnale» da «Metal non disegna». La collezione
# si cambia QUI, sul PC, partendo da /usr/local/hackmate/rx570/xkc-amd.bin che è già nel disco: pochi byte dell'elenco dei
# kext (righe «cambia» qui sotto), con il controllo dell'impronta prima e dopo. In questo file non c'è nessun file di Apple.
# In ogni avvio di prova una diagnosi salva da sola, dopo 3, 8 e 15 minuti, nella partizione EFI (anathema/prova-rx570/N):
# cattura dello schermo, ioreg della scheda e delle uscite, system_profiler, registro del kernel dall'inizio, kext caricati.
# Tutto il resto come prova-rx570.sh: \anathema\xkc.bin (la stabile) non si tocca, xkc-try.bin si usa una volta sola, dopo
# 20 minuti il guardiano riavvia sempre e torna macOS normale.
PATH=/usr/sbin:/usr/bin:/sbin:/bin; export PATH
VERSIONE=73141d85
Q=${HML_RX570:-/usr/local/hackmate/rx570}; K=/usr/local/hackmate/rx570-kit; L=/Library/Logs/HackMate/rx570-kit
PL=/Library/LaunchDaemons/org.hackmate.rx570-diagnosi.plist; SECONDI=1200
SHA_AMD=e2591bd210e31892822dc5ee68272a0c5a6f75a24bac1550413a54dda27ace05
SHA_V1=837e1cb34575562e2c48ee4e896343842d29f0a1adf3b874446ba18e199ccf45
CORREZIONE_V1='
cambia 37898965 65 58 AMDBaffinGraphicsAccelerator
cambia 37900599 65 58 AMDEllesmereGraphicsAccelerator
'

if [ "$(id -u)" != 0 ]; then
	echo "Serve la password del Mac (quella dell'accesso). Mentre la scrivi non si vede niente: è normale."
	exec sudo /bin/sh "$0" "$@"
fi
UTENTE=${SUDO_USER:-}; [ -n "$UTENTE" ] && [ "$UTENTE" != root ] || UTENTE=$(stat -f %Su /dev/console 2>/dev/null)
CASA=$(dscl . -read "/Users/$UTENTE" NFSHomeDirectory 2>/dev/null | awk '{print $2}'); [ -d "$CASA" ] || CASA=/Users/$UTENTE
ZIP=$CASA/Desktop/RX570-risultati.zip
IO=$(cd "$(dirname "$0")" 2>/dev/null && pwd)/$(basename "$0")

m=
ferma() { echo "$*"; chiudi; exit 1; }
chiudi() { [ -z "$m" ] || { umount "$m" 2>/dev/null; rmdir "$m" 2>/dev/null; m=; }; }
apri() { # la partizione EFI del disco da cui è partito macOS ($1 = rw o rdonly)
	d=$(diskutil info / 2>/dev/null | awk -F: '/APFS Physical Store/ {gsub(/ /, "", $2); print $2; exit}')
	[ -n "$d" ] || ferma "Non trovo il disco di macOS. Non ho cambiato niente."
	m=$(mktemp -d /private/tmp/hml-efi.XXXXXX) || { m=; ferma "Non riesco a creare una cartella. Non ho cambiato niente."; }
	i=0; until mount -t msdos -o "$1,nobrowse" "/dev/${d%s[0-9]*}s1" "$m" 2>/dev/null; do
		i=$((i + 1)); [ $i -lt 6 ] || { rmdir "$m"; m=; ferma "La partizione di avvio non si apre. Non ho cambiato niente."; }; sleep 5; done
	A=$m/anathema; [ -s "$A/xkc.bin" ] || ferma "In questa partizione non c'è il caricatore di Anathema. Non ho cambiato niente."; }
impronta() { shasum -a 256 "$1" 2>/dev/null | cut -c1-64; }
scheda() { ioreg -rw0 -l -c IOPCIDevice 2>/dev/null | grep -qi 'pci1002,67df'; }
byte() { dd if="$1" bs=1 skip="$2" count=1 2>/dev/null | od -An -tx1 | tr -d ' \n'; }
ottale() { printf '\\%03o' "0x$1"; }

collezione() { # collezione VARIANTE: prepara in $K la collezione di quella variante e scrive il suo percorso in $C
	[ -s "$Q/xkc-amd.bin" ] && [ "$(impronta "$Q/xkc-amd.bin")" = "$SHA_AMD" ] \
		|| ferma "Il file dei driver AMD manca o non è quello atteso. Non ho cambiato niente."
	case $1 in
	2) C=$Q/xkc-amd.bin ;;
	1) C=$K/xkc-amd-v1.bin
		[ -s "$C" ] && [ "$(impronta "$C")" = "$SHA_V1" ] && return 0
		mkdir -p "$K" && chmod 755 "$K" || ferma "Non riesco a creare $K. Non ho cambiato niente."
		rm -f "$C" "$C.tmp"; cp "$Q/xkc-amd.bin" "$C.tmp" || ferma "Non riesco a copiare la collezione. Non ho cambiato niente."
		echo "$CORREZIONE_V1" | while read -r cosa pos vecchio nuovo resto; do
			[ "$cosa" = cambia ] || continue
			[ "$(byte "$C.tmp" "$pos")" = "$vecchio" ] || { echo "ERRORE byte $pos"; exit 1; }
			printf "$(ottale "$nuovo")" | dd of="$C.tmp" bs=1 seek="$pos" count=1 conv=notrunc 2>/dev/null
			[ "$(byte "$C.tmp" "$pos")" = "$nuovo" ] || { echo "ERRORE byte $pos"; exit 1; }
		done | grep -q ERRORE && { rm -f "$C.tmp"; ferma "La correzione non si applica (byte diversi). Non ho cambiato niente."; }
		[ "$(impronta "$C.tmp")" = "$SHA_V1" ] || { rm -f "$C.tmp"; ferma "Dopo la correzione l'impronta non torna. Non ho cambiato niente."; }
		mv "$C.tmp" "$C" ;;
	*) ferma "Variante sconosciuta: $1" ;;
	esac; }

metti_diagnosi() { # il servizio che fotografa la situazione negli avvii di prova (solo su questo disco, si toglie con ripristina)
	mkdir -p "$K" "$L" && chmod 755 "$K" && chmod 700 "$L" || ferma "Non riesco a creare $K."
	cat > "$K/diagnosi.sh" <<'DIAGNOSI'
#!/bin/sh
# La diagnosi della prova della RX 570 (RX570-correzione.command). Gira a ogni avvio, fa qualcosa solo nell'avvio di prova.
PATH=/usr/sbin:/usr/bin:/sbin:/bin; export PATH
K=/usr/local/hackmate/rx570-kit; L=/Library/Logs/HackMate/rx570-kit
dico() { echo "$(date '+%F %T') $*" >> "$L/diagnosi.log"; echo "HMLKIT $*" > /dev/console 2>/dev/null; }
acceso() { b=$(sysctl -n kern.boottime | sed 's/.*sec = \([0-9]*\).*/\1/'); echo $(( $(date +%s) - b )); }
efi() { # efi rw|rdonly: monta la partizione EFI in $m
	p=$(diskutil info / 2>/dev/null | awk -F: '/APFS Physical Store/ {gsub(/ /, "", $2); print $2; exit}'); [ -n "$p" ] || return 1
	m=$(mktemp -d /private/tmp/hml-kit.XXXXXX) || return 1
	i=0; until mount -t msdos -o "$1,nobrowse" "/dev/${p%s[0-9]*}s1" "$m" 2>/dev/null; do
		i=$((i + 1)); [ $i -lt 24 ] || { rmdir "$m"; return 1; }; sleep 5; done; }
via() { umount "$m" 2>/dev/null; rmdir "$m" 2>/dev/null; }
umask 022; mkdir -p "$L"
i=0; until diskutil info / >/dev/null 2>&1 || [ $i -ge 60 ]; do sleep 5; i=$((i + 1)); done
if [ -f "$K/attesa" ]; then
	efi rdonly || { dico "partizione EFI non aperta"; exit 0; }
	if [ -f "$m/anathema/xkc-tried.bin" ] && [ ! -f "$m/anathema/xkc-try.bin" ]; then via; mv "$K/attesa" "$K/corso"
	else via; dico "c'è una prova pronta, ma questo non è l'avvio di prova"; exit 0; fi
elif [ -f "$K/corso" ]; then n=$(cut -d' ' -f1 "$K/corso"); mv "$K/corso" "$K/finita-${n:-0}"; dico "prova ${n:-0} finita: questo è l'avvio normale"; exit 0
else exit 0; fi
read -r N V < "$K/corso"; D=$L/$N; mkdir -p "$D"; dico "avvio di prova $N (variante $V)"
for t in 180 480 900; do
	a=$(acceso); [ "$a" -ge "$t" ] || sleep $((t - a))
	T=$D/$((t / 60))min; mkdir -p "$T"; dico "fotografia a $((t / 60)) minuti"
	{ date; uptime; sw_vers 2>/dev/null; } > "$T/quando.txt" 2>&1
	u=$(stat -f %u /dev/console 2>/dev/null)
	screencapture -x -t png "$T/schermo.png" 2>"$T/schermo-errore.txt" || true
	[ -s "$T/schermo.png" ] || { [ -z "$u" ] || launchctl asuser "$u" screencapture -x -t png "$T/schermo.png" 2>>"$T/schermo-errore.txt" || true; }
	system_profiler SPDisplaysDataType > "$T/schermi.txt" 2>&1
	ioreg -lw0 -p IOService > "$T/ioreg-tutto.tmp" 2>/dev/null
	# il ramo della scheda (1002:67df) con tutto quello che sta sotto: controller, framebuffer, uscite, display0
	ioreg -lw0 -r -c IOPCIDevice 2>/dev/null | awk '/^\+-o/ {if (own) printf "%s", b; b = ""; own = 0; mio = 1; s++} /\+-o/ && !/^\+-o/ {mio = 0}
		{b = b $0 "\n"; if (mio && /pci1002,67df/) own = 1} END {if (own) printf "%s", b}' \
		| awk '/"ATY,bin_image" = </ {v = $0; sub(/.*= </, "", v); sub(/>.*/, "", v); printf "    \"ATY,bin_image\" = (%d byte, tolta dal file)\n", length(v) / 2; next} {print}' > "$T/ioreg-scheda.txt"
	# la VBIOS che il driver ha letto: solo lunghezza e impronta, mai il contenuto
	h=$(grep -o '"ATY,bin_image" = <[0-9a-f]*>' "$T/ioreg-tutto.tmp" | head -1 | sed 's/.*<//; s/>//')
	if [ -z "$h" ]; then echo "ATY,bin_image: non c'è" > "$T/vbios-letta.txt"
	else { echo "ATY,bin_image: $((${#h} / 2)) byte"; printf '%s' "$h" | xxd -r -p 2>/dev/null | shasum -a 256 | sed 's/ .*//; s/^/sha256 /'; } > "$T/vbios-letta.txt"; fi; h=
	grep -iE 'Clamshell|AppleClamshell|IOFramebuffer|AMDFramebuffer|AtiFb|connector|display0|AppleDisplay|IODisplayConnect|IOAccel|AMDRadeon|AMD9500' "$T/ioreg-tutto.tmp" \
		| grep -v 'ATY,bin_image' | cut -c1-400 > "$T/ioreg-righe.txt"
	rm -f "$T/ioreg-tutto.tmp"
	(kmutil showloaded 2>/dev/null || kextstat 2>/dev/null) > "$T/kext.txt" 2>&1
	pmset -g > "$T/pmset.txt" 2>&1
	dmesg > "$T/dmesg.tmp" 2>&1; tail -c 3000000 "$T/dmesg.tmp" > "$T/dmesg.txt"; rm -f "$T/dmesg.tmp"
	log show --boot --style compact --predicate 'process == "kernel"' 2>"$T/log-errore.txt" \
		| grep -aiE 'AMD|ATI[^O]|Radeon|Accel|Framebuffer|AtiFb|display|HDMI|DP[ :]|connector|VBIOS|bin_image|EDID|DCE|Clamshell|PE(En|Dis)ableScreen|PowerPlay|PPLIB|CAIL|ATOM|hotplug|HPD|link|WSAA' \
		| tail -c 3000000 > "$T/kernel-amd.txt"
	[ -s "$T/kernel-amd.txt" ] || log show --boot --style compact 2>>"$T/log-errore.txt" | grep -a 'kernel' \
		| grep -aiE 'AMD|Radeon|Accel|Framebuffer|AtiFb|display|HDMI|connector|VBIOS|bin_image|EDID|Clamshell|PE(En|Dis)ableScreen|PPLIB|CAIL|ATOM|WSAA' | tail -c 3000000 > "$T/kernel-amd.txt"
	log show --boot --style compact --predicate 'process == "WindowServer"' 2>>"$T/log-errore.txt" | grep -aiE 'display|metal|GPU|FB|error|fail|connect' | tail -c 1500000 > "$T/windowserver.txt"
	# nella partizione EFI (anathema/prova-rx570/N/MINUTI), così si legge anche da un altro computer
	if efi rw; then
		libero=$(df -k "$m" | awk 'NR == 2 {print $4}'); serve=$(( $(du -sk "$T" | cut -f1) + 4096 ))
		if [ "${libero:-0}" -gt "$serve" ]; then mkdir -p "$m/anathema/prova-rx570/$N" && cp -R "$T" "$m/anathema/prova-rx570/$N/" && dico "salvata nella EFI: prova-rx570/$N/${T##*/}"
		else dico "poco posto nella EFI ($libero KB): fotografia solo nel disco"; fi; sync; via
	else dico "EFI non aperta: fotografia solo nel disco"; fi
done
dico "diagnosi finita"
DIAGNOSI
	chmod 755 "$K/diagnosi.sh"
	cat > "$PL" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key><string>org.hackmate.rx570-diagnosi</string>
	<key>ProgramArguments</key><array><string>/bin/sh</string><string>/usr/local/hackmate/rx570-kit/diagnosi.sh</string></array>
	<key>RunAtLoad</key><true/>
</dict>
</plist>
PLIST
	chown root:wheel "$PL" && chmod 644 "$PL" && plutil -lint "$PL" >/dev/null 2>&1 || ferma "Il servizio della diagnosi non si installa."; }

prova() { # prova VARIANTE: prepara la prova per il prossimo avvio
	scheda || ferma "Qui non vedo una RX 570 (1002:67df). Questo file è solo per quel PC: non ho cambiato niente."
	collezione "$1"; metti_diagnosi
	n=$(( $(cat "$K/numero" 2>/dev/null || echo 0) + 1 ))
	apri rw; rm -f "$A/xkc-tried.bin" "$A/xkc-try.bin" "$A/xkc-try.tmp"
	serve=$(($(stat -f %z "$C") / 512 + 16384)); libero=$(df -k "$m" | awk 'NR == 2 {print $4}')
	[ "${libero:-0}" -ge "$serve" ] || ferma "Nella partizione di avvio non c'è posto ($libero KB, ne servono $serve). La prova non parte."
	printf '%s\n' "$SECONDI" >"$A/xwatchdog-try" && printf '1\n' >"$A/xreport" && cp "$C" "$A/xkc-try.tmp" && sync \
		&& cmp -s "$C" "$A/xkc-try.tmp" && [ "$(cat "$A/xwatchdog-try")" = "$SECONDI" ] && mv "$A/xkc-try.tmp" "$A/xkc-try.bin" \
		|| { rm -f "$A/xkc-try.tmp" "$A/xkc-try.bin" "$A/xwatchdog-try"; ferma "Non sono riuscito a preparare la prova. Al prossimo avvio parte macOS normale."; }
	sync; chiudi
	echo "$n" > "$K/numero"; echo "$n $1 $(date +%s) $VERSIONE" > "$K/attesa"; rm -f "$K/corso"; sync; }

raccogli() {
	ls "$K" 2>/dev/null | grep -qE '^finita-|^corso$' || [ -d "$L" ] || { echo "Non ci sono ancora risultati da raccogliere."; return 1; }
	T=$(mktemp -d /private/tmp/hml-zip.XXXXXX) || ferma "Non riesco a creare una cartella."; R=$T/RX570-risultati; mkdir -p "$R"
	apri rdonly
	[ ! -d "$A/prova-rx570" ] || cp -R "$A/prova-rx570" "$R/efi-prova-rx570"
	for f in report.txt kernel-prev.log boot-try.log boot.log; do [ ! -f "$A/$f" ] || cp "$A/$f" "$R/"; done
	ls -l "$A" > "$R/elenco-efi.txt" 2>&1; chiudi
	[ ! -d "$L" ] || cp -R "$L" "$R/disco-rx570-kit"
	for c in $(ls /Library/Logs/HackMate/avvii 2>/dev/null | grep -E '^[0-9]{4}-' | sort | tail -4); do cp -R "/Library/Logs/HackMate/avvii/$c" "$R/avvio-$c"; done
	{ echo "kit $VERSIONE"; cat "$K/numero" 2>/dev/null; ls -l "$K" 2>/dev/null; date; } > "$R/kit.txt"
	system_profiler SPDisplaysDataType > "$R/schermi-adesso.txt" 2>&1
	rm -f "$ZIP"; ( cd "$T" && ditto -c -k --sequesterRsrc --keepParent RX570-risultati "$ZIP" ) && chown "$UTENTE" "$ZIP" 2>/dev/null
	rm -rf "$T"; [ -s "$ZIP" ] || ferma "Lo zip non si è creato."
	for f in $(ls "$K" | grep '^finita-'); do mv "$K/$f" "$K/raccolta-${f#finita-}"; done
	echo "Fatto: sulla Scrivania c'è RX570-risultati.zip ($(( $(stat -f %z "$ZIP") / 1024 )) KB). Mandalo a chi ti aiuta."; }

ripristina() {
	{ ls "$K" 2>/dev/null | grep -qE '^finita-|^corso$'; } && raccogli
	[ ! -f "$K/fissa" ] || togli_fissa
	apri rw; rm -f "$A/xkc-try.bin" "$A/xkc-try.tmp"; [ -f "$A/xkc-tried.bin" ] || rm -f "$A/xwatchdog-try"
	rm -rf "$A/prova-rx570"; sync; [ ! -e "$A/xkc-try.bin" ] || ferma "Non sono riuscito a togliere la prova."; chiudi
	launchctl bootout system/org.hackmate.rx570-diagnosi 2>/dev/null; rm -f "$PL"; rm -rf "$K" "$L"
	[ ! -e "$PL" ] && [ ! -e "$K" ] || ferma "Non sono riuscito a togliere tutto."
	echo "Tolto tutto. macOS parte normale; i risultati, se c'erano, sono in RX570-risultati.zip sulla Scrivania."; }

fissa() { # fissa VARIANTE: la collezione della variante diventa quella di tutti gli avvii (solo dopo una prova fatta)
	scheda || ferma "Qui non vedo una RX 570 (1002:67df). Non ho cambiato niente."
	ls "$K" 2>/dev/null | grep -qE '^(finita|raccolta)-' || ferma "Prima serve una prova fatta (doppio clic, prova, riavvio). Non ho cambiato niente."
	[ -z "${HML_KIT_SI:-}" ] && {
		echo "Da adesso macOS parte SEMPRE con i driver AMD della variante $1. Fallo solo se nella prova hai visto la Scrivania."
		echo "Per tornare indietro: questo file con «togli-fissa», oppure dalla chiavetta HackMate rimetti anathema/xkc-stabile.bin come xkc.bin."
		printf 'Scrivi SI per renderla fissa: '; read -r r; case $r in SI|si|Si|sì|Sì|SÌ) ;; *) echo "Non ho cambiato niente."; exit 0 ;; esac; }
	collezione "$1"; apri rw
	rm -f "$A/xkc-try.bin" "$A/xkc-try.tmp"
	if [ ! -f "$A/xkc-stabile.bin" ]; then
		cp "$A/xkc.bin" "$A/xkc-stabile.tmp" && sync && cmp -s "$A/xkc.bin" "$A/xkc-stabile.tmp" && mv "$A/xkc-stabile.tmp" "$A/xkc-stabile.bin" \
			|| { rm -f "$A/xkc-stabile.tmp"; ferma "Non riesco a salvare la collezione di adesso. Non ho cambiato niente."; }
	fi
	serve=$(($(stat -f %z "$C") / 1024 + 8192)); libero=$(df -k "$m" | awk 'NR == 2 {print $4}')
	[ "${libero:-0}" -ge "$serve" ] || ferma "Nella partizione di avvio non c'è posto ($libero KB, ne servono $serve). Non ho cambiato niente."
	cp "$C" "$A/xkc-nuova.tmp" && sync && cmp -s "$C" "$A/xkc-nuova.tmp" && mv "$A/xkc-nuova.tmp" "$A/xkc.bin" && sync \
		|| { rm -f "$A/xkc-nuova.tmp"; cp "$A/xkc-stabile.bin" "$A/xkc.bin"; sync; ferma "Non sono riuscito a metterla: ho rimesso quella di prima."; }
	cmp -s "$C" "$A/xkc.bin" || { cp "$A/xkc-stabile.bin" "$A/xkc.bin"; sync; ferma "La copia non torna: ho rimesso quella di prima."; }
	echo "$1 $(impronta "$C") $(date +%s) $VERSIONE" > "$K/fissa"; chiudi
	echo "Fatto: da adesso macOS parte con i driver AMD (variante $1). Riavvia quando vuoi."; }

togli_fissa() {
	apri rw
	[ -f "$A/xkc-stabile.bin" ] || ferma "Non c'è una collezione salvata (xkc-stabile.bin): niente da togliere."
	cp "$A/xkc-stabile.bin" "$A/xkc-nuova.tmp" && sync && cmp -s "$A/xkc-stabile.bin" "$A/xkc-nuova.tmp" && mv "$A/xkc-nuova.tmp" "$A/xkc.bin" && sync \
		|| { rm -f "$A/xkc-nuova.tmp"; ferma "Non sono riuscito a rimettere quella di prima."; }
	chiudi; rm -f "$K/fissa"
	echo "Fatto: al prossimo avvio macOS parte come prima della correzione."; }

pulisci() { # toglie da Scrivania e Download i file vecchi della prova RX 570 (zip di registri e risultati, script vecchi), tranne questo
	for d in "$CASA/Desktop" "$CASA/Downloads"; do
		[ -d "$d" ] || continue
		find "$d" -maxdepth 2 \( -iname 'registri-rx570*' -o -iname 'RX570-risultati*' -o -iname 'RX570-registri*' \
			-o -iname 'RX570-rendi-fissa*' -o -iname 'RX570-correzione*' \) 2>/dev/null
	done | sort -r | while IFS= read -r f; do
		[ "$f" = "$IO" ] && continue
		case $IO in "$f"/*) continue ;; esac
		[ -e "$f" ] || continue
		rm -rf "$f" && echo "Tolto il file vecchio: ${f#"$CASA"/}"
	done; }

stato() {
	echo "Correzione RX 570, versione $VERSIONE"
	if [ -f "$K/attesa" ]; then echo "Prova pronta per il prossimo avvio: $(cat "$K/attesa")"
	elif [ -f "$K/corso" ]; then echo "Questo è l'avvio di prova: $(cat "$K/corso")"
	else echo "Prove fatte: $(cat "$K/numero" 2>/dev/null || echo 0)"; fi
	[ ! -f "$K/fissa" ] || echo "Correzione fissa: $(cat "$K/fissa")"
	[ ! -f "$L/diagnosi.log" ] || tail -5 "$L/diagnosi.log"
	[ ! -x /usr/local/hackmate/prova-rx570.sh ] || /bin/sh /usr/local/hackmate/prova-rx570.sh stato; }

riavvia() {
	echo "Prova pronta. Il PC si riavvia tra 10 secondi."
	echo "Non toccare niente per 25 minuti. Solo: dopo 5 minuti stacca e riattacca il cavo HDMI dalla scheda video."
	sleep 10; /sbin/shutdown -r now; }

chiedi() {
	[ -n "${HML_KIT_SI:-}" ] && return 0
	echo "Il PC si riavvia UNA volta con i driver AMD e la correzione. Salva e chiudi tutto."
	echo "Dopo circa 20 minuti si riavvia da solo, anche se va tutto bene, e torna macOS normale."
	printf 'Scrivi SI per cominciare: '; read -r r; case $r in SI|si|Si|sì|Sì|SÌ) ;; *) echo "Non ho cambiato niente."; exit 0 ;; esac; }

case ${1:-} in
'')
	if ls "$K" 2>/dev/null | grep -q '^finita-'; then raccogli
	elif [ -f "$K/corso" ]; then echo "Sei nell'avvio di prova: aspetta che il PC si riavvii da solo, poi riapri questo file."
	elif [ -f "$K/attesa" ]; then echo "La prova è già pronta: parte al prossimo riavvio."
	elif [ -s "$K/numero" ]; then raccogli; echo "La prova è già stata fatta: aspetta chi ti aiuta prima di rifarla."
	else chiedi; pulisci; prova 1; riavvia; fi ;;
raccogli) raccogli ;;
stato) stato ;;
ripristina) ripristina ;;
ancora) chiedi; pulisci; prova 1; riavvia ;;
variante) chiedi; pulisci; prova "${2:?quale variante: 1 o 2}"; riavvia ;;
pulisci) pulisci ;;
fissa) fissa "${2:-1}" ;;
togli-fissa) togli_fissa ;;
*) echo "Non conosco «$1»: lascia vuoto, oppure raccogli, stato, ripristina, fissa, togli-fissa, pulisci."; exit 1 ;;
esac
