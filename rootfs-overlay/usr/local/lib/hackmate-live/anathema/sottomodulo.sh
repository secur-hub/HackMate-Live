#!/bin/sh
# I driver di Anathema: da installer-v0.1.3 non stanno più nel codice principale ma nel sottomodulo tools/m27/kext
# (https://github.com/summythq/anathema-drivers). Il commit dei driver è quello scritto nel codice principale, quindi la
# versione fissata (ANATHEMA_REV) fissa anche loro; per le versioni che usiamo qui lo si confronta anche con il nostro.
# Nessun file di Apple. Le versioni di prima (d7a1104, 0.1.0...) hanno i driver dentro: non c'è niente da scaricare.
#   sottomodulo.sh CARTELLA            scarica i driver se mancano o sono di un altro commit
#   sottomodulo.sh CARTELLA pulito     in più toglie le nostre correzioni di prima (chi le riapplica da capo)
set -eu
S=$1; K=tools/m27/kext
grep -qs "path = $K" "$S/.gitmodules" || exit 0
VUOLE=$(git -C "$S" ls-tree HEAD "$K" | sed -n 's/^160000 commit \([0-9a-f]*\).*/\1/p')
[ -n "$VUOLE" ] || { echo "il sottomodulo $K non ha un commit fissato"; exit 4; }
case $(git -C "$S" rev-parse HEAD) in
070cf06ac279470e83da11e4fde85b65909a51d5) NOSTRO=8ed6c7ab9131c6e7f10e00d8c0ada2c5ffdf5a9f ;;   # installer-v0.1.5
*) NOSTRO=$VUOLE ;;
esac
[ "$VUOLE" = "$NOSTRO" ] || { echo "driver di Anathema: commit $VUOLE, atteso $NOSTRO"; exit 4; }
C=; [ ! -e "$S/$K/.git" ] || C=$(git -C "$S/$K" rev-parse HEAD 2>/dev/null || true)
if [ "$C" != "$VUOLE" ]; then
	n=1
	until git -C "$S" submodule update -q --init --force --depth 1 -- "$K"; do
		[ $n -lt 3 ] || { echo "driver di Anathema non scaricati ($VUOLE)"; exit 4; }
		sleep $((n * 10)); n=$((n + 1))
	done
fi
[ "${2:-}" != pulito ] || git -C "$S/$K" checkout -q -f "$VUOLE"
[ "$(git -C "$S/$K" rev-parse HEAD)" = "$VUOLE" ] || { echo "driver di Anathema: commit sbagliato"; exit 4; }
echo "driver di Anathema: $VUOLE"
