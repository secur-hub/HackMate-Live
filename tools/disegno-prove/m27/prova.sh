#!/bin/sh
# HackMate: un disegno solo dopo che la finestra è cambiata, in macOS 27/Anathema nel simulatore. Lo avvia launchd come root.
# Le righe HMD vanno sulla porta seriale; chi guarda lo schermo da fuori risponde scrivendo nel secondo disco USB (a 3900 MiB).
exec >/dev/console 2>&1
W=/Users/Shared/hml-disegno
d() { echo "HMDX $*"; }
d "inizio $(date -u +%H:%M:%S)"; sleep 40; sw_vers 2>&1 | tr '\n' ' '; echo
D=
for n in 1 2 3 4 5 6; do
  for x in /dev/rdisk[0-9] /dev/rdisk[0-9][0-9]; do
    [ -c "$x" ] || continue
    t=$(dd if="$x" bs=1048576 skip=1 count=1 2>/dev/null | head -c 40 | tr -d '\0' | head -1)
    case "$t" in "HMLDIS1 "*) D=$x; B=${t#HMLDIS1 }; break 2 ;; esac
  done
  sleep 10
done
[ -n "$D" ] || { d "ERRORE: il disco non si vede"; d SPENGERE; exit 1; }
U=$(id -un 501 2>/dev/null); [ -n "$U" ] || { d "ERRORE: manca l'utente 501"; d SPENGERE; exit 1; }
mkdir -p "$W"; dd if="$D" bs=1048576 skip=2 count=$(( (B + 1048575) / 1048576 )) 2>/dev/null | tar xzf - -C "$W" 2>&1 | tail -3
mkdir -p "$W/registri"; echo "-1 x" > "$W/risposta"; chown -R 501 "$W"; d "aperto, $(du -sm "$W" | cut -f1) MB"
i=0; while ! pgrep -x Dock >/dev/null && [ $i -lt 60 ]; do sleep 10; i=$((i + 1)); done
pgrep -x Dock >/dev/null && d "scrivania pronta" || d "ERRORE: la scrivania non arriva"
sleep 30
( v=; while :; do r=$(dd if="$D" bs=512 skip=7987200 count=1 2>/dev/null | tr -d '\0'); [ "$r" = "$v" ] || { v=$r; echo "$r" > "$W/risposta.n"; chmod 644 "$W/risposta.n"; mv -f "$W/risposta.n" "$W/risposta"; }; sleep 0.1; done ) & ponte=$!
launchctl asuser 501 sudo -u "$U" -H /bin/sh "$W/utente.sh" 2>&1
kill $ponte; tar czf "$W/registri.tgz" -C "$W" registri 2>/dev/null; dd if="$W/registri.tgz" of="$D" bs=1048576 seek=3072 conv=sync 2>/dev/null; sync
d "SPENGERE $(date -u +%H:%M:%S)"
