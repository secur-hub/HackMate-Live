#!/bin/bash
# Su Linux: strumento.exe e i programmi di prova, tutti nostri.   compila.sh USCITA     (mingw-w64, nsis, wixl)
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); mkdir -p "$1"; U=$(cd "$1" && pwd); T=$(mktemp -d); cd "$T"
G=x86_64-w64-mingw32
$G-gcc -municode -O2 -Wall -Wextra -Werror -static -s -o "$U/strumento.exe" "$Q/../windows/strumento.c" -lole32 -luuid -lshell32 -lshlwapi -ladvapi32 -lmsi -luser32 -lsetupapi
prova() { # nome colore(RRGGBB) posto [architettura]
    local g=${4:-$G}; python3 "$Q/icona.py" "$2" "$1.ico"; echo "1 ICON \"$1.ico\"" > "$1.rc"; "$g-windres" "$1.rc" "$1.o"
    "$g-gcc" -municode -mwindows -O2 -Wall -Wno-cast-function-type -s "-DCOLORE=RGB(0x${2:0:2},0x${2:2:2},0x${2:4:2})" "-DPOSTO=$3" -o "$1.exe" "$Q/prova.c" "$1.o" -luser32 -lgdi32 -lshell32; }
prova programma ff00ff 40,60; prova gioco 0000ff 80,120; prova pacchetto ffff00 120,180 i686-w64-mingw32; prova portatile 00ff00 160,240
installatore() { makensis -V2 "-DNOME=$1" "-DEXE=$T/$2.exe" "-DICONA=$T/$2.ico" "-DUSCITA=$U/$3" "-DTIPO=$4" ${5:+"-DLENTO=$5"} "$Q/installa.nsi"; }
installatore "Prova Programma" programma "Installa Prova Programma.exe" docx; installatore "Prova Gioco" gioco "Installa Prova Gioco.exe" hmgioco; installatore "Prova Aggiunta" gioco "Installa Prova Aggiunta.exe" hmaggiunta; installatore "Prova Lenta" programma "Installa Prova Lenta.exe" hmlenta 60000
# una DLL nostra e un programma che ne ha bisogno: se la DLL manca, l'app deve riconoscerla (con il catalogo finto dei componenti)
printf '__declspec(dllexport) int hml_finta(void) { return 42; }\n' > finta.c; $G-gcc -shared -O2 -s -o "$U/hmlfinta.dll" finta.c -Wl,--out-implib,libhmlfinta.a
python3 "$Q/icona.py" 00ffff manca.ico; echo '1 ICON "manca.ico"' > manca.rc; $G-windres manca.rc manca.o
$G-gcc -municode -mwindows -O2 -Wall -Wno-cast-function-type -s -DFINTA "-DCOLORE=RGB(0x00,0xff,0xff)" -DPOSTO=200,300 -o manca.exe "$Q/prova.c" manca.o -L. -lhmlfinta -luser32 -lgdi32 -lshell32
cp manca.exe "$U/"; installatore "Prova Manca" manca "Installa Prova Manca.exe" hmmanca
grep -q 'DLL Name: hmlfinta.dll' < <(x86_64-w64-mingw32-objdump -p manca.exe)
wixl -o "$U/Prova Pacchetto.msi" "$Q/pacchetto.wxs"; cp portatile.exe "$U/"
# programmi che non possono partire: l'app deve spiegare perché
python3 - "$U" <<'P'
import sys; b = bytearray(open(sys.argv[1] + "/portatile.exe", "rb").read()); o = int.from_bytes(b[60:64], "little")
a = b[:]; a[o+4:o+6] = b"\x64\xaa"; open(sys.argv[1] + "/per-arm.exe", "wb").write(a)
s = b[:]; s[o:o+2] = b"NE"; open(sys.argv[1] + "/sedici-bit.exe", "wb").write(s); open(sys.argv[1] + "/a-meta.exe", "wb").write(b"<html>errore 404</html>" * 20)
P
ls -l "$U"
