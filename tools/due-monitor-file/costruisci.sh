#!/bin/bash
# In alpine, come root: la collezione del PC rifatta tre volte con gli stessi script e gli stessi valori della chiavetta con
# cui è stato installato (HML_HDMI, HML_RETE e HML_AUDIO li ha trovati trova.sh): normale, senza nessuna modifica (nemmeno
# quella dell'attesa di 10 s, come era installata), con AAPL,GfxYTile di base, e con in più due-monitor.py. Ognuna in /work/fatte/NOME.
set -euo pipefail
: "${HML_HDMI:?}" "${HML_RETE:?}"
export HML_MODELLO=skl HML_IGPU=59120000 HML_MEMORIA= HML_HDMI HML_RETE HML_AUDIO
export HML_ATTESA_OBBLIGATORIA=1 LICENZE_APPLE
for v in normale ytile ytile-due; do
	HML_YTILE_DI_BASE=0; HML_DUE_MONITOR=0; HML_ATTESA_GRAFICA=0
	[ $v = normale ] || { HML_YTILE_DI_BASE=1; HML_ATTESA_GRAFICA=1; }
	[ $v != ytile-due ] || HML_DUE_MONITOR=1
	export HML_YTILE_DI_BASE HML_DUE_MONITOR HML_ATTESA_GRAFICA HML_RICERCA=/work/ric-$v
	echo "=== collezione: $v"
	bash "$HML_RICERCA/chiavetta-intel.sh" > "/work/registro-$v.log" 2>&1 || { tail -n 80 "/work/registro-$v.log" | cut -c1-300; exit 1; }
	grep -E '^===|^patch:|AAPL|due monitor|attesa della|collezione|lista dei|IOAudioHDA' "/work/registro-$v.log" | cut -c1-200
	mkdir -p "/work/fatte/$v"
	for f in xkc.bin xkernel; do MTOOLS_SKIP_CHECK=1 mcopy -o -n -i /work/m27/stick/stick.img "::/anathema/$f" "/work/fatte/$v/$f"; done
	[ "$HML_AUDIO" != ioaudiohda ] || export HML_IOAUDIOHDA_KEXT=/work/terzi/IOAudioHDA.kext      # si compila una volta, come per il corredo
done
