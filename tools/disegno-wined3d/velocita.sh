# Quadri al secondo di Direct3D 11 con wined3d prima e dopo, a turno sullo stesso computer (si attacca in fondo a utente.sh)
scambia() { for c in x86_64:system32 i386:syswow64; do for d in "$W/motore/lib/wine/${c%:*}-windows" "$WINEPREFIX/drive_c/windows/${c#*:}"; do
  cp "$W/wined3d-$1/${c%:*}-windows/wined3d.dll" "$d/wined3d.nuovo" && mv -f "$d/wined3d.nuovo" "$d/wined3d.dll"; done; done; }
winemac 50
for g in 1 2 3 4 5 6; do
  case $g in 1|4|5) o='prima dopo' ;; *) o='dopo prima' ;; esac
  for v in $o; do scambia $v
    for b in 64 32; do DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib:$W/spia.dylib" "$W/motore/bin/wine" "$W/velocita$b.exe" $v 2>/dev/null < /dev/null | tr -d '\r'; done; spegni
  done
done
kill $sveglio 2>/dev/null
