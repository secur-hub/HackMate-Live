#!/bin/bash
# Metal: libMTLIGCCompilerPlugin.dylib di Tahoe è l'unico pezzo Intel solo x86_64h (da Haswell in poi) e in macOS 27 non
# risulta caricato. Qui si cambia l'etichetta in x86_64 (sottotipo 8 -> 3, come gli altri pezzi) e si rifirma ad hoc.
# Il codice resta quello: serve comunque un processore con AVX2.
#   metal-plugin-generico.sh CARTELLA_DI_AppleIntelGraphicsShared.bundle M27AOT
set -euo pipefail
B=$1; AOT=$2; F=$B/Contents/MacOS/libMTLIGCCompilerPlugin.dylib
python3 -I - "$F" <<'PY'
import struct, sys
d = bytearray(open(sys.argv[1], "rb").read())
if d[:4] != b"\xcf\xfa\xed\xfe" or struct.unpack_from("<I", d, 4)[0] != 0x01000007:
    sys.exit("plugin: non è un Mach-O x86_64 singolo")
s = struct.unpack_from("<I", d, 8)[0]
if s & 0xFFFFFF not in (3, 8):
    sys.exit(f"plugin: sottotipo inatteso {s:#x}")
struct.pack_into("<I", d, 8, s & 0xFF000000 | 3)
open(sys.argv[1], "wb").write(d)
print(f"plugin Metal Intel: sottotipo {s:#x} -> {s & 0xFF000000 | 3:#x}")
PY
"$AOT" --sign "$F" --ident com.apple.libMTLIGCCompilerPlugin
