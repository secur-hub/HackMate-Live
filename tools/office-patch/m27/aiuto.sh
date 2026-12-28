#!/bin/bash
# Come root: per ogni CARTELLA/chiedi/NOME.pid prende con «sample» la pila dei fili di quel processo.
# Delle librerie di Apple resta solo il nome della libreria: niente nomi di funzioni loro e niente indirizzi.
W=$1; mkdir -p "$W/chiedi"
while sleep 1; do for f in "$W"/chiedi/*.pid; do
    [ -f "$f" ] || continue; b=${f%.pid}; p=$(cat "$f"); mv "$f" "$b.preso"
    /usr/bin/sample "$p" 3 -mayDie -file "$W/chiedi/grezzo" > /dev/null 2>&1
    awk '/^Call graph/{v=1; next} /^Total number|^Sort by/{v=0} !v{next}
      /Thread_/ {sub(/Thread_/, "filo "); print; next}
      match($0, /\(in [^)]*\)/) {l=substr($0, RSTART+4, RLENGTH-5); t=$0; sub(/  *\(in .*/, "", t); match(t, /^[^0-9]*[0-9]+ /); r=substr(t, 1, RLENGTH); n=substr(t, RLENGTH+1)
        if (l !~ /\.so$|^wine|opengl-processore|unknown/) {c=""; if (n ~ /mutexwait/) c=" [aspetta un lucchetto]"; else if (n ~ /cvwait/) c=" [aspetta un segnale]"; else if (n ~ /ulock/) c=" [ulock]"; else if (n ~ /mach_msg/) c=" [messaggio]"; else if (n ~ /sema/) c=" [semaforo]"; n="·" c}; print r n " (" l ")"; next}' "$W/chiedi/grezzo" > "$b.txt" 2>/dev/null
    case $b in */b32-*|*/b64-*) chmod a+r "$b.txt"; touch "$b.fatto"; rm -f "${W:?}/chiedi/grezzo"; continue ;; esac     # qui basta la pila: l'attesa dura poco
    # chi blocca chi, secondo macOS: solo i numeri dei fili e le note «blocked by»
    /usr/sbin/spindump "$p" 2 50 -stdout -noBinary > "$W/chiedi/grezzo" 2>/dev/null & s=$!; i=0
    while kill -0 $s 2>/dev/null && [ $i -lt 100 ]; do sleep 1; i=$((i + 1)); done; kill -9 $s 2>/dev/null
    [ -s "$W/chiedi/grezzo" ] || /usr/sbin/spindump "$p" 2 50 -stdout > "$W/chiedi/grezzo" 2>/dev/null
    { echo "== chi blocca chi (righe lette: $(grep -c . "$W/chiedi/grezzo"))"; awk -v p="[$p]" '/^Process: /{v=index($0, p); next} v && /^ *Thread 0x/{t=$1 " " $2 " " ($0 ~ /main-thread/ ? "principale" : ""); next}
      v && match($0, /\((blocked|waiting|suspended)[^)]*\)?/) {k=t ": " substr($0, RSTART, 170); if (!(k in f)) {f[k]=1; print k}}' "$W/chiedi/grezzo" | head -40; } >> "$b.txt"
    rm -f "$W/chiedi/grezzo"; chmod a+r "$b.txt"; touch "$b.fatto"
done; done
