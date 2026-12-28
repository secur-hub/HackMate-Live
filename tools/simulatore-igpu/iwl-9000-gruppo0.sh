#!/bin/sh
# F27b, solo per le prove (spento di base: lo chiama tools/ricerca-desktop/a39/Dockerfile con HML_IWL_GRUPPO0=1).
# La Wi-Fi 9000 finta del QEMU di Anthem (hw/net/iwl-9000.c) riconosce i comandi solo nel gruppo LONG_GROUP (1), come li
# manda Linux; il firmware vero tratta il gruppo 0 (l'intestazione corta che usano iwm(4) di OpenBSD e quindi itlwm) come
# lo stesso gruppo. Qui il modello fa lo stesso: il gruppo 0 vale LONG_GROUP per scegliere il comando e per controllarne
# la grandezza; la risposta resta nel gruppo del comando. Uso: iwl-9000-gruppo0.sh CARTELLA_DI_QEMU
set -eu
f=$1/hw/net/iwl-9000.c
grep -q 'uint16_t id = WIDE(c->group, c->cmd);' "$f" && grep -q 'uint16_t id = (c->group << 8) | c->cmd;' "$f" \
	|| { echo "iwl-9000.c non è quello atteso"; exit 1; }
sed -i -e 's/uint16_t id = WIDE(c->group, c->cmd);/uint16_t id = WIDE(c->group ? c->group : LONG_GROUP, c->cmd);/' \
	-e 's/uint16_t id = (c->group << 8) | c->cmd;/uint16_t id = ((c->group ? c->group : LONG_GROUP) << 8) | c->cmd;/' "$f"
[ "$(grep -c 'c->group ? c->group : LONG_GROUP' "$f")" = 2 ] || { echo "correzione del gruppo 0 non messa"; exit 1; }
echo "iwl-9000: il gruppo 0 vale LONG_GROUP"
