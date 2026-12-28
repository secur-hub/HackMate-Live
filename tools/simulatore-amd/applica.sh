#!/bin/sh
# Aggiunge la finta AMD Navi 21 (hml-amd) ai sorgenti di QEMU: applica.sh CARTELLA_DI_QEMU (stesso metodo di
# tools/simulatore-igpu/applica.sh)
set -eu
Q=${1:?serve la cartella dei sorgenti di QEMU}
D=$(cd "$(dirname "$0")" && pwd)
cp "$D/hml-amd.c" "$Q/hw/display/hml-amd.c"
grep -q "hml-amd.c" "$Q/hw/display/meson.build" || \
	echo "system_ss.add(when: 'CONFIG_HML_AMD', if_true: files('hml-amd.c'))" >> "$Q/hw/display/meson.build"
grep -q "config HML_AMD" "$Q/hw/display/Kconfig" || printf '\nconfig HML_AMD\n    bool\n    default y if PCI_DEVICES\n    depends on PCI && MSI_NONBROKEN\n    select BITBANG_I2C\n' >> "$Q/hw/display/Kconfig"
echo "hml-amd aggiunto a $Q"
