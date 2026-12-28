#!/bin/bash
# L'attesa sul nome del computer (patch 71 e 72): la domanda da sola, il caricamento delle librerie, l'avvio a freddo e le risposte, prima e dopo.
#   prova-nome.sh MOTORE PROGRAMMI REGISTRI CARTELLA_CON CARTELLA_SENZA [DNSAPI_SO_VELOCE]     (le cartelle hanno dentro x86_64-windows e i386-windows)
# Condizioni su Linux: rete; muto = un nome che nessuno conosce e un DNS che tace; lento = un DNS che risponde dopo 2 secondi; senza-rete.
# Su macOS: normale; cambiato = un nome .local che nessuno annuncia; muto. Usa sudo e alla fine rimette nome e DNS com'erano. Nel motore resta quella nuova.
set -u
qui=$(cd "$(dirname "$0")" && pwd)/$(basename "$0")
if [ "$1" != dentro ]; then
    motore=$(cd "$1" && pwd); prog=$(cd "$2" && pwd); mkdir -p "$3"; reg=$(cd "$3" && pwd); con=$(cd "$4" && pwd); senza=$(cd "$5" && pwd); so=${6:-}; e=0
    w="$motore/bin/wine"; [ -x "$w" ] || w="$motore/bin/wine64"; ws="$motore/bin/wineserver"
    export w ws prog reg WINEPREFIX="$reg/pfx" WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
    if [ -d "$motore/template" ]; then cp -R "$motore/template" "$WINEPREFIX"; else mkdir -p "$WINEPREFIX"; fi
    "$w" wineboot -u > /dev/null 2>&1 < /dev/null; "$ws" -w
    metti() { local n=0 c d f; for c in x86_64 i386; do d=system32; [ $c = x86_64 ] || d=syswow64
            [ $c = i386 ] || while read -r f; do rm -f "$f"; cp "$1/$c-windows/wineboot.exe" "$f"; chmod 755 "$f"; done < <(find "$motore" -path "*/$c-windows/wineboot.exe" -not -path '*/template/*'; ls "$motore/template/drive_c/windows/$d/wineboot.exe" "$WINEPREFIX/drive_c/windows/$d/wineboot.exe" 2> /dev/null)
            while read -r f; do rm -f "$f"; cp "$1/$c-windows/dnsapi.dll" "$f" && n=$((n + 1)); done < <(find "$motore" -path "*/$c-windows/dnsapi.dll" -not -path '*/template/*'; ls "$motore/template/drive_c/windows/$d/dnsapi.dll" "$WINEPREFIX/drive_c/windows/$d/dnsapi.dll" 2> /dev/null)
        done; [ $n -ge 4 ] || { echo "NO messe solo $n copie di dnsapi"; exit 1; }; }
    if [ "$(uname)" = Linux ]; then
        printf 'nameserver 127.0.0.9\noptions timeout:3 attempts:1\n' > "$reg/resolv-muto.conf"; cp "$reg/resolv-muto.conf" "$reg/resolv-senza-rete.conf"
        printf 'nameserver 127.0.0.10\nsearch azienda.example\noptions timeout:5 attempts:1\n' > "$reg/resolv-lento.conf"; echo 'hosts: files dns' > "$reg/nsswitch.conf"
        sudo python3 -c 'import socket,time; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.bind(("127.0.0.9",53)); time.sleep(3000)' & tace=$!
        sudo python3 "$(dirname "$qui")/dns-lento.py" & lento=$!
        trap 'sudo kill $tace $lento 2> /dev/null' EXIT
        condizioni="rete muto lento senza-rete"
        avvolgi() { local q=$1 x=-um; shift; [ $q != rete ] || { bash "$qui" "$@"; return; }; [ $q != senza-rete ] || x=-umn; export q
            sudo -E unshare $x bash -c 'h=computer.azienda.example; [ $q != lento ] || h=computer; hostname $h; ip link set lo up 2> /dev/null; mount --bind "$reg/resolv-$q.conf" /etc/resolv.conf; mount --bind "$reg/nsswitch.conf" /etc/nsswitch.conf
                u=$1 g=$2; shift 2; exec setpriv --reuid=$u --regid=$g --init-groups env HOME='"$HOME"' bash "$@"' _ "$(id -u)" "$(id -g)" "$qui" "$@"; }
    else
        nome=$(hostname); s=$(networksetup -listallnetworkservices | tail -n +2 | head -1); d=$(networksetup -getdnsservers "$s" | grep -E '^[0-9]' | tr '\n' ' ')
        sudo python3 -c 'import socket,time; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.bind(("127.0.0.1",53)); time.sleep(3000)' & tace=$!
        rimetti() { sudo networksetup -setdnsservers "$s" ${d:-Empty}; sudo hostname "$nome"; }
        trap 'rimetti; sudo kill $tace 2> /dev/null' EXIT
        condizioni="normale cambiato muto"
        # prima il DNS e poi il nome: cambiare il DNS rimette il nome di prima
        avvolgi() { local q=$1 r; shift; case $q in cambiato) sudo hostname nome-cambiato.local;; muto) sudo networksetup -setdnsservers "$s" 127.0.0.1; sleep 3; sudo hostname computer.azienda.example;; esac
            bash "$qui" "$@"; r=$?; rimetti; sleep 1; return $r; }
    fi
    for q in $condizioni; do
        breve=; [ "$(uname)$q" != Darwinmuto ] || breve=breve
        avvolgi $q dentro domanda $q
        for l in senza con; do metti "${!l}"; avvolgi $q dentro misure $q $l $breve || e=1; done
        [ -n "$breve" ] || for b in 64 32; do      # le risposte non devono cambiare
            if [ "$(grep -c '^r ' "$reg/$q-senza-$b.txt")" -gt 25 ] && diff <(grep '^r ' "$reg/$q-senza-$b.txt") <(grep '^r ' "$reg/$q-con-$b.txt") > "$reg/$q-$b.diff"; then echo "ok $q-stesse-risposte-$b     $(grep -c '^r ' "$reg/$q-con-$b.txt") uguali"
            else echo "NO $q-stesse-risposte-$b"; cat "$reg/$q-$b.diff"; e=1; fi
            echo "   tempi a $b bit, prima e dopo, dove cambiano di almeno 200 ms:"; join -t'|' <(sed -n 's/^t \(.\{26\}\) \([0-9]*\) ms$/\1|\2/p' "$reg/$q-senza-$b.txt" | sort) <(sed -n 's/^t \(.\{26\}\) \([0-9]*\) ms$/\1|\2/p' "$reg/$q-con-$b.txt" | sort) | awk -F'|' '($2 - $3) ^ 2 >= 40000 { print "      " $1, $2, "->", $3 }'
        done
    done
    if [ -n "$so" ]; then       # con la dnsapi.so di velocità del motore finale
        f=$(find "$motore" -path '*/x86_64-unix/dnsapi.so' | head -1); cp "$f" "$reg/dnsapi.so.prima"; rm -f "$f"; cp "$so" "$f"; chmod 755 "$f"; echo "== con la dnsapi.so di velocità"
        for q in $condizioni; do for l in senza con; do metti "${!l}"; avvolgi $q dentro misure "$q" $l breve veloce || e=1; done; done
        rm -f "$f"; cp "$reg/dnsapi.so.prima" "$f"; chmod 755 "$f"
    fi
    metti "$con"; echo "== esito: $([ $e = 0 ] && echo tutto bene || echo da guardare)"; exit $e
fi

ora() { python3 -c 'import time; print(int(time.time() * 1000))'; }
if [ "$2" = domanda ]; then
    echo "== $3: la domanda da sola, fuori da Wine"
    for i in 1 2; do python3 - <<'P'
import socket, time
n = socket.gethostname(); a = time.time()
try: r = 'trovato, %d indirizzi' % len(socket.getaddrinfo(n, None, flags=socket.AI_CANONNAME))
except OSError as x: r = 'non trovato (%s)' % x
print('   %s: %.0f ms, %s' % (n, (time.time() - a) * 1000, r))
P
    done; exit 0
fi
q=$3 l=$4 breve=${5:-} veloce=${6:-}; e=0; n="$q-$l${veloce:+-veloce}"
male() { [ "$l" = senza ] || { echo "NO $*"; e=1; }; }
spegni() { "$ws" -k; "$ws" -w; } 2> /dev/null
f=; for i in 1 2; do spegni; a=$(ora); "$w" cmd /c ver > /dev/null 2>&1 < /dev/null; f="$f $(( $(ora) - a ))"; done; spegni
"$ws" -p; nome() { "$w" "$prog/prova-nome64.exe" nome 2> /dev/null < /dev/null | tr -d '\r'; }; x=$(nome); sleep 7; y=$(nome)
echo "== $n"; echo "   avvio a freddo              $f ms"; echo "   nome scritto: appena partito $x, dopo 7 s $y"
m=4000; [ "$(uname)" = Linux ] || m=8000; [ "${f##* }" -lt $m ] || male "$n avvio lento"
[ $q != lento ] || [ "$y" = "computer dominio azienda.example" ] || { echo "NO $n: nome sbagliato"; e=1; }
for b in 64 32; do for d in dnsapi iphlpapi; do t=; for i in 1 2; do x=$("$w" "$prog/prova-nome$b.exe" carica $d.dll 2> /dev/null < /dev/null | tr -d '\r'); t="$t ${x:-99999}"; [ "${x:-99999}" -lt 1000 ] || male "$n-$d-$b lenta"; done; echo "   carica $d a $b bit $t ms"
        [ "$q-$l-$d" != muto-senza-dnsapi ] || [ -n "$veloce" ] || [ "${x:-0}" -ge 2000 ] || { echo "NO $n: l'attesa non si riproduce"; e=1; }; done
    x=$("$w" "$prog/prova-nome$b.exe" lucchetto 2> /dev/null < /dev/null | tr -d '\r'); echo "   un altro filo carica una libreria intanto, $b bit: ${x:-niente} ms"; [ "${x:-99999}" -lt 500 ] || male "$n-lucchetto-$b"
    [ -z "$breve" ] || continue
    x=$("$w" "$prog/prova-nome$b.exe" fili 2> /dev/null < /dev/null | tr -d '\r'); echo "   otto fili insieme, $b bit: $x"; case $x in "uguali "*) [ "$(echo "$x" | cut -d' ' -f2)" -lt 500 ] || male "$n-fili-$b";; *) male "$n-fili-$b";; esac
    "$w" "$prog/prova-nome$b.exe" funzioni 2> /dev/null < /dev/null | tr -d '\r' > "$reg/$n-$b.txt"; done
spegni; [ $e != 0 ] || echo "ok $n"; exit $e
