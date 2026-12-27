#!/bin/sh
# HackMate-Live: macOS 27 usa tutto il disco. Servizio di launchd che la live mette nel disco quando lo scrive
# (costruisci-in-alpine.sh scrivi), solo se il disco è più grande del sistema di Anathema (circa 36 GB).
# La live ha già allungato la partizione APFS fino alla fine del disco; Linux però non sa allargare il contenitore APFS
# che c'è dentro. Lo fa qui macOS stesso, al primo avvio: diskutil apfs resizeContainer <partizione> 0 (0 = tutto lo
# spazio). Poi il servizio si toglie da solo. Se non riesce riprova ai due avvii dopo, poi si toglie lo stesso: macOS
# funziona come prima, solo con meno spazio.
# Registro, da leggere con Console o nel Terminale: cat /Library/Logs/HackMate/allarga-disco.log
# (HML_RADICE, HML_PERCORSO e HML_ATTESA servono solo alle prove automatiche della live: tests/test_disco_intero.py)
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
scrivi "diskutil apfs resizeContainer $fisica 0"
out=$(diskutil apfs resizeContainer "$fisica" 0 2>&1); rc=$?
printf '%s\n' "$out" | righe
dopo=$(diskutil info / 2>/dev/null | byte 'Container Total Space')
scrivi "esito $rc: contenitore da $prima a ${dopo:-?} byte"
df -h / 2>&1 | righe
diskutil list "$intero" 2>&1 | righe
if [ -n "$dopo" ] && [ "$dopo" -gt $((prima + 1073741824)) ]; then
	togli "Fatto: macOS ora usa tutto il disco"
fi
[ "$n" -lt "$PROVE" ] || togli "Non riuscito dopo $PROVE avvii: il disco resta com'era"
scrivi "non riuscito: riprovo al prossimo avvio"
exit 0
