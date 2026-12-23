#!/bin/sh
# La tabella video (VBT) vera dei NUC8 (NUC8i3BEx / i5BEx / i7BEx), estratta dal BIOS Intel BE0087 che si trova
# nell'archivio pubblico github.com/mackonsti/nuc8i7beh. Il file non va nel nostro repository: lo si rifà qui.
#   vbt-nuc8.sh CARTELLA   ->  CARTELLA/vbt-nuc8.bin      (servono git, python3 con venv e pip)
set -eu
D=${1:?serve una cartella}; mkdir -p "$D"; cd "$D"
[ -d mackonsti ] || git clone -q --depth 1 --filter=blob:none --sparse https://github.com/mackonsti/nuc8i7beh mackonsti
git -C mackonsti sparse-checkout set BIOS >/dev/null
python3 -m venv venv >/dev/null && venv/bin/pip install -q uefi_firmware
python3 -c "import zipfile; zipfile.ZipFile('mackonsti/BIOS/BE0087 Intel BIOS.zip').extract('BE0087.bio', '.')"
rm -rf BE0087.bio_output fv.bin fv.bin_output
venv/bin/uefi-firmware-parser -b -e -O BE0087.bio > /dev/null 2>&1
# il volume vero è incapsulato: lo si prende dal primo «_FVH» della sezione e lo si rilegge
python3 - <<'PYEND'
import glob
d = open(glob.glob("BE0087.bio_output/volume-*/file-*/section0.guid")[0], "rb").read()
i = d.find(b"_FVH") - 40
open("fv.bin", "wb").write(d[i:])
PYEND
venv/bin/uefi-firmware-parser -b -e -O fv.bin > /dev/null 2>&1
f=$(find fv.bin_output -path '*file-56752da9-de6b-4895-8819-1945b6b76c22*' -name 'section0.raw' | head -1)
[ -n "$f" ] || { echo "VBT non trovata nel BIOS" >&2; exit 1; }
python3 - "$f" <<'PYEND'
import struct, sys
d = open(sys.argv[1], "rb").read()
i = d.find(b"$VBT")
size = struct.unpack_from("<H", d, i + 24)[0]
open("vbt-nuc8.bin", "wb").write(d[i:i + size])
print(f"vbt-nuc8.bin: {size} byte, firma {d[i:i+20].decode(errors='replace').strip()}")
PYEND
