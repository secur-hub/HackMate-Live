#!/bin/sh
# HackMate: Wine di Arrack dentro macOS 27/Anathema, nel simulatore. Lo avvia launchd come root; tutto va sulla console,
# che è la porta seriale. Il pacchetto (Wine, prove) arriva da un secondo disco USB, scritto da pacco-disco.sh:
#   1 MiB intestazione «HMLWINE1 <byte>», 2 MiB il tar.gz, 3 GiB il posto per i registri completi.
exec >/dev/console 2>&1
W=/Users/Shared/hml-wine
d() { echo "HMLWINE $*"; }
p() { while IFS= read -r l; do printf 'HMLWINE %s %.230s\n' "$1" "$l"; done; }
d "inizio $(date -u +%H:%M:%S)"
sleep 40
sw_vers 2>&1 | p sistema; uname -mrs | p sistema; sysctl -n hw.ncpu hw.memsize machdep.cpu.brand_string 2>&1 | p sistema
df -g / 2>&1 | tail -1 | p spazio
D=
for n in 1 2 3 4 5 6; do
  for x in /dev/rdisk[0-9] /dev/rdisk[0-9][0-9]; do
    [ -c "$x" ] || continue
    t=$(dd if="$x" bs=1048576 skip=1 count=1 2>/dev/null | head -c 40 | tr -d '\0' | head -1)
    case "$t" in "HMLWINE1 "*) D=$x; t=${t#HMLWINE1 }; B=${t%% *}; M=${t#* }; break 2 ;; esac
  done
  sleep 10
done
[ -n "$D" ] || { d "ERRORE: il disco con Wine non si vede"; ls /dev/disk* | p dischi; d CHIUSO; exit 1; }
d "pacchetto su $D, $B byte, prova: $M"
U=$(id -un 501 2>/dev/null); [ -n "$U" ] || { d "ERRORE: manca l'utente 501"; d CHIUSO; exit 1; }
scrivania() {  # le finestre vogliono la sessione dell'utente (Dock acceso)
  i=0; while ! pgrep -x Dock >/dev/null && [ $i -lt 60 ]; do sleep 10; i=$((i + 1)); done
  pgrep -x Dock >/dev/null && d "scrivania pronta dopo altri $((i * 10)) s" || d "ERRORE: la scrivania non arriva (si prova lo stesso)"
  for x in WindowServer loginwindow Dock Finder; do pgrep -x $x >/dev/null && d "acceso $x" || d "spento $x"; done
  sleep 30
}
utente() { launchctl asuser 501 sudo -u "$U" -H "$@" 2>&1; }
if [ "$M" = pacchetto ]; then
  # Il pacchetto «Prova giochi» come lo usa una persona: i file in una cartella, senza permesso di esecuzione
  C="/Users/Shared/Prova giochi HackMate"; mkdir -p "$C" "$W/registri"
  dd if="$D" bs=1048576 skip=2 count=$(( (B + 1048575) / 1048576 )) 2>/dev/null | head -c "$B" > "$C/wine.tar.gz"
  cp /usr/local/hml-wine/prova-giochi.command "$C/Prova giochi.command"; chmod 644 "$C/"*; chown -R 501 "$C" "$W"
  scrivania
  t0=$(date +%s); utente env HML_AUTO=1 bash "$C/Prova giochi.command" | p video; d "durata $(( $(date +%s) - t0 )) s"
  H=$(eval echo "~$U"); E="$C/Esito-prova-giochi.txt"
  [ -s "$E" ] && d "ESITO file-accanto RIUSCITA" || d "ESITO file-accanto NO"
  cmp -s "$E" "$H/Desktop/Esito-prova-giochi.txt" && d "ESITO file-scrivania RIUSCITA" || d "ESITO file-scrivania NO"
  # La strada del LEGGIMI: «bash» e il file dentro Terminale. Il doppio clic no: su questo macOS 27 il Finder risponde «Finder is
  # not allowed to open documents in Terminal» (provato sulle due copie, run 52226499567). Quando legge TASTO, chi ospita la prova
  # scrive il comando con la tastiera (risponde.py) e risponde alla domanda di macOS sulla Scrivania.
  F=/Users/Shared/clic.command; printf '#!/bin/bash\ntouch /Users/Shared/clic-ok; sleep 1; cp "$0" "$HOME/Desktop/prova-scrivania" && touch /Users/Shared/clic-scrivania\n' > $F; chmod 644 $F; chown 501 $F
  aspetta() { i=0; while [ ! -e "$1" ] && [ $i -lt "$2" ]; do sleep 1; i=$((i + 1)); done; [ -e "$1" ]; }
  utente open -a Terminal | p terminale; sleep 20; d TASTO
  if aspetta /Users/Shared/clic-ok 300; then d "ESITO terminale RIUSCITA, $i s"
  else utente "$H"/HackMate-Giochi/wine-*/finestre | p finestre; d "ESITO terminale NO"; fi
  if aspetta /Users/Shared/clic-scrivania 120; then d "ESITO scrivania-da-terminale RIUSCITA, $i s"; else d "ESITO scrivania-da-terminale NO"; fi
  p rapporto < "$E"; cp "$E" "$W/registri/"; cp -R "$H"/HackMate-Giochi/prova-*/registri "$W/registri/dettagli" 2>/dev/null
  tar czf "$W/registri.tgz" -C "$W" registri 2>/dev/null; dd if="$W/registri.tgz" of="$D" bs=1048576 seek=3072 conv=sync 2>/dev/null; sync
  d "CHIUSO $(date -u +%H:%M:%S)"; exit 0
fi
mkdir -p "$W"; t0=$(date +%s)
dd if="$D" bs=1048576 skip=2 count=$(( (B + 1048575) / 1048576 )) 2>/dev/null | tar xzf - -C "$W" 2>&1 | tail -3 | p tar
d "aperto in $(( $(date +%s) - t0 )) s, $(du -sm "$W" | cut -f1) MB"
chown -R 501 "$W"; mkdir -p "$W/registri"; chown 501 "$W/registri"
come() { launchctl asuser 501 sudo -u "$U" -H /bin/sh "$W/utente.sh" "$1" 2>&1; }
come testo
come pezzi
scrivania
come finestre
# arresti anomali dei programmi di Wine: solo motivo e nomi delle funzioni
for f in $(ls -t /Users/"$U"/Library/Logs/DiagnosticReports/*wine* /Library/Logs/DiagnosticReports/*wine* 2>/dev/null | head -3); do
  d "arresto: $(basename "$f")"
  grep -E '"(type|signal|subtype|indicator|namespace)"|"symbol"' "$f" | head -25 | p arresto
done
tar czf "$W/registri.tgz" -C "$W" registri 2>/dev/null; dd if="$W/registri.tgz" of="$D" bs=1048576 seek=3072 conv=sync 2>/dev/null; sync
d "CHIUSO $(date -u +%H:%M:%S)"
