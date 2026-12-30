#!/bin/bash
# Cerca la collezione del PC (XKC_PRIMA) fra i caricatori già pronti, per i PC fissi Skylake, delle chiavette CHIAVETTE (numeri di
# run, provate in ordine; niente da Apple). Le altre scelte della guida non contano: «memoria» c'è solo per i portatili, e
# OpenGL va nel volume di macOS, non nella collezione. Lascia /work/inst (stick.img, xkernel, xkc-prima.bin e xkc.bin con
# l'attesa a 1 ms) e /work/m27 per costruire; in GITHUB_OUTPUT la chiavetta, il suo commit e le scelte.
set -euo pipefail
export MTOOLS_SKIP_CHECK=1
Q=$(cd "$(dirname "$0")" && pwd); M=/work/ch/alpine/work/m27
mkdir -p /work/inst /work/m27/stick; trovato=
for run in $CHIAVETTE; do
	[[ $run =~ ^[0-9]+$ ]] || { echo "::error::numero di run non valido"; exit 1; }
	sha=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$run" -q .head_sha)
	echo "== chiavetta $run (${sha:0:7})"
	bash "$Q/apri-chiavetta.sh" "$run"
	for f in $(sudo ls $M/corredo | grep '^skl_59120000_.*\.img\.zst$'); do
		sudo zstd -dqcf "$M/corredo/$f" > /work/c.img
		mcopy -o -n -i /work/c.img ::/anathema/xkc.bin /work/c.bin
		h=$(sha256sum < /work/c.bin | cut -d' ' -f1)
		echo "$f: $(stat -c %s /work/c.bin) byte, $h"
		[ "$h" != "$XKC_PRIMA" ] || { trovato=$f; mv /work/c.img /work/inst/stick.img; mv /work/c.bin /work/inst/xkc-prima.bin; break; }
	done
	rm -f /work/c.img /work/c.bin
	if [ -n "$trovato" ]; then
		sudo cat $M/stick/stick.img > /work/m27/stick/stick.img; sudo cat $M/target_uuid > /work/m27/target_uuid
	fi
	bash "$Q/chiudi-chiavetta.sh"
	[ -z "$trovato" ] || break
done
[ -n "$trovato" ] || { echo "::error::nessun caricatore di queste chiavette ha la collezione del PC ($XKC_PRIMA)"; exit 1; }
echo "il PC è stato installato con: chiavetta $run, $trovato"
[[ $trovato =~ ^skl_59120000_([A-Za-z]+)_intera_rete([a-z0-9]+)(_audio-([a-z]+))?\.img\.zst$ ]] || { echo "::error::nome non previsto"; exit 1; }
{ echo "hdmi=${BASH_REMATCH[1]}"; echo "rete=${BASH_REMATCH[2]}"; echo "audio=${BASH_REMATCH[4]:-}"; echo "chiavetta=$run"; echo "commit=$sha"; } | tee -a "$GITHUB_OUTPUT"
A=$Q/../../rootfs-overlay/usr/local/lib/hackmate-live/anathema/attesa_grafica.py
mcopy -n -i /work/inst/stick.img ::/anathema/xkernel /work/inst/xkernel
python3 -I "$A" immagine correggi /work/inst/stick.img
mcopy -n -i /work/inst/stick.img ::/anathema/xkc.bin /work/inst/xkc.bin
(cd /work/inst && stat -c '%s %n' xkernel xkc.bin && sha256sum xkernel xkc-prima.bin xkc.bin)
[ "$(sha256sum < /work/inst/xkc.bin | cut -d' ' -f1)" = "$XKC_ATTESO" ] || { echo "::error::con l'attesa a 1 ms non è la xkc.bin di adesso sul PC"; exit 1; }
echo "con l'attesa a 1 ms è la xkc.bin che il PC usa adesso"
