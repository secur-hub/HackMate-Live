#!/bin/sh
# HackMate-Live: il Cestino di macOS 27 con Anathema.
# Anathema monta in /System/Volumes/Data un volume quasi vuoto, AnxData, che serve a Spotlight. Il Finder lo prende per il
# volume Dati di un Mac vero e cerca lì il Cestino, mentre i file stanno sul volume di /: non riesce a spostarceli e propone di
# eliminarli subito, oppure li mette lì e poi non li ritrova. Su un Mac vero le due cartelle sono la stessa: qui lo diventano,
# con un solo collegamento, /System/Volumes/Data/.Trashes -> /.Trashes. Le due cartelle che lo contengono sono di root: un
# utente non può cambiarlo, e ognuno continua ad aprire solo il suo Cestino.
# È un servizio di launchd perché la live non può farlo prima: AnxData lo crea Anathema al primo avvio. Agli avvii dopo il
# collegamento c'è già, e lo script esce subito. Su un disco già installato basta lanciarlo una volta, da amministratore:
#     sudo sh cestino.sh      e poi riavviare
# Non cancella mai niente e nel registro non ci sono nomi di file: /Library/Logs/HackMate/cestino.log
# (HML_RADICE, HML_PERCORSO, HML_ATTESA e HML_PADRONE solo per tests/test_cestino.py)
PATH=${HML_PERCORSO:+$HML_PERCORSO:}/usr/bin:/bin:/usr/sbin:/sbin
export PATH
R=${HML_RADICE:-}
PADRONE=${HML_PADRONE:-0}
DATI=$R/System/Volumes/Data
FINTA=$DATI/.Trashes
VERA=$R/.Trashes
REG=$R/Library/Logs/HackMate/cestino.log
[ "$(id -u)" = "$PADRONE" ] || { echo "Serve un amministratore: sudo sh $0"; exit 1; }
fine() { # fine USCITA TESTO: una riga nel registro, ed è finita
	mkdir -p "${REG%/*}"; echo "$(date '+%Y-%m-%d %H:%M:%S') $2" >>"$REG"
	echo "HMLCESTINO $2" 2>/dev/null >/dev/console || true
	[ ! -t 1 ] || echo "$2"
	exit "$1"
}
# una cartella vera, e del proprietario giusto
di() { [ ! -L "$1" ] && [ -d "$1" ] && [ "$(ls -ldn "$1" | awk '{print $3}')" = "$2" ]; }
# Solo il volume finto di Anathema: con un volume Dati vero, o se non è montato, non si tocca niente. Il nome lo dice il kernel
# (ioreg, come fa anathema-datavol): diskutil al primo avvio è occupato ad allargare macOS, e il collegamento arrivava quando il
# Finder era già aperto e aveva già deciso come usare il Cestino (run 52559653908).
finto() {
	disco=$(mount | sed -n 's|^/dev/\(disk[0-9s]*\) on /System/Volumes/Data (apfs.*|\1|p' | tail -n 1)
	[ -n "$disco" ] && ioreg -r -d 1 -c AppleAPFSVolume -l -w 0 | awk -v d="$disco" '
		/^[ |]*\+-o / { n = $0; sub(/^[ |]*\+-o /, "", n); sub(/(@[0-9A-Fa-f]+)? +<class .*/, "", n) }
		/^[ |]*"BSD Name" = "/ { split($0, f, "\""); if (f[4] == d && n == "AnxData") si = 1 }
		END { exit !si }'
}
if [ -L "$FINTA" ] && [ "$(readlink "$FINTA")" = /.Trashes ] && di "$VERA" "$PADRONE"; then
	[ ! -t 1 ] || echo "Il Cestino è già a posto."
	exit 0
fi
i=0
until finto; do
	i=$((i + 1)); [ $i -lt 300 ] || fine 0 "il volume AnxData non c'è: niente da fare"
	sleep "${HML_ATTESA:-1}"
done
[ ! -L "$FINTA" ] || fine 1 "NON FATTO: .Trashes di AnxData è già un altro collegamento"
[ ! -e "$FINTA" ] || di "$FINTA" "$PADRONE" || fine 1 "NON FATTO: .Trashes di AnxData non è una cartella di root"
# di solito c'è già, e i permessi restano quelli che le ha dato macOS (1311, più stretti dei 1333 di una volta)
if [ -L "$VERA" ] || [ -e "$VERA" ]; then di "$VERA" "$PADRONE" || fine 1 "NON FATTO: /.Trashes non è una cartella di root"
else mkdir -m 1311 "$VERA" || fine 1 "NON FATTO: /.Trashes non si crea"; fi
# il Cestino di prima (dischi già usati) si mette da parte, tutto intero
PRIMA=
if [ -d "$FINTA" ]; then
	n=1; while PRIMA=$DATI/.Trashes-prima-$n; [ -e "$PRIMA" ] || [ -L "$PRIMA" ]; do n=$((n + 1)); done
	mv "$FINTA" "$PRIMA" || fine 1 "NON FATTO: la cartella di prima non si sposta"
fi
if ! ln -s /.Trashes "$FINTA"; then
	[ -z "$PRIMA" ] || mv "$PRIMA" "$FINTA"
	fine 1 "NON FATTO: il collegamento non riesce"
fi
# Quello che c'era torna nel Cestino di ognuno, dentro una cartella nuova: così non si sovrascrive niente. Lo sposta l'utente
# stesso (sudo -u), non root: un collegamento messo lì apposta non può far toccare file di altri. Quello che non si sposta resta
# dov'è. Il .DS_Store del Finder non serve più.
cose() { find "$1" -mindepth 1 -maxdepth 1 ! -name .DS_Store -print 2>/dev/null | wc -l | tr -d ' '; }
spostate=0 restate=0
for d in "$PRIMA"/[0-9]*; do
	[ -n "$PRIMA" ] || break
	u=${d##*/}; case $u in *[!0-9]*) continue ;; esac
	[ -d "$d" ] && q=$(cose "$d") && [ "$q" != 0 ] || continue
	if di "$d" "$u"; then
		[ -L "$VERA/$u" ] || [ -e "$VERA/$u" ] || { mkdir -m 700 "$VERA/$u" && chown "$u" "$VERA/$u"; }
		! di "$VERA/$u" "$u" || sudo -u "#$u" sh -c 'n=1; while ! mkdir -m 700 "$2/Cestino di prima $n" 2>/dev/null; do n=$((n + 1)); [ $n -lt 50 ] || exit 1; done
			find "$1" -mindepth 1 -maxdepth 1 ! -name .DS_Store -exec mv -n {} "$2/Cestino di prima $n/" \;' x "$d" "$VERA/$u" >/dev/null 2>&1
	fi
	r=$(cose "$d"); spostate=$((spostate + q - r)); restate=$((restate + r))
done
t="fatto: il Cestino di AnxData è adesso quello di /"
[ "$spostate$restate" = 00 ] || t="$t; cose che c'erano già: $spostate spostate, $restate lasciate in ${PRIMA#"$R"}"
! ps -axo comm= | grep -q '/Finder$' || t="$t. Il Finder era già aperto: vale dal prossimo avvio"
fine 0 "$t"
