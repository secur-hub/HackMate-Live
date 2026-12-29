# Quadri al secondo di Direct3D 11 a turno sullo stesso computer: prima = winemac 50 e wined3d di oggi, dopo = tutte le correzioni (si attacca in fondo a utente.sh)
scambia() { for c in x86_64:system32 i386:syswow64; do for d in "$W/motore/lib/wine/${c%:*}-windows" "$WINEPREFIX/drive_c/windows/${c#*:}"; do
  cp "$W/wined3d-$1/${c%:*}-windows/wined3d.dll" "$d/wined3d.nuovo" && mv -f "$d/wined3d.nuovo" "$d/wined3d.dll"; done; done; }
for g in 1 2 3 4 5 6; do
  case $g in 1|4|5) o='prima dopo' ;; *) o='dopo prima' ;; esac
  for v in $o; do scambia $v; if [ $v = prima ]; then winemac 50; else winemac riaggancio; fi
    for b in 64 32; do     # chi cade lascia WineDbg appeso: dopo 90 secondi si chiude tutto e si va avanti
      { sleep 90; "$W/motore/bin/wineserver" -k; } 2>/dev/null & t=$!
      DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib:$W/spia.dylib" "$W/motore/bin/wine" "$W/velocita$b.exe" $v 2> "$W/velocita.err" < /dev/null | tr -d '\r' > "$W/velocita.txt"
      kill $t 2>/dev/null; cat "$W/velocita.txt"
      [ "$(grep -c HMLR "$W/velocita.txt")" = 2 ] || { echo "HMLP velocita$b $v CADUTA"; tr -d '\r' < "$W/velocita.err" | grep -aE 'Unhandled|^=>|^  [0-9]' | head -12 | cut -c1-200 | sed 's/^/HMLP /'; }
    done; spegni
  done
done
kill $sveglio 2>/dev/null
