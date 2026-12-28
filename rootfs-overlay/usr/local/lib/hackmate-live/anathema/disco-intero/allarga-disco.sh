#!/bin/sh
# HackMate-Live: macOS 27 usa tutto il disco. Servizio di launchd che la live mette nel disco quando lo scrive
# (costruisci-in-alpine.sh scrivi), solo se il disco è più grande del sistema di Anathema (circa 36 GB).
# La live lascia lo spazio libero subito dopo la partizione APFS; Linux però non sa allargare il contenitore APFS. Lo fa
# qui macOS stesso, al primo avvio: diskutil apfs resizeContainer <partizione> 0 (0 = fino alla fine dello spazio libero
# che segue la partizione: si allargano partizione e contenitore). Poi il servizio si toglie da solo. Se non riesce riprova
# ogni minuto nello stesso avvio, poi ai due avvii dopo, e alla fine si toglie lo stesso: macOS funziona come prima, solo
# con meno spazio.
# Registro, da leggere con Console o nel Terminale: cat /Library/Logs/HackMate/allarga-disco.log
# (HML_RADICE, HML_PERCORSO, HML_ATTESA e HML_TENTATIVI servono solo alle prove automatiche della live: tests/test_disco_intero.py)
PATH=${HML_PERCORSO:+$HML_PERCORSO:}/usr/bin:/bin:/usr/sbin:/sbin
export PATH
R=${HML_RADICE:-}
ATTESA=${HML_ATTESA:-10}
QUI=$R/usr/local/hackmate
PLIST=$R/Library/LaunchDaemons/org.hackmate.allarga-disco.plist
CONTO=$QUI/allarga-disco.avvii
CARTELLA=$R/Library/Logs/HackMate
REG=$CARTELLA/allarga-disco.log
PROVE=3
TENTATIVI=${HML_TENTATIVI:-10}
mkdir -p "$CARTELLA" "$QUI"
# ogni riga va nel registro e sulla console (sulla seriale, nelle prove nel simulatore)
scrivi() {
	echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >>"$REG"
	echo "HMLDISCO $*" 2>/dev/null >/dev/console || true
}
righe() { while IFS= read -r l; do scrivi "  $l"; done; }
togli() {
	scrivi "$1. Il servizio si toglie (non riparte più)."
	rm -f "$PLIST" "$CONTO" "$QUI/allarga-disco.sh"
	rmdir "$QUI" 2>/dev/null || true
	exit 0
}
byte() { sed -n "s/^ *$1: .*(\([0-9][0-9]*\) Bytes).*/\1/p" | head -n 1; }
campo() { sed -n "s/^ *$1: *//p" | head -n 1 | tr -d ' '; }

n=$(cat "$CONTO" 2>/dev/null || echo 0)
case $n in ''|*[!0-9]*) n=0 ;; esac
n=$((n + 1)); echo "$n" >"$CONTO"
scrivi "inizio: avvio $n di $PROVE"
# all'avvio i servizi dei dischi arrivano dopo launchd: si aspetta che diskutil risponda (al massimo 10 minuti)
i=0
until diskutil info / >/dev/null 2>&1; do
	i=$((i + 1)); [ $i -lt 60 ] || break
	sleep "$ATTESA"
done
sleep $((ATTESA * 2))
info=$(diskutil info / 2>&1)
fisica=$(printf '%s\n' "$info" | campo 'APFS Physical Store')
prima=$(printf '%s\n' "$info" | byte 'Container Total Space')
intero=
[ -z "$fisica" ] || intero=$(diskutil info "$fisica" 2>/dev/null | campo 'Part of Whole')
totale=
[ -z "$intero" ] || totale=$(diskutil info "$intero" 2>/dev/null | byte 'Disk Size')
scrivi "partizione $fisica sul disco $intero: contenitore ${prima:-?} byte, disco ${totale:-?} byte"
if [ -z "$fisica" ] || [ -z "$prima" ] || [ -z "$totale" ]; then
	printf '%s\n' "$info" | righe
	[ "$n" -lt "$PROVE" ] || togli "Non trovo il contenitore di macOS dopo $PROVE avvii"
	scrivi "non trovo il contenitore di macOS: riprovo al prossimo avvio"; exit 0
fi
# meno di 2 GB di differenza: è già a tutto il disco (la tabella e la partizione EFI prendono qualcosa)
if [ $((totale - prima)) -lt 2147483648 ]; then
	togli "Il contenitore usa già tutto il disco"
fi
# Un tentativo può fallire senza toccare niente: nella prova con 4 processori (run 52359938515), mentre partiva la
# scrivania, diskutil non ha riconosciuto il disco come in uso, ha controllato il contenitore senza il modo «live» e
# fsck_apfs si è rifiutato (-69716, «container is mounted with write access; please re-run with -l»), prima di cambiare la
# tabella delle partizioni. Allora si riprova dopo un po' nello stesso avvio, rileggendo ogni volta com'è il disco.
grande() { diskutil info "$fisica" 2>/dev/null | byte 'Disk Size'; }      # la partizione
contenitore() { diskutil info / 2>/dev/null | byte 'Container Total Space'; }
cresciuto() { [ -n "$1" ] && [ "$1" -gt $((prima + 1073741824)) ]; }
# La partizione rimasta più lunga del contenitore torna alla sua misura. Si rilegge adesso com'è il disco e si restringe solo
# se il contenitore è identico all'inizio: se è già cresciuto, o non si rilegge, non si restringe niente.
riporta() {
	c=$(contenitore); p=$(grande)
	if [ "$c" != "$prima" ] || [ -z "$p" ]; then
		scrivi "contenitore riletto ${c:-?} byte, partizione ${p:-?} byte: non restringo niente"; return 1
	fi
	[ "$p" -gt $((c + 1073741824)) ] || return 1
	scrivi "la partizione ($p byte) è più lunga del contenitore: la riporto a $c byte"
	diskutil apfs resizeContainer "$fisica" "$c" 2>&1 | righe
}
t=0; fatto=
while [ $t -lt "$TENTATIVI" ]; do
	t=$((t + 1))
	# il tentativo di prima può avere finito dopo la lettura dell'esito
	if [ $t -gt 1 ] && dopo=$(contenitore) && cresciuto "$dopo"; then
		scrivi "riletto: il contenitore è già a $dopo byte"; fatto=si; break
	fi
	scrivi "tentativo $t di $TENTATIVI: diskutil apfs resizeContainer $fisica 0"
	out=$(diskutil apfs resizeContainer "$fisica" 0 2>&1); rc=$?
	printf '%s\n' "$out" | righe
	# -69743: la partizione è già lunga fino in fondo ma il contenitore no (un disco scritto da una chiavetta che allungava
	# lei la partizione, o un tentativo interrotto a metà). diskutil con 0 allarga solo dentro lo spazio libero dopo la
	# partizione: prima la si riporta alla grandezza del contenitore, poi la si allarga di nuovo con lui.
	if [ $rc != 0 ] && printf '%s' "$out" | grep -q -- '-69743' && riporta; then
		out=$(diskutil apfs resizeContainer "$fisica" 0 2>&1); rc=$?
		printf '%s\n' "$out" | righe
	fi
	dopo=$(contenitore)
	scrivi "esito $rc: contenitore da $prima a ${dopo:-?} byte, partizione $(grande) byte"
	if cresciuto "$dopo"; then fatto=si; break; fi
	[ $t -ge "$TENTATIVI" ] || { scrivi "il contenitore è come prima: riprovo fra $((ATTESA * 6)) secondi"; sleep $((ATTESA * 6)); }
done
# mai a metà: se la partizione è rimasta più lunga del contenitore, la si riporta com'era
[ -n "$fatto" ] || riporta || true
if [ -z "$fatto" ] && cresciuto "$(contenitore)"; then fatto=si; fi
df -h / 2>&1 | righe
diskutil list "$intero" 2>&1 | righe
[ -z "$fatto" ] || togli "Fatto: macOS ora usa tutto il disco (avvio $n, tentativo $t)"
[ "$n" -lt "$PROVE" ] || togli "Non riuscito dopo $PROVE avvii: il disco resta com'era"
scrivi "non riuscito: riprovo al prossimo avvio"
exit 0
