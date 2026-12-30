#!/bin/sh
# Mette NVClean e AnathemaMetalNub fra i kext del passo 70 di Anathema 0.1.5 (la riga di kcbuild), e basta.
#   passo70-nvidia.sh ANATHEMA      la cartella dei sorgenti; poi il passo 70 vuole NVIDIA_EXT=cartella con i due .kext
# Se la riga non è quella attesa si ferma: niente collezioni a metà. Lo prova anche prova-gtx1660-linux, senza Apple.
set -eu
P=$1/tools/m27/r273/pipeline/70-stick-portable.sh; K=$1/tools/kcbuild.py
RADICI="net.summyt.anathema.nvclean net.summyt.anathema.metalnub"
[ "$(grep -c -- '--ext "$S/ext_ana" --ext "$KDK273/Extensions"' "$P")" = 1 ] && [ "$(grep -c 'com.apple.AppleGraphicsDeviceControl net.summyt.anathema.accel' "$P")" = 1 ] \
	|| { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
sed -i -e 's|--ext "$S/ext_ana" --ext "$KDK273/Extensions"|--ext "$S/ext_ana" --ext "$NVIDIA_EXT" --ext "$KDK273/Extensions"|' \
	-e "s|com.apple.AppleGraphicsDeviceControl net.summyt.anathema.accel|com.apple.AppleGraphicsDeviceControl $RADICI net.summyt.anathema.accel|" "$P"
# elenco dei driver (plist del prelink): posto per 1 MB invece di 512 KB, come per i driver AMD, portatili e Wi-Fi
grep -qx '    PLIST_RESERVE = 0x80000' "$K" && grep -qx '    STUB_VA\[0\] = cur + PLIST_RESERVE + 0x1000 + 0x800' "$K" \
	|| { echo "kcbuild.py di questa versione non ha la riserva dell'elenco attesa"; exit 4; }
sed -i 's/^    PLIST_RESERVE = 0x80000$/    PLIST_RESERVE = 0x100000/' "$K"
grep -q 'NVIDIA_EXT' "$P" && grep -q "$RADICI" "$P" && bash -n "$P" && echo "passo 70: NVClean e AnathemaMetalNub fra i kext"
