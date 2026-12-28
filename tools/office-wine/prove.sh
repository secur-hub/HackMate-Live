#!/bin/bash
# prove.sh MOTORE CARTELLA_PROVE USCITA     lancia tutti i gruppi due volte, a 64 e 32 bit, e per quelli che falliscono una terza
# volta con le note di Wine sulle funzioni non fatte. Scrive USCITA/righe.txt (bit|giro|motore|ESITO|...) e USCITA/mancanze.txt.
set -u
M=$(cd "$1" && pwd); Q=$(cd "$2" && pwd); mkdir -p "$3"; U=$(cd "$3" && pwd); cd "$Q" || exit 1; : > "$U/righe.txt"; : > "$U/mancanze.txt"
copia() { cp -cR "$1" "$2" 2>/dev/null || cp -R "$1" "$2"; }
export WINEMSYNC=1 DXMT_LOG_PATH=none WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
RUN=$M; export WINEPREFIX=$U/pfx; [ -d "$U/pfx" ] || copia "$M/template" "$U/pfx"
wine() { DYLD_INSERT_LIBRARIES="$RUN/lib/winbridge.dylib" exec "$RUN/bin/wine" "$@"; }
spegni() { "$RUN/bin/wineserver" -k 2>/dev/null; sleep 2; }
tempo() { # secondi file comando...
  local t=$1 f=$2 p i=0; shift 2; ( "$@" ) > "$f" 2>&1 < /dev/null & p=$!
  while kill -0 $p 2>/dev/null; do sleep 0.5 2>/dev/null || sleep 1; i=$((i + 1)); [ $i -lt $((t * 2)) ] || { kill -9 $p 2>/dev/null; wait $p 2>/dev/null; spegni; return 124; }; done; wait $p; }
gruppo() { # motore bit gruppo
  local e=$1 b=$2 g=$3 n rc male=0 f t=100
  case $g in d2d|d3d*|livello|opengl) t=${TEMPO_DISEGNO:-30} ;; esac
  for n in 1 2; do
    f=$U/$e-$b-$g-$n.log; WINEDEBUG=err+all,fixme-all tempo $t "$f" wine prova$b.exe $g; rc=$?
    tr -d '\r' < "$f" | grep '^ESITO|' | sed "s/^/$b|$n|$e|/" >> "$U/righe.txt"; [ $g = opengl ] && tr -d '\r' < "$f" | grep '^ESTENSIONI' | tr ' ' '\n' | grep GL_ > "$U/estensioni-$b.txt"
    grep -q '^FINITO' "$f" || { echo "$b|$n|$e|ESITO|$g/FINE DEL GRUPPO|NO|$rc|$([ $rc = 124 ] && echo bloccato || echo chiuso)|ultima: $(tr -d '\r' < "$f" | grep '^ESITO|' | tail -1 | cut -d'|' -f2) $(grep -m1 -E 'Unhandled|err:' "$f" | tr -d '|\r' | cut -c1-160)" >> "$U/righe.txt"; }
    grep -q '^ESITO|[^|]*|NO' "$f" && male=1; grep -q '^FINITO' "$f" || male=1
    echo "$(date +%H:%M:%S) $e $b $g giro $n: uscita $rc, SI $(grep -ac '^ESITO|[^|]*|SI' "$f"), NO $(grep -ac '^ESITO|[^|]*|NO' "$f")"
  done
  [ -z "${SOLO_DISEGNO:-}" ] || tr -d '\r' < "$f" | grep -vE 'winemenubuilder' | cut -c1-220
  [ $male = 1 ] || return 0
  # i servizi di Wine prendono WINEDEBUG da chi li accende: per questi gruppi si riparte da spento
  case $g in servizio|attivita|bits|msi|wmi) spegni ;; esac
  f=$U/$e-$b-$g-note.log; DXMT_LOG_PATH= DXMT_LOG_LEVEL=info WINEDEBUG=err+all,fixme+all,warn+d2d tempo $((t + 20)) "$f" wine prova$b.exe $g
  tr -d '\r' < "$f" | grep -aE '^[0-9a-f]+:(fixme|err):' | sed -E 's/^[0-9a-f]+://; s/0x[0-9a-fA-F]+|[0-9A-F]{8,16}/#/g' | cut -c1-220 | awk '!s[$0]++' | head -60 | sed "s/^/$b|$e|$g|/" >> "$U/mancanze.txt"
  case $g in servizio|attivita|bits|msi|wmi) spegni ;; esac; }
scambio() { # bit giro: appunti fra Windows e un programma Mac, nei due versi
  local b=$1 n=$2 f=$U/appunti-$1-$2.log p i=0
  ( WINEDEBUG=-all tempo 60 "$f" wine prova$b.exe appscrive ) & p=$!; while ! grep -q '^ESITO' "$f" 2>/dev/null && [ $i -lt 60 ]; do sleep 0.5; i=$((i + 1)); done; sleep 2; "$Q/appunti" legge > "$f.mac"; wait $p
  "$Q/appunti" scrive || echo "il programma Mac non scrive negli appunti"; WINEDEBUG=-all tempo 60 "$f.2" wine prova$b.exe applegge
  cat "$f" "$f.mac" "$f.2" | tr -d '\r' | grep '^ESITO|' | sed "s/^/$b|$n|dxmt|/" >> "$U/righe.txt"; echo "$(date +%H:%M:%S) appunti Mac $b giro $n: NO $(cat "$f" "$f.mac" "$f.2" | grep -c '|NO|')"; }
t0=$SECONDS; BITS=${BITS:-64 32}; TUTTI="versione servizio attivita bits msi winrt licenza cifre testo d2d d3dscheda d3dwarp livelli appunti scrittura stampa accesso rete wmi dcomp cornice gancio"; [ -z "${SOLO_DISEGNO:-}" ] || TUTTI="d3dscheda d2d"
WINEDEBUG=-all tempo 120 "$U/avvio.log" wine cmd /c ver
for b in $BITS; do for g in $TUTTI; do gruppo dxmt $b $g; done; [ -n "${SOLO_DISEGNO:-}" ] || { scambio $b 1; scambio $b 2; }; done
WINEDEBUG=-all tempo 60 "$U/win11.log" wine winecfg -v win11; for b in $BITS; do gruppo win11 $b versione; done; WINEDEBUG=-all tempo 60 "$U/win10.log" wine winecfg -v win10; spegni
if [ -n "${SOLO_DISEGNO:-}" ]; then cut -c1-220 "$U/mancanze.txt"; exit 0; fi
# lo stesso con il DirectX di Wine (wined3d, sopra OpenGL) al posto di DXMT
copia "$M" "$U/motore3d"; for a in x86_64 i386; do for f in d3d11 dxgi d3d10core; do rm -f "$U/motore3d/lib/wine/$a-windows/$f.dll"; cp "$Q/wined3d/$a-windows/$f.dll" "$U/motore3d/lib/wine/$a-windows/"; done; done
copia "$U/pfx" "$U/pfx3d"; for f in d3d11 dxgi d3d10core; do rm -f "$U/pfx3d/drive_c/windows/system32/$f.dll" "$U/pfx3d/drive_c/windows/syswow64/$f.dll"; cp "$Q/wined3d/x86_64-windows/$f.dll" "$U/pfx3d/drive_c/windows/system32/"; cp "$Q/wined3d/i386-windows/$f.dll" "$U/pfx3d/drive_c/windows/syswow64/"; done
RUN=$U/motore3d; WINEPREFIX=$U/pfx3d
# i Mac virtuali non hanno una scheda: si permette a Wine l'OpenGL fatto dal processore
WINEDEBUG=-all tempo 60 "$U/registro.log" wine reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f; spegni
for b in $BITS; do for g in opengl livello dcomp d2d d3dscheda d3dwarp; do gruppo wined3d $b $g; done; done; spegni
echo "righe $(wc -l < "$U/righe.txt" | tr -d ' '), NO $(grep -c '|NO|' "$U/righe.txt"), note $(wc -l < "$U/mancanze.txt" | tr -d ' '), $((SECONDS - t0)) s"
