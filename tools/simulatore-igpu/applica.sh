#!/bin/sh
# Aggiunge la finta grafica Intel (hml-igd) ai sorgenti di QEMU: applica.sh CARTELLA_DI_QEMU
set -eu
Q=${1:?serve la cartella dei sorgenti di QEMU}
D=$(cd "$(dirname "$0")" && pwd)
cp "$D/hml-igd.c" "$D/hml-igd-kbl.h" "$D/hml-igd-3d.h" "$D/hml-igd-inv.h" "$D/hml-igd-eu.h" "$D/hml-igd-sw.h" "$Q/hw/display/"
grep -q "hml-igd.c" "$Q/hw/display/meson.build" || \
	echo "system_ss.add(when: 'CONFIG_HML_IGD', if_true: files('hml-igd.c'))" >> "$Q/hw/display/meson.build"
grep -q "config HML_IGD" "$Q/hw/display/Kconfig" || printf '\nconfig HML_IGD\n    bool\n    default y if PCI_DEVICES\n    depends on PCI && MSI_NONBROKEN\n    select EDID\n' >> "$Q/hw/display/Kconfig"
echo "hml-igd aggiunto a $Q"
