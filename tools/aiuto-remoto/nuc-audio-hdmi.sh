#!/bin/sh
# HackMate, NUC8 BE: spegne (e riaccende) l'audio HDMI di macOS 27, per chi è installato con IOAudioHDA.
# Da dentro macOS, nel Terminale (chi sta al PC scrive la password):
#     sudo sh nuc-audio-hdmi.sh stato       che cosa c'è adesso (non cambia niente)
#     sudo sh nuc-audio-hdmi.sh spegni      niente uscita HDMI (poi si riavvia)
#     sudo sh nuc-audio-hdmi.sh accendi     l'audio HDMI torna com'era (poi si riavvia)
#     sudo sh nuc-audio-hdmi.sh ripristina  rimette la copia della collezione presa prima della prima modifica
# Dalla live (F9 -> shell, già root) vale lo stesso, senza sudo: serve se macOS non parte più.
#
# Cosa cambia: solo IOAudioHDA dentro la collezione dei driver (\anathema\xkc.bin nella partizione EFI del disco di
# macOS), al suo posto, pochi byte all'inizio di tre sue funzioni. Nessun file da scaricare, nessun driver nuovo.
#   detectDigitalSinks    risponde «nessun monitor con l'audio»: nessuna uscita HDMI/DisplayPort;
#   enableIntelHDMICodec  ritorna subito: il codec audio della grafica resta come l'ha lasciato il BIOS;
#   waitForIntelGraphics  risponde «non aspettare»: nessuna attesa del driver dello schermo.
# È lo stesso effetto dell'argomento -iahdanohdmi di tools/ricerca-igpu/ioaudiohda-senza-hdmi.patch (ramo prova/h8),
# senza ricompilare: restano le prese del Realtek (cuffie, microfono). Le funzioni si trovano dalle frasi che scrivono nel
# registro (una per funzione), non da indirizzi fissi, quindi vale per ogni IOAudioHDA 2.0.0 installato dalla live.
# Se qualcosa non è come atteso non scrive niente. La prima volta la collezione com'era si salva: da macOS in
# /Users/Shared/HackMate, dalla live nella chiavetta (HML-MACOS27/hackmate-nuc), se c'è posto.
# IOAudioHDA: https://github.com/chris1111/IOAudioHDA (GPL-3.0, di chris1111). Questo script è di HackMate-Live.
set -u
ok() { echo; echo "$*"; exit 0; }
no() { echo; echo "NON FATTO: $*"; exit 1; }
cosa=${1:-stato}
case $cosa in stato|spegni|accendi|ripristina) ;; *) no "uso: sudo sh $0 stato|spegni|accendi|ripristina" ;; esac
[ "$(id -u)" = 0 ] || no "scrivi sudo prima del comando: sudo sh $0 $cosa"
export LC_ALL=C
SISTEMA=$(uname -s)
echo "== Audio HDMI del NUC8 BE: $cosa ($SISTEMA)"

# --- la partizione EFI con l'installazione di HackMate ----------------------------------------------------------------
M=; SMONTA=; B=
trap '[ -z "$SMONTA" ] || smonta' EXIT
if [ -n "${HML_XKC:-}" ]; then   # solo per le prove: una collezione qualsiasi, con la copia accanto
	M=$(dirname "$(dirname "$HML_XKC")"); B=$(dirname "$HML_XKC")/copia; SISTEMA=prova
elif [ "$SISTEMA" = Darwin ]; then
	B=/Users/Shared/HackMate
	smonta() { /usr/sbin/diskutil unmount "$SMONTA" >/dev/null 2>&1; }
	for d in $(/usr/sbin/diskutil list 2>/dev/null | awk '$2 == "EFI" && $NF ~ /^disk[0-9]+s[0-9]+$/ {print $NF}'); do
		punto() { /usr/sbin/diskutil info "$1" 2>/dev/null | sed -n 's/^ *Mount Point: *\(\/.*\)$/\1/p' | head -1; }
		mp=$(punto "$d"); nostro=
		if [ -z "$mp" ]; then
			/usr/sbin/diskutil mount "$d" >/dev/null 2>&1 || continue
			mp=$(punto "$d"); nostro=1
		fi
		if [ -n "$mp" ] && [ -f "$mp/anathema/xkc.bin" ] && [ -f "$mp/anathema/hackmate-installato.json" ]; then
			M=$mp; [ -z "$nostro" ] || SMONTA=$d; echo "partizione EFI: /dev/$d"; break
		fi
		[ -z "$nostro" ] || /usr/sbin/diskutil unmount "$d" >/dev/null 2>&1
	done
else
	B=
	T=/mnt/hml-audio-hdmi; mkdir -p $T
	smonta() { umount "$SMONTA" 2>/dev/null; }
	: > /tmp/hml-audio-hdmi.lista
	for p in $(lsblk -lnpo NAME,FSTYPE 2>/dev/null | awk '$2 == "vfat" {print $1}'); do
		mount -o ro "$p" $T 2>/dev/null || continue
		[ -f $T/anathema/xkc.bin ] && [ -f $T/anathema/hackmate-installato.json ] && echo "$p" >> /tmp/hml-audio-hdmi.lista
		umount $T
	done
	n=$(wc -l < /tmp/hml-audio-hdmi.lista | tr -d ' ')
	p=
	if [ "$n" = 1 ]; then p=$(cat /tmp/hml-audio-hdmi.lista)
	elif [ "$n" != 0 ]; then
		echo "Ho trovato più dischi con macOS 27:"; i=0
		while read -r x; do i=$((i + 1)); echo "  $i) $x  $(lsblk -dno SIZE,MODEL "/dev/$(lsblk -no PKNAME "$x" | head -1)" 2>/dev/null | tr -s ' ')"; done < /tmp/hml-audio-hdmi.lista
		printf "Scrivi il numero e premi Invio: "; read -r k < /dev/tty
		p=$(sed -n "${k}p" /tmp/hml-audio-hdmi.lista); [ -n "$p" ] || no "numero non valido."
	fi
	if [ -n "$p" ]; then
		echo "partizione EFI: $p"
		if [ "$cosa" = stato ]; then mount -o ro "$p" $T || no "non riesco ad aprire la partizione EFI."
		else mount "$p" $T || no "non riesco ad aprire la partizione EFI."; fi
		M=$T; SMONTA=$T
	fi
fi
[ -n "$M" ] || no "non trovo la partizione EFI di un macOS 27 installato da HackMate."
X=$M/anathema/xkc.bin

# --- IOAudioHDA nella collezione ----------------------------------------------------------------------------------------
# intestazione della collezione (Anathema, kcbuild.py): «ANAXKC», base, grandezza, posto e lunghezza dell'elenco dei kext
hx() { od -An -v -tx1 | tr -s ' \t' '\n\n' | sed '/^$/d'; }
testa=$(head -c 40 "$X" | hx | awk '
	BEGIN { for (i = 0; i < 256; i++) v[sprintf("%02x", i)] = i }
	{ b[NR - 1] = v[$1] }
	function u32(o) { return b[o] + b[o + 1] * 256 + b[o + 2] * 65536 + b[o + 3] * 16777216 }
	END {
		if (NR != 40 || u32(0) != 1480674881 || u32(4) != 17227 || u32(28) || u32(36)) { print "no"; exit }
		printf "%.0f %.0f %.0f\n", u32(8), u32(24), u32(32)
	}')
[ "$testa" != no ] && [ -n "$testa" ] || no "$X non è una collezione di Anathema che conosco."
set -- $testa; base=$1; elenco=$2; lungo=$3
# dall'elenco (XML): dove sta IOAudioHDA (indirizzo, in decimale, e grandezza)
kext=$(tail -c +$((64 + elenco + 1)) "$X" | head -c "$lungo" | tr -d '\0' | awk -v base="$base" '
	function lo32(s,   r, i) { r = 0; for (i = 1; i <= length(s); i++) r = (r * 10 + substr(s, i, 1)) % 4294967296; return r }
	{
		riga = $0; o = gsub(/<dict>/, "&", riga); c = gsub(/<\/dict>/, "&", riga)
		if (d == 2) {
			if (match(riga, /<key>[^<]*<\/key>/)) { k = substr(riga, RSTART + 5, RLENGTH - 11); riga = substr(riga, RSTART + RLENGTH) }
			if (k != "" && riga ~ /</) {
				if (k == "CFBundleIdentifier" && match(riga, /<string>[^<]*<\/string>/)) id = substr(riga, RSTART + 8, RLENGTH - 17)
				if (k == "_PrelinkExecutableLoadAddr" && match(riga, />[0-9]+</)) ind = substr(riga, RSTART + 1, RLENGTH - 2)
				if (k == "_PrelinkExecutableSize" && match(riga, />[0-9]+</)) gr = substr(riga, RSTART + 1, RLENGTH - 2)
				k = ""
			}
		}
		if (o) { d += o; if (d == 2) { id = ""; ind = ""; gr = ""; k = "" } }
		if (c) {
			if (d == 2 && id == "com.chris1111.IOAudioHDA" && ind != "" && gr != "") {
				printf "%.0f %s\n", 64 + (lo32(ind) - base + 4294967296) % 4294967296, gr; trovato = 1; exit
			}
			d -= c
		}
	}
	END { if (!trovato) print "no" }')
[ "$kext" != no ] && [ -n "$kext" ] || no "in questa installazione IOAudioHDA non c'è (audio spento o AnathemaHDA): non c'è niente da fare."
set -- $kext; inizio=$1; grande=$2
totale=$(wc -c < "$X" | tr -d ' ')
[ "$inizio" -ge 64 ] && [ $((inizio + grande)) -le "$totale" ] || no "IOAudioHDA fuori dalla collezione: non la tocco."

# le tre funzioni: la frase che ognuna scrive, l'istruzione «lea» che la prende, e l'inizio della funzione (il punto chiamato
# da un'altra parte del driver più vicino prima della «lea»)
analizza() {
	tail -c +$((inizio + 1)) "$X" | head -c "$grande" | hx | awk -v inizio="$inizio" '
	BEGIN {
		for (i = 0; i < 256; i++) v[sprintf("%02x", i)] = i
		for (i = 32; i < 127; i++) asc[sprintf("%c", i)] = i
		nf = 3
		nome[1] = "detectDigitalSinks";   frase[1] = "IOAudioHDA: IOAudioHDAHDMI %s\n"; nostra[1] = "31 c0 c3"
		nome[2] = "enableIntelHDMICodec"; frase[2] = "IOAudioHDA: Intel HDMI %s\n";     nostra[2] = "c3"
		nome[3] = "waitForIntelGraphics"; frase[3] = "no Intel graphics found, no wait"; nostra[3] = "31 c0 c3"
	}
	{ b[NR - 1] = v[$1] }
	function s32(o,   x) { x = b[o] + b[o + 1] * 256 + b[o + 2] * 65536 + b[o + 3] * 16777216; return x >= 2147483648 ? x - 4294967296 : x }
	function ha(o, esa,   t, m, j) { m = split(esa, t, " "); for (j = 1; j <= m; j++) if (b[o + j - 1] != v[t[j]]) return 0; return 1 }
	END {
		n = NR
		if (!ha(0, "cf fa ed fe")) { print "ERRORE IOAudioHDA non è un Mach-O"; exit }
		for (f = 1; f <= nf; f++) {
			s = frase[f]; L = length(s); m = 0
			for (j = 1; j <= L; j++) { ch = substr(s, j, 1); q[j] = (ch == "\n") ? 10 : asc[ch] }
			for (p = 0; p + L < n; p++) {
				if (b[p] != q[1]) continue
				for (j = 2; j <= L && b[p + j - 1] == q[j]; j++) ;
				if (j > L && b[p + L] == 0) { dove[p] = f; m++ }
			}
			if (!m) { print "ERRORE frase di " nome[f] " non trovata"; exit }
		}
		for (p = 0; p + 5 < n; p++) {
			if (b[p] == 232) { t = p + 5 + s32(p + 1); if (t >= 0 && t < n) chiamata[t] = 1 }
			if (b[p] == 141 && (b[p - 1] == 72 || b[p - 1] == 76) && b[p + 1] % 8 == 5 && b[p + 1] < 64) {
				t = p + 6 + s32(p + 2)
				if (t in dove) { f = dove[t]; nr[f]++; rif[f, nr[f]] = p - 1 }
			}
		}
		for (f = 1; f <= nf; f++) {
			if (!nr[f]) { print "ERRORE nessuno prende la frase di " nome[f]; exit }
			st = -1
			for (r = 1; r <= nr[f]; r++) {
				x = -1
				for (o = rif[f, r]; o >= 0 && o > rif[f, r] - 32768; o--)
					if (o in chiamata) { x = o; break }
				if (x < 0) { print "ERRORE inizio di " nome[f] " non trovato"; exit }
				if (st >= 0 && x != st) { print "ERRORE " nome[f] " non è una sola"; exit }
				st = x
			}
			m = split(nostra[f], tt, " "); ora = ""
			for (j = 0; j < m; j++) ora = ora (j ? "-" : "") sprintf("%02x", b[st + j])
			gsub(/ /, "-", nostra[f])
			printf "FUNZIONE %s %.0f %s %s %s\n", nome[f], inizio + st, (ora == nostra[f] ? "spento" : "acceso"), ora, nostra[f]
		}
	}'
}
A=$(analizza)
case $A in *ERRORE*|'') no "IOAudioHDA non è come me lo aspetto ($(echo "$A" | sed -n 's/^ERRORE //p' | head -1)): non ho scritto niente." ;; esac
echo "$A" | awk '{ printf "  %-22s %s (a %s: %s)\n", $2, $4, $3, $5 }'
accese=$(echo "$A" | grep -c ' acceso ')
adesso=acceso; [ "$accese" = 0 ] && adesso=spento; [ "$accese" = 1 ] || [ "$accese" = 2 ] && adesso="in parte spento"
# i byte di IOAudioHDA che la risposta copre, per rimetterli con «accendi» (nella partizione EFI)
O=$M/anathema/hackmate-audio-hdmi.txt

leggi() { # leggi POSIZIONE N: N byte della collezione, esadecimali con i trattini
	tail -c +$(($1 + 1)) "$2" | head -c "$3" | hx | tr '\n' '-' | sed 's/-$//'
}
scrivi() { # scrivi POSIZIONE BYTE-CON-TRATTINI: li scrive al loro posto e li rilegge
	ott=; for x in $(echo "$2" | tr '-' ' '); do ott="$ott\\$(printf '%03o' "0x$x")"; done
	printf "$ott" | dd of="$X" bs=1 seek="$1" conv=notrunc 2>/dev/null || return 1
	[ "$(leggi "$1" "$X" $(echo "$2" | tr '-' ' ' | wc -w))" = "$2" ]
}
cartella() { # dove sta la copia della collezione com'era: da macOS in /Users/Shared/HackMate, dalla live nella chiavetta
	[ "$SISTEMA" != Linux ] && return 0
	C=$(blkid -L HML-MACOS27 2>/dev/null || true); [ -n "$C" ] || return 1
	R=$(awk -v d="$C" '$1 == d {print $2; exit}' /proc/mounts)
	if [ -z "$R" ]; then R=/mnt/hml-audio-hdmi-chiavetta; mkdir -p $R; mount "$C" $R 2>/dev/null || return 1; fi
	B=$R/hackmate-nuc
}
copia() { # la collezione com'era, una volta sola (se non c'è posto si va avanti lo stesso: accendi rimette i byte)
	cartella && [ -n "$B" ] || return 0
	[ -f "$B/xkc.bin.prima-audio-hdmi" ] && return 0
	mkdir -p "$B" && cp "$X" "$B/xkc.bin.prima-audio-hdmi" && chmod 600 "$B/xkc.bin.prima-audio-hdmi" \
		&& echo "copia della collezione com'era: $B/xkc.bin.prima-audio-hdmi"
	return 0
}
case $cosa in
stato) ok "Adesso l'audio HDMI è $adesso." ;;
spegni)
	[ "$adesso" = spento ] && ok "Fatto (era già spento): non ho cambiato niente."
	[ "$adesso" = acceso ] && copia
	[ "$SISTEMA" != Linux ] || mount -o remount,rw "$M" 2>/dev/null
	# prima si scrivono i byte di adesso (quelli già spenti restano come li aveva scritti la volta prima)
	echo "$A" | while read -r _ f dove st ora nostra; do
		if [ "$st" = acceso ]; then echo "$f $dove $ora"; else grep "^$f $dove " "$O" 2>/dev/null | head -1; fi
	done > "$O.nuovo" && mv -f "$O.nuovo" "$O" || no "non riesco a scrivere nella partizione EFI."
	echo "$A" | while read -r _ f dove st ora nostra; do
		[ "$st" = spento ] && continue
		scrivi "$dove" "$nostra" && echo "  $f: spento" || echo "ERRORE $f"
	done | tee /tmp/hml-audio-hdmi.esito
	sync
	grep -q ERRORE /tmp/hml-audio-hdmi.esito && no "scrittura non riuscita: rilancia lo stesso comando."
	[ "$(analizza | grep -c ' spento ')" = 3 ] || no "dopo la scrittura non torna: rilancia lo stesso comando."
	ok "Fatto: audio HDMI spento. Riavvia macOS. Per riaccenderlo: sudo sh $0 accendi" ;;
accendi)
	[ "$adesso" = acceso ] && ok "Fatto (era già acceso): non ho cambiato niente."
	cartella
	[ "$SISTEMA" != Linux ] || mount -o remount,rw "$M" 2>/dev/null
	echo "$A" | while read -r _ f dove st ora nostra; do
		[ "$st" = acceso ] && continue
		n=$(echo "$nostra" | tr '-' ' ' | wc -w)
		prima=$(grep "^$f $dove " "$O" 2>/dev/null | head -1 | cut -d' ' -f3)
		# senza il file dei byte: dalla copia della collezione com'era, se c'è
		[ -n "$prima" ] || [ -z "$B" ] || [ ! -f "$B/xkc.bin.prima-audio-hdmi" ] || prima=$(leggi "$dove" "$B/xkc.bin.prima-audio-hdmi" "$n")
		if [ -z "$prima" ] || [ "$prima" = "$nostra" ]; then echo "ERRORE $f: non so quali byte rimettere"; continue; fi
		scrivi "$dove" "$prima" && echo "  $f: acceso" || echo "ERRORE $f"
	done | tee /tmp/hml-audio-hdmi.esito
	sync
	grep -q ERRORE /tmp/hml-audio-hdmi.esito && no "non tutto rimesso: rilancia lo stesso comando; se non basta: sudo sh $0 ripristina"
	[ "$(analizza | grep -c ' acceso ')" = 3 ] || no "dopo la scrittura non torna: rilancia lo stesso comando."
	ok "Fatto: audio HDMI acceso come prima. Riavvia macOS." ;;
ripristina)
	cartella
	[ -n "$B" ] && [ -f "$B/xkc.bin.prima-audio-hdmi" ] || no "non c'è la copia della collezione di prima."
	[ "$SISTEMA" != Linux ] || mount -o remount,rw "$M" 2>/dev/null
	cp "$B/xkc.bin.prima-audio-hdmi" "$X" && sync || no "non riesco a scrivere nella partizione EFI: rilancia lo stesso comando."
	cmp -s "$B/xkc.bin.prima-audio-hdmi" "$X" || no "la copia riletta non è uguale: rilancia lo stesso comando."
	ok "Fatto: rimessa la collezione di prima della prima modifica. Riavvia macOS." ;;
esac
exit 0
