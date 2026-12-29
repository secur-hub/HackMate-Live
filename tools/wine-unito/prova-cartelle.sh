#!/bin/bash
# Un prefisso fatto da un utente e copiato da un altro: cartelle, registro e variabili. Linux o Mac.
#   prova-cartelle.sh MOTORE PROGRAMMI REGISTRI CON SENZA      CON e SENZA: cartelle con il wineboot.exe nuovo e quello di prima
# Per Wine l'utente è USER e la sua cartella è HOME: ne bastano due finti, senza creare utenti sul computer. Alla fine resta quello nuovo.
set -u
motore=$(cd "$1" && pwd); prog=$(cd "$2" && pwd); mkdir -p "$3"; reg=$(cd "$3" && pwd); con=$(cd "$4" && pwd); senza=$(cd "$5" && pwd); T=$(cd "$(mktemp -d)" && pwd -P); e=0
w="$motore/bin/wine"; [ -x "$w" ] || w="$motore/bin/wine64"; ws="$motore/bin/wineserver"
export WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='; unset XDG_CONFIG_HOME
ok() { echo "ok $*"; }; no() { echo "NO $*"; e=1; }
casa() { mkdir -p "$T/$1"/{Desktop,Documents,Downloads,Music,Movies,Pictures}; }
come() { local u=$1 h=$2 p=$3; shift 3; USER=$u LOGNAME=$u HOME="$T/$h" WINEPREFIX="$T/$p" "$w" "$@" < /dev/null 2>> "$reg/errori.log"; }
spegni() { WINEPREFIX="$T/$1" "$ws" -k 2> /dev/null; WINEPREFIX="$T/$1" "$ws" -w; }
metti() { local f; while read -r f; do rm -f "$f"; cp "$1/wineboot.exe" "$f"; chmod 755 "$f"; done < <(find "$motore" "$T" -name wineboot.exe \( -path '*/x86_64-windows/*' -o -path '*/system32/*' \)); }
copia() { cp -Rp "$T/modello" "$T/$1"; }
guarda() { # nome utente casa prefisso [bit]
    local n=$1 u=$2 r="$reg/$1.txt" d k; echo; echo "== $n"
    come "$u" "$3" "$4" "$prog/prova-cartelle${5:-64}.exe" | tr -d '\r' > "$r"; spegni "$4"
    { for d in Desktop Documents Downloads Music Pictures Videos; do k="$T/$4/drive_c/users/$u/$d"
          if [ -L "$k" ]; then echo "disco $d: collegamento a $(readlink "$k")"; elif [ -d "$k" ]; then echo "disco $d: cartella"; else echo "disco $d: niente"; fi; done
      awk '/^\[/{k=$1} tolower($0) ~ /users\\\\vecchio/ && !/^\[/ {print "registro " FILENAME " " k " " $0}' "$T/$4"/user.reg "$T/$4"/system.reg "$T/$4"/userdef.reg; } | sed "s#$T#.#g" >> "$r"
    grep -v '^registro' "$r"; echo "righe del registro con l'altro utente: $(grep -c '^registro' "$r")"; grep '^registro' "$r" | cut -c1-200 | head -40; }
a_posto() { # nome: tutto dell'utente giusto, tutto c'è e si scrive
    local r="$reg/$1.txt" m; m=$(grep -E 'manca|non si|NO$|, DI UN ALTRO|[1-9][0-9]* DI UN ALTRO|: niente|^registro' "$r" | grep -v 'Wow6432Node.*"Common Favorites"=')      # la copia a 32 bit di questa voce la aggiorna solo un programma a 32 bit che la chiede
    [ "$(grep -c '^cartella' "$r")" = 10 ] && grep -q 'voci, 0 DI UN ALTRO' "$r" && [ -z "$m" ] && ok "$1" || no "$1"; }
collegata() { grep -q "^disco Desktop: collegamento a ./$2/Desktop" "$reg/$1.txt" && ok "$1: Desktop è quello del computer" || no "$1: Desktop non è quello del computer"; }

casa casa-vecchia; casa casa-nuova; metti "$senza"
come vecchio casa-vecchia modello wineboot --init; spegni modello; [ -d "$T/modello/drive_c/users/vecchio" ] || { no "il modello non si crea"; tail "$reg/errori.log"; exit 1; }
echo ciao > "$T/modello/drive_c/users/vecchio/AppData/Roaming/nota.txt"
guarda modello vecchio casa-vecchia modello

echo; echo "######## prima"
copia p1; guarda prima-altro-utente nuovo casa-nuova p1
grep -q '^cartella Desktop.*manca' "$reg/prima-altro-utente.txt" && ok "il difetto si riproduce" || no "il difetto non si riproduce"
copia p2; come nuovo casa-nuova p2 wineboot -u; spegni p2; guarda prima-aggiornato nuovo casa-nuova p2

echo; echo "######## dopo"; metti "$con"
copia p3; guarda altro-utente nuovo casa-nuova p3; a_posto altro-utente; collegata altro-utente casa-nuova
[ "$(cat "$T/p3/drive_c/users/vecchio/AppData/Roaming/nota.txt")" = ciao ] && ok "i file dell'altro restano" || no "i file dell'altro"
copia p4; guarda altro-utente-32 nuovo casa-nuova p4 32; a_posto altro-utente-32
guarda gia-rovinato nuovo casa-nuova p1; a_posto gia-rovinato; collegata gia-rovinato casa-nuova
guarda gia-rovinato-e-aggiornato nuovo casa-nuova p2; a_posto gia-rovinato-e-aggiornato
copia p5; (cd "$T/p5/drive_c/users" && find . | sort) > "$T/a"; guarda stesso-utente vecchio casa-vecchia p5; (cd "$T/p5/drive_c/users" && find . | sort) > "$T/b"
diff "$T/a" "$T/b" && ok "stesso utente: le cartelle non cambiano" || no "stesso utente: le cartelle cambiano"; collegata stesso-utente casa-vecchia
mkdir -p "$T/casa-vuota"; copia p6; guarda casa-senza-scrivania nuovo casa-vuota p6; a_posto casa-senza-scrivania
u="$T/p3/drive_c/users/nuovo"; rm "$u/Desktop"; ln -s /non/esiste "$u/Desktop"; guarda collegamento-rotto nuovo casa-nuova p3; a_posto collegamento-rotto; collegata collegamento-rotto casa-nuova
rm "$u/Desktop"; ln -s /non/esiste "$u/Desktop"; guarda rotto-e-casa-senza-scrivania nuovo casa-vuota p3      # solo per sapere
casa casa-protetta; chmod 000 "$T/casa-protetta/Desktop"; copia p7; guarda scrivania-protetta nuovo casa-protetta p7; collegata scrivania-protetta casa-protetta      # solo per sapere
chmod 755 "$T/casa-protetta/Desktop"

copia p8; k='HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders'; mkdir -p "$T/p8/drive_c/users/nuovo/Desktop" "$T/p8/drive_c/mio-temp"; echo mio > "$T/p8/drive_c/users/nuovo/Desktop/mio.txt"
come nuovo casa-nuova p8 reg add 'HKCU\Environment' /v TEMP /d 'C:\mio-temp' /f > /dev/null; come nuovo casa-nuova p8 reg add "$k" /v Personal /d 'C:\miei-documenti' /f > /dev/null; spegni p8
guarda scelte-dell-utente nuovo casa-nuova p8; r="$reg/scelte-dell-utente.txt"
grep -q '^variabile TEMP C:\\mio-temp$' "$r" && grep -q '^cartella Documents  C:\\miei-documenti: si legge, si scrive' "$r" && grep -q '^disco Desktop: cartella' "$r" && [ -f "$T/p8/drive_c/users/nuovo/Desktop/mio.txt" ] && ok "le scelte dell'utente restano" || no "le scelte dell'utente"

echo; echo "######## quanto costa: avvio da spento, stesso prefisso, a turno (ms)"
ora() { python3 -c 'import time; print(int(time.time() * 1000))'; }
for i in 1 2 3 4 5 6 7 8; do for x in senza con; do metti "${!x}"; a=$(ora); come nuovo casa-nuova p4 cmd /c ver > /dev/null; echo "$x $(( $(ora) - a ))"; spegni p4; done; done > "$reg/tempi.txt"
for x in senza con; do echo "$x: $(awk -v x=$x '$1==x{print $2}' "$reg/tempi.txt" | sort -n | tr '\n' ' ')"; done
metti "$con"; chmod -R u+rwX "$T"; cp "$T/p3/user.reg" "$reg/user.reg.txt"; echo; echo "== esito: $([ $e = 0 ] && echo tutto bene || echo da guardare)"; exit $e
