#!/bin/bash
# Come root: per ogni CARTELLA/chiedi/NOME.pid prende con «sample» la pila dei fili di quel processo.
# Delle librerie di Apple resta solo il nome della libreria: niente nomi di funzioni loro e niente indirizzi.
W=$1; mkdir -p "$W/chiedi"
while sleep 1; do for f in "$W"/chiedi/*.pid; do
    [ -f "$f" ] || continue; b=${f%.pid}; p=$(cat "$f"); mv "$f" "$b.preso"
    /usr/bin/sample "$p" 3 -mayDie -file "$W/chiedi/grezzo" > /dev/null 2>&1
    awk '/^Call graph/{v=1; next} /^Total number|^Sort by/{v=0} !v{next}
      /Thread_/ {sub(/Thread_[0-9]+/, "filo"); print; next}
      match($0, /\(in [^)]*\)/) {l=substr($0, RSTART+4, RLENGTH-5); t=$0; sub(/  *\(in .*/, "", t); match(t, /^[^0-9]*[0-9]+ /); r=substr(t, 1, RLENGTH); n=substr(t, RLENGTH+1)
        if (l !~ /\.so$|^wine|opengl-processore|unknown/) n="·"; print r n " (" l ")"; next}' "$W/chiedi/grezzo" > "$b.txt" 2>/dev/null
    rm -f "$W/chiedi/grezzo"; chmod a+r "$b.txt"; touch "$b.fatto"
done; done
