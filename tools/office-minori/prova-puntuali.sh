#!/bin/bash
# Le attività partono in orario? schedsvc senza e con la condizione di rete (66), sullo stesso motore, due volte alternate.
#   prova-puntuali.sh MOTORE PROGRAMMI REGISTRI CARTELLA_CON CARTELLA_SENZA [PROVA:MODO...]     (le due cartelle hanno dentro x86_64-windows e i386-windows)
# Alla fine nel motore resta quella senza.
set -u
qui=$(cd "$(dirname "$0")" && pwd); motore=$(cd "$1" && pwd); prog=$(cd "$2" && pwd); mkdir -p "$3"; reg=$(cd "$3" && pwd); con=$(cd "$4" && pwd); senza=$(cd "$5" && pwd); e=0
metti() { local n=0 c f; for c in x86_64 i386; do while read -r f; do rm -f "$f"; cp "$1/$c-windows/schedsvc.dll" "$f"; cmp -s "$1/$c-windows/schedsvc.dll" "$f" && n=$((n + 1)); done < <(find "$motore" -path "*/$c-windows/schedsvc.dll" -not -path '*/template/*'); 
        d=system32; [ $c = x86_64 ] || d=syswow64; d="$motore/template/drive_c/windows/$d/schedsvc.dll"; [ ! -f "$d" ] || { rm -f "$d"; cp "$1/$c-windows/schedsvc.dll" "$d"; }
    done; echo "-- schedsvc da $(basename "$(dirname "$1")")/$(basename "$1"): $n file"; [ $n -ge 2 ]; }
shift 5; [ $# -gt 0 ] || set -- senza66:attivita con66:attivita senza66-bis:prima con66-bis:prima
for prova; do
    nome=${prova%:*}; case $nome in con*) metti "$con" || exit 1;; *) metti "$senza" || exit 1;; esac
    bash "$qui/prova-minori.sh" "$motore" "$prog" "$reg" "$nome" "${prova#*:}" || e=1
    # la prova deve aver usato proprio quella libreria
    if grep -q 'addresses, network' "$reg/$nome.log"; then u=con; else u=senza; fi; case $nome in $u*) echo "ok libreria-giusta $u";; *) echo "NO libreria-giusta: $nome ha usato quella $u"; e=1;; esac
    # Quanto passa fra una partenza e l'altra nello stesso giro del servizio: chi si ferma ritarda quelle dopo.
    tr -d '\r' < "$reg/$nome.log" | awk -F: '/triggers_thread next in/ { n = 0 } /start_action .*: starting/ { t = $1 + 0; split($0, q, "\""); if (n++) { d = t - prima; tot = t - inizio } else { d = tot = 0; inizio = t } prima = t
        printf "   parte %-34s %7.3f s dopo la precedente, %7.3f dalla prima del giro\n", q[2], d, tot; if (d > peggio) { peggio = d; chi = q[2] } }
        END { printf "%s passo-piu-lungo            %.3f s, %s\n", (peggio < 1.5) ? "ok" : "NO", peggio, chi; exit !(peggio < 1.5) }' || e=1
done
metti "$senza" || e=1; echo "== esito: $([ $e = 0 ] && echo tutto bene || echo da guardare)"; exit $e
