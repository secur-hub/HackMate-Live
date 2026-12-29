#!/bin/bash
# Un servizio automatico che crea una finestra propria prima di explorer, come quello di installazione di Office dopo il riavvio di Wine.
#   servizio.sh MOTORE PROVE REGISTRI ATTESO [WINEBOOT]      ATTESO: bene o guasto; WINEBOOT: un wineboot.exe da mettere al posto di quello del motore
# Tre casi, tre accensioni ciascuno: cartelle dell'utente presenti, tolte prima di ogni accensione, e un utente nuovo a ogni accensione
# (il primo avvio di un prefisso copiato da un altro). Si guarda se i programmi aprono finestre, se le cartelle ci sono e se wineboot
# carica shell32 o user32 prima di avviare i servizi. Esce con 0 se va come ATTESO.
set -u
motore=$(cd "$1" && pwd); prove=$(cd "$2" && pwd); mkdir -p "$3"; reg=$(cd "$3" && pwd); atteso=$4; wb=${5:-}; male=0 presto=0 cart=0 giri=0
export WINEPREFIX="$reg/pfx" WINEMSYNC=1 WINEDEBUG=err+all,fixme-all,+loaddll,+timestamp,+pid WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
io=$(id -un); export USER=$io LOGNAME=$io
entro() { local t=$1 p j=0; shift; "$@" & p=$!; while kill -0 $p 2> /dev/null && [ $j -lt "$t" ]; do sleep 1; j=$((j + 1)); done; kill -9 $p 2> /dev/null; wait $p 2> /dev/null; }
spegni() { "$motore/bin/wineserver" -k 2> /dev/null; sleep 2; }
rm -rf "${reg:?}/pfx"; if [ -d "$motore/template" ]; then cp -cR "$motore/template" "$WINEPREFIX"; else "$motore/bin/wine" wineboot --init > "$reg/crea.err" 2>&1 < /dev/null; "$motore/bin/wineserver" -w; fi
[ -z "$wb" ] || for f in "$motore/lib/wine/x86_64-windows/wineboot.exe" "$WINEPREFIX/drive_c/windows/system32/wineboot.exe"; do rm -f "$f"; cp "$wb" "$f"; chmod 755 "$f"; done
echo "wineboot: $(shasum -a 256 "$motore/lib/wine/x86_64-windows/wineboot.exe" | cut -c1-16)"
entro 90 "$motore/bin/wine" "$prove/prova-avvio64.exe" metti-proprio > "$reg/uscita.txt" 2> "$reg/metti.err" < /dev/null; tr -d '\r' < "$reg/uscita.txt"
for caso in presenti tolte utente-nuovo; do
    for g in 1 2 3; do
        spegni; [ $caso != utente-nuovo ] || export USER=nuovo$g LOGNAME=nuovo$g; casa="$WINEPREFIX/drive_c/users/$USER"
        [ $caso != tolte ] || rm -rf "${WINEPREFIX:?}/drive_c/users/${USER:?}"      # i collegamenti alle cartelle del Mac si tolgono, non si seguono
        rm -f "$WINEPREFIX/drive_c/hml-proprio.txt"; giri=$((giri + 1)); echo "== $caso, accensione $g"; e="$reg/$caso-$g.err"; : > "$e"
        for b in 64 32; do
            entro 90 "$motore/bin/wine" "$prove/prova-avvio$b.exe" "$caso-$g" > "$reg/uscita.txt" 2>> "$e" < /dev/null; s=$(tr -d '\r' < "$reg/uscita.txt"); echo "   ${s:-NO $caso-$g $b bit: non ha scritto niente}"
            case $s in ok*) ;; *) male=$((male + 1));; esac
        done
        s=$(tr -d '\r' < "$WINEPREFIX/drive_c/hml-proprio.txt" 2> /dev/null); echo "   ${s:-NO proprio: il servizio non è partito}"; case $s in ok*) ;; *) cart=99;; esac
        # le righe sono «ora:processo:filo:trace:loaddll:... Loaded L"...\\nome"»; wineboot è il primo processo che carica wineboot.exe
        awk -v IGNORECASE=1 '/Loaded L"/ { split($0, c, ":"); r = tolower($0)
                if (!w && r ~ /\\wineboot\.exe"/) w = c[2]
                if (!s && r ~ /\\services\.exe"/) s = c[1]
                if (w && c[2] == w) { if (!h && r ~ /\\shell32\.dll"/) h = c[1]; if (!u && r ~ /\\user32\.dll"/) u = c[1] } }
            END { printf "   wineboot: servizi %s, shell32 %s, user32 %s", s ? s : "mai", h ? h : "mai", u ? u : "mai"
                if (!w || !s) { print ": NON SI LEGGE"; exit 2 }
                p = (h && h + 0 < s + 0) || (u && u + 0 < s + 0); print p ? ": PRIMA dei servizi" : ": dopo i servizi"; exit p }' "$e"
        case $? in 0) ;; 1) presto=$((presto + 1));; *) cart=99;; esac
        m=""; for d in Desktop Documents Downloads AppData/Roaming AppData/Local/Temp; do [ -d "$casa/$d" ] || m+=" $d"; done; if [ -z "$m" ]; then echo "   cartelle di $USER: tutte"; else echo "   NO cartelle di $USER, mancano:$m"; cart=$((cart + 1)); fi
        [ $caso != utente-nuovo ] || { spegni; t=$(grep -E '^"TE?MP"=' "$WINEPREFIX/user.reg" | sort -u | tr '\n' ' '); echo "   $t"; case $t in *"\\\\$USER\\\\"*) ;; *) echo "   NO TEMP è di un altro"; cart=$((cart + 1));; esac; }
    done
done
spegni; export USER=$io LOGNAME=$io
echo "== $giri accensioni: programmi senza finestra $male, wineboot troppo presto $presto, cartelle o servizio mancanti $cart"
if [ $atteso = bene ]; then [ $male = 0 ] && [ $presto = 0 ] && [ $cart = 0 ]; else [ $male -gt 0 ] && [ $presto -gt 0 ]; fi; e=$?
echo "== atteso $atteso: $([ $e = 0 ] && echo confermato || echo NON confermato)"; exit $e
