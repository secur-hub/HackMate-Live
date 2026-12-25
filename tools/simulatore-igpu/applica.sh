#!/bin/sh
# Aggiunge la finta grafica Intel (hml-igd) ai sorgenti di QEMU: applica.sh CARTELLA_DI_QEMU
# (con hml-hda.c, se c'è: il codec HDMI della grafica e il controller HDA con l'ID del chipset, per audio=on)
set -eu
Q=${1:?serve la cartella dei sorgenti di QEMU}
D=$(cd "$(dirname "$0")" && pwd)
cp "$D/hml-igd.c" "$D/hml-igd-kbl.h" "$Q/hw/display/"
grep -q "hml-igd.c" "$Q/hw/display/meson.build" || \
	echo "system_ss.add(when: 'CONFIG_HML_IGD', if_true: files('hml-igd.c'))" >> "$Q/hw/display/meson.build"
if [ -f "$D/hml-hda.c" ]; then
	cp "$D/hml-hda.c" "$D/hml-igd-audio.h" "$Q/hw/display/"
	grep -q "hml-hda.c" "$Q/hw/display/meson.build" || \
		echo "system_ss.add(when: ['CONFIG_HML_IGD', 'CONFIG_HDA'], if_true: files('hml-hda.c'))" >> "$Q/hw/display/meson.build"
fi
# hml-hda-realtek.c, se c'è: il codec analogico Realtek da PC fisso finto (dispositivo a parte, spento se non lo si mette)
if [ -f "$D/hml-hda-realtek.c" ]; then
	cp "$D/hml-hda-realtek.c" "$Q/hw/display/"
	grep -q "hml-hda-realtek.c" "$Q/hw/display/meson.build" || \
		echo "system_ss.add(when: ['CONFIG_HML_IGD', 'CONFIG_HDA'], if_true: files('hml-hda-realtek.c'))" >> "$Q/hw/display/meson.build"
fi
grep -q "config HML_IGD" "$Q/hw/display/Kconfig" || printf '\nconfig HML_IGD\n    bool\n    default y if PCI_DEVICES\n    depends on PCI && MSI_NONBROKEN\n    select EDID\n' >> "$Q/hw/display/Kconfig"
echo "hml-igd aggiunto a $Q"
