#!/bin/bash
# Su Linux: strumento.exe e i programmi di prova, tutti nostri.   compila.sh USCITA     (mingw-w64, nsis, wixl)
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); mkdir -p "$1"; U=$(cd "$1" && pwd); T=$(mktemp -d); cd "$T"
G=x86_64-w64-mingw32
$G-gcc -municode -O2 -Wall -Wextra -Werror -static -s -o "$U/strumento.exe" "$Q/../windows/strumento.c" -lole32 -luuid -lshell32 -lshlwapi -ladvapi32 -lmsi -luser32 -lsetupapi
PIU=(); prova() { # nome colore(RRGGBB) posto [architettura]; PIU: altre definizioni
    local g=${4:-$G}; python3 "$Q/icona.py" "$2" "$1.ico"; echo "1 ICON \"$1.ico\"" > "$1.rc"; "$g-windres" "$1.rc" "$1.o"
    "$g-gcc" -municode -mwindows -O2 -Wall -Wno-cast-function-type -s "-DCOLORE=RGB(0x${2:0:2},0x${2:2:2},0x${2:4:2})" "-DPOSTO=$3" "${PIU[@]}" -o "$1.exe" "$Q/prova.c" "$1.o" -luser32 -lgdi32 -lshell32; }
prova programma ff00ff 40,60; prova gioco 0000ff 80,120; prova pacchetto ffff00 120,180 i686-w64-mingw32; prova portatile 00ff00 160,240
installatore() { makensis -V2 "-DNOME=$1" "-DEXE=$T/$2.exe" "-DICONA=$T/$2.ico" "-DUSCITA=$U/$3" "-DTIPO=$4" ${5:+"-DLENTO=$5"} "$Q/installa.nsi"; }
installatore "Prova Programma" programma "Installa Prova Programma.exe" docx; installatore "Prova Gioco" gioco "Installa Prova Gioco.exe" hmgioco; installatore "Prova Aggiunta" gioco "Installa Prova Aggiunta.exe" hmaggiunta; installatore "Prova Lenta" programma "Installa Prova Lenta.exe" hmlenta 60000
# una DLL nostra e un programma che ne ha bisogno: se la DLL manca, l'app deve riconoscerla (con il catalogo finto dei componenti)
printf '__declspec(dllexport) int hml_finta(void) { return 42; }\n' > finta.c; $G-gcc -shared -O2 -s -o "$U/hmlfinta.dll" finta.c -Wl,--out-implib,libhmlfinta.a
python3 "$Q/icona.py" 00ffff manca.ico; echo '1 ICON "manca.ico"' > manca.rc; $G-windres manca.rc manca.o
$G-gcc -municode -mwindows -O2 -Wall -Wno-cast-function-type -s -DFINTA "-DCOLORE=RGB(0x00,0xff,0xff)" -DPOSTO=200,300 -o manca.exe "$Q/prova.c" manca.o -L. -lhmlfinta -luser32 -lgdi32 -lshell32
cp manca.exe "$U/"; installatore "Prova Manca" manca "Installa Prova Manca.exe" hmmanca
grep -q 'DLL Name: hmlfinta.dll' < <(x86_64-w64-mingw32-objdump -p manca.exe)
# un installatore che esce e lascia accesi due programmi senza finestre
printf '#include <windows.h>\nint WINAPI wWinMain(HINSTANCE a, HINSTANCE b, PWSTR c, int d) { (void)a; (void)b; (void)c; (void)d; for (;;) Sleep(1000); }\n' > resta.c; $G-gcc -municode -mwindows -O2 -s -o resta.exe resta.c
makensis -V2 "-DNOME=Prova Residua" "-DEXE=$T/programma.exe" "-DICONA=$T/programma.ico" "-DUSCITA=$U/Installa Prova Residua.exe" -DTIPO=hmresidua "-DRESTA=$T/resta.exe" "$Q/installa.nsi"
# un installatore che alla fine apre il programma e lo lascia aperto
makensis -V2 "-DNOME=Prova Aperta" "-DEXE=$T/programma.exe" "-DICONA=$T/programma.ico" "-DUSCITA=$U/Installa Prova Aperta.exe" -DTIPO=hmaperta -DAPRE=si "$Q/installa.nsi"
# il finto Office: programmi nostri con gli stessi nomi e colori diversi
PIU=(-DPAGINE=1 '-DCLASSE=L"OpusApp"' '-DTITOLO=L"Word finto"'); prova WINWORD 0000ff 40,60; PIU=(-DPAGINE=2 '-DCLASSE=L"XLMAIN"' '-DTITOLO=L"Excel finto"'); prova EXCEL 00ff00 60,80; PIU=('-DCLASSE=L"PPTFrameClass"' '-DTITOLO=L"PowerPoint finto"'); prova POWERPNT ff0000 80,100
$G-gcc -municode -mwindows -O2 -Wall -Wextra -Werror -s -o servizio.exe "$Q/office/servizio.c" -ladvapi32 -lshell32; mkdir -p "$U/office/Office/Data"; echo finto > "$U/office/Office/Data/finto.txt"
$G-gcc -municode -O2 -Wall -Wextra -Werror -s -o "$U/office/ufficio.exe" "$Q/office/ufficio.c" -luser32; $G-gcc -municode -mwindows -O2 -Wall -Wextra -Werror -s -o "$U/office/lancia.exe" "$Q/office/lancia.c"
makensis -V2 "-DDA=$T" "-DUSCITA=$U/office/setup.exe" "$Q/office/finto.nsi"; mkdir -p "$U/office/documenti"; python3 "$Q/office/documenti.py" "$U/office/documenti"
wixl -o "$U/Prova Pacchetto.msi" "$Q/pacchetto.wxs"; cp portatile.exe "$U/"
# programmi che non possono partire: l'app deve spiegare perché
python3 - "$U" <<'P'
import sys; b = bytearray(open(sys.argv[1] + "/portatile.exe", "rb").read()); o = int.from_bytes(b[60:64], "little")
a = b[:]; a[o+4:o+6] = b"\x64\xaa"; open(sys.argv[1] + "/per-arm.exe", "wb").write(a)
s = b[:]; s[o:o+2] = b"NE"; open(sys.argv[1] + "/sedici-bit.exe", "wb").write(s); open(sys.argv[1] + "/a-meta.exe", "wb").write(b"<html>errore 404</html>" * 20)
P
ls -l "$U"
