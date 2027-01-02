#!/bin/bash
# Gli Alpine delle prove scaricano i pacchetti a ogni avvio: un momento di rete del loro server buttava via una prova di ore (run
# 53293498553). Qui «alpine:3.25» di questo runner diventa la stessa immagine con davanti ad apk un ritentativo; le firme restano
# controllate da apk. Solo sul runner: chi prepara una chiavetta toglie /usr/local/bin/apk dalla propria immagine.
set -euo pipefail
for i in 1 2 3 4 5; do docker pull -q alpine:3.25 && break; [ $i -lt 5 ] || exit 1; sleep $((i * 15)); done
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
cat >"$D/apk" <<'FINE'
#!/bin/sh
# lo standard input resta a chi chiama: «bash -s» legge da lì il suo script
n=0
until /sbin/apk "$@" </dev/null; do
	r=$?; n=$((n + 1)); [ $n -lt ${APK_TENTATIVI:-8} ] || exit $r
	echo "apk: tentativo $n non riuscito ($r), riprovo" >&2; sleep ${APK_ATTESA:-$((n * 10))}
done
FINE
chmod 755 "$D/apk"; c=$(docker create alpine:3.25); docker cp -q "$D/apk" "$c:/usr/local/bin/apk"
docker commit -q "$c" alpine:3.25 >/dev/null; docker rm "$c" >/dev/null
docker run --rm alpine:3.25 sh -c '[ "$(command -v apk)" = /usr/local/bin/apk ]'
