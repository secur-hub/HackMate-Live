#!/bin/sh
# HackMate: finestre disegnate da un altro processo, in macOS 27/Anathema nel simulatore. Lo avvia launchd come root.
# Tutto va sulla console (porta seriale): chi è fuori legge le righe HMLF e conta i punti dallo schermo.
# Il pacchetto arriva dal secondo disco USB: 1 MiB intestazione «HMLFIN1 <byte>», 2 MiB il tar.gz, 3 GiB i registri.
exec >/dev/console 2>&1
W=/Users/Shared/hml-finestre
d() { echo "HMLX $*"; }
d "inizio $(date -u +%H:%M:%S)"; sleep 40; sw_vers 2>&1 | tr '\n' ' '; echo
D=
for n in 1 2 3 4 5 6; do
  for x in /dev/rdisk[0-9] /dev/rdisk[0-9][0-9]; do
    [ -c "$x" ] || continue
    t=$(dd if="$x" bs=1048576 skip=1 count=1 2>/dev/null | head -c 40 | tr -d '\0' | head -1)
    case "$t" in "HMLFIN1 "*) D=$x; B=${t#HMLFIN1 }; break 2 ;; esac
  done
  sleep 10
done
[ -n "$D" ] || { d "ERRORE: il disco non si vede"; d SPENGERE; exit 1; }
U=$(id -un 501 2>/dev/null); [ -n "$U" ] || { d "ERRORE: manca l'utente 501"; d SPENGERE; exit 1; }
mkdir -p "$W"; dd if="$D" bs=1048576 skip=2 count=$(( (B + 1048575) / 1048576 )) 2>/dev/null | tar xzf - -C "$W" 2>&1 | tail -3
mkdir -p "$W/registri"; chown -R 501 "$W"; d "aperto, $(du -sm "$W" | cut -f1) MB"
i=0; while ! pgrep -x Dock >/dev/null && [ $i -lt 60 ]; do sleep 10; i=$((i + 1)); done
pgrep -x Dock >/dev/null && d "scrivania pronta" || d "ERRORE: la scrivania non arriva"
sleep 30
# pile dei fili: servono i permessi di root. Solo nomi di funzioni, niente indirizzi
mkdir -p "$W/chiedi"; chown 501 "$W/chiedi"
( while sleep 1; do for f in "$W"/chiedi/*.pid; do
    [ -f "$f" ] || continue; p=$(cat "$f"); rm -f "$f"; d "PILA $(basename "$f" .pid)"
    /usr/bin/sample "$p" 1 -mayDie -file "$W/chiedi/grezzo" >/dev/null 2>&1
    awk '/^Call graph/{v=1;next} /^Total number/{v=0} v' "$W/chiedi/grezzo" | awk '/Thread_/{t=0; if (/main-thread|wined3d_cs/) {t=1; print "== " ($0 ~ /main/ ? "principale" : "wined3d_cs")}; next} t' |
      sed -E 's/^[ +!:|]*[0-9]+ +//; s/ \+ [0-9,]+.*$//; s/\[0x.*$//' | tail -n +1 | grep -E '==|QuartzCore|AppKit|OpenGL|winemac|pthread|kernel|dispatch' | tail -60 | sed 's/^/HMLP /'
    rm -f "$W/chiedi/grezzo"; touch "$W/chiedi/fatto"
  done; done ) & pile=$!
launchctl asuser 501 sudo -u "$U" -H /bin/sh "$W/utente.sh" 2>&1
kill $pile; tar czf "$W/registri.tgz" -C "$W" registri 2>/dev/null; dd if="$W/registri.tgz" of="$D" bs=1048576 seek=3072 conv=sync 2>/dev/null; sync
d "SPENGERE $(date -u +%H:%M:%S)"
