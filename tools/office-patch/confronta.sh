#!/bin/bash
# Mette a confronto i risultati di prove.exe e decide se vanno bene.
#   confronta.sh CARTELLA "motori da mostrare" "motori che devono riuscire"
# Se un computer non ha proprio grafica (00-livello-direct3d non riesce in nessun motore mostrato), le prove di
# grafica contano come «non fatte»: lo si scrive, e a quelle pensa il lavoro «linux».
set -u
cd "$1" || exit 1; mostra=$2; devono=$3; male=0; grafica='^(00|01|11|12|15|21|28|45|46|47|51|52|54)-'
esito() { tr -d '\r' < "$1-$2.txt" | awk -v p="$3" '($1=="ok"||$1=="NO")&&$2==p{print $1;exit}'; }
senza=1; for n in $mostra; do for b in 64 32; do [ "$(esito $n $b 00-livello-direct3d)" != ok ] || senza=0; done; done
for b in 64 32; do
    printf '== %s bit\n%-22s' $b prova; for n in $mostra; do printf ' %-10s' "$n"; done; echo
    for p in $(cat *-$b.txt | tr -d '\r' | awk '$1=="ok"||$1=="NO"{print $2}' | sort -u); do
        printf '%-22s' "$p"; for n in $mostra; do e=$(esito $n $b "$p"); printf ' %-10s' "${e:-manca}"; done; echo
        [ $senza = 1 ] && [[ $p =~ $grafica ]] && continue
        for n in $devono; do [ "$(esito $n $b "$p")" = ok ] || { male=1; echo "   ^ $n: deve riuscire"; }; done
    done
done
[ $senza = 0 ] || echo "Questo computer non ha una grafica usabile: le prove di grafica qui non contano."
for n in $devono; do for b in 64 32; do grep -q 'prove riuscite' "$n-$b.txt" || { male=1; echo "$n-$b: le prove non sono arrivate in fondo"; }; done; done
exit $male
