#!/bin/bash
# Dentro macOS 27, nel simulatore: lo avvia launchd come root e tutto va sulla console, che è la porta seriale.
# Il pacchetto arriva dal secondo disco USB: 1 MiB intestazione «HMLPAT1 <byte>», 2 MiB il tar.gz, 3 GiB i registri.
exec >/dev/console 2>&1
W=/Users/Shared/hml-patch; d() { echo "HMLP $*"; }
d "inizio $(date -u +%H:%M:%S)"; sleep 40; caffeinate -dimsu &
sw_vers 2>&1 | tr '\n' ' '; echo; D=
for n in 1 2 3 4 5 6; do
    for x in /dev/rdisk[0-9] /dev/rdisk[0-9][0-9]; do
        [ -c "$x" ] || continue
        t=$(dd if="$x" bs=1048576 skip=1 count=1 2>/dev/null | head -c 40 | tr -d '\0' | head -1)
        case "$t" in "HMLPAT1 "*) D=$x; B=${t#HMLPAT1 }; break 2 ;; esac
    done; sleep 10
done
[ -n "$D" ] || { d "ERRORE: il disco non si vede"; d SPENGERE; exit 1; }
U=$(id -un 501 2>/dev/null); [ -n "$U" ] || { d "ERRORE: manca l'utente 501"; d SPENGERE; exit 1; }
mkdir -p "$W"; dd if="$D" bs=1048576 skip=2 count=$(((B + 1048575) / 1048576)) 2>/dev/null | tar xzf - -C "$W" 2>&1 | tail -3
mkdir -p "$W/registri" "$W/chiedi"; chown -R 501 "$W"; d "aperto, $(du -sm "$W" | cut -f1) MB"
i=0; while ! pgrep -x Dock >/dev/null && [ $i -lt 60 ]; do sleep 10; i=$((i + 1)); done
pgrep -x Dock >/dev/null && d "scrivania pronta" || d "ERRORE: la scrivania non arriva"
sleep 20; [ -x /usr/bin/sample ] || d "manca sample"
/bin/bash "$W/aiuto.sh" "$W" & a=$!
launchctl asuser 501 sudo -u "$U" -H /bin/bash "$W/gira.sh" "$W" "$W/registri" $(cat "$W/modi-m27.txt" 2>/dev/null || cat "$W/modi.txt" 2>/dev/null) 2>&1 | sed -l 's/^/HMLP | /'
kill $a; for f in $(ls -t /Users/"$U"/Library/Logs/DiagnosticReports/*wine* 2>/dev/null | head -3); do d "arresto: $(basename "$f")"; done
tar czf "$W/r.tgz" -C "$W" registri 2>/dev/null; dd if="$W/r.tgz" of="$D" bs=1048576 seek=3072 conv=sync 2>/dev/null; sync
d "SPENGERE $(date -u +%H:%M:%S)"
