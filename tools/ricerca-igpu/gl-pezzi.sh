#!/bin/bash
# OpenGL Intel (passo 2 della proposta di A11, § 3.3): prepara i pezzi da mettere nel disco di macOS 27 per avere il
# renderer OpenGL accelerato Intel con il driver GL di Tahoe 26.7.3.
#   - anathema-media (apfs-edit, m27-extract) e m27aot (firma ad hoc) alla versione ANATHEMA_REV, come metal-pezzi.sh;
#   - con HML_GL=si: da Tahoe 26.7.3 il pacchetto AppleIntelKBLGraphicsGLDriver.bundle (Info.plist, risorse e il suo
#     libigdmd.dylib, già x86_64 su disco) con l'eseguibile ricostruito dalla cache x86_64h con cache-dylib di hao
#     (commit e impronte fissati, come metal-pezzi.sh): sottotipo 8 -> 3 se serve, niente _CodeSignature, firma ad hoc
#     con l'identità del pacchetto. In più AppleIntelGraphicsShared.bundle (libigc e il plugin degli shader portato a
#     x86_64 da metal-plugin-generico.sh), che il driver GL può chiedere per compilare gli shader;
#   - sempre: il programma di prova HMLProvaGL, la sua sonda HMLGLSonda.dylib e il servizio di launchd che lo lancia
#     (org.hackmate.provagl).
# Risultato: $W/gl/radice (percorsi come nel disco) e $W/gl/anathema-media. I file di Apple restano nella macchina della
# prova, mai pubblicati. Va lanciato dalla cartella del repository, con LICENZE_APPLE=AGREE.
# Variabili: ANATHEMA_REV, HAO_REV, HAO_SHA_CACHE_DYLIB, HAO_SHA_DSC, HML_GL (no|si), HML_GL_CONDIVISI (si|no),
# W (predefinita /work).
set -euo pipefail
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 1; }
REPO=$PWD
W=${W:-/work}; R=$W/gl; mkdir -p "$R"
GL=${HML_GL:-no}
log() { echo "== $*"; }

log "anathema-media e m27aot ($ANATHEMA_REV)"
if [ ! -x "$R/anathema/target/release/anathema-media" ]; then
	rm -rf "$R/anathema"; git init -q "$R/anathema"
	git -C "$R/anathema" remote add origin https://github.com/summythq/anathema
	git -C "$R/anathema" fetch -q --depth 1 origin "$ANATHEMA_REV"; git -C "$R/anathema" checkout -q FETCH_HEAD
	git -C "$R/anathema" apply "$REPO/tools/ricerca-igpu/anathema-media-x86.patch"
	(cd "$R/anathema" && cargo build -q --release -p anathema-media)
fi
AM=$R/anathema/target/release/anathema-media
cp "$AM" "$R/anathema-media"

rm -rf "$R/radice"; mkdir -p "$R/radice"
if [ "$GL" = si ]; then
	M27AOT=$R/aot-target/release/m27aot
	[ -x "$M27AOT" ] || (cd "$R/anathema/tools/m27/aot" && CARGO_TARGET_DIR=$R/aot-target cargo build -q --release)

	log "Tahoe 26.7.3: pacchetti Intel e cache x86_64h"
	P=$R/anathema/tools/m27/r273/pipeline
	python3 -I "$P/fetch_apple.py" 25G342 --dest "$R/licenze" --license-only >/dev/null
	URL=$(python3 -c "import sys; sys.path.insert(0, '$P'); import fetch_apple as f; print(f.find_product('25G342')[1])")
	if [ ! -d "$R/tahoe/system/System/Library/Extensions/AppleIntelKBLGraphicsGLDriver.bundle" ]; then
		"$AM" m27-extract "$URL" --out "$R/tahoe" --work "$R/tahoe-lavoro" --parts system,cryptex-x86 \
			--filter System/Library/Extensions 2>&1 | grep -vE '^\s*[0-9.]+%' | tail -6
		rm -rf "$R/tahoe-lavoro"
	fi
	X=$R/tahoe/system/System/Library/Extensions
	C=$R/tahoe/cryptex-x86/System/Library/dyld
	ARCH=x86_64h; [ -f "$C/dyld_shared_cache_x86_64h" ] || ARCH=x86_64
	echo "  pacchetti GL in Tahoe: $(cd "$X" && ls -d AppleIntel*GLDriver.bundle 2>/dev/null | sed 's/\.bundle$//' | tr '\n' ' ')"
	echo "  driver GL nella cache $ARCH: $(LC_ALL=C grep -aoh 'Extensions/AppleIntel[A-Za-z]*GLDriver\.bundle' "$C/dyld_shared_cache_$ARCH" 2>/dev/null | sort -u | sed 's,.*/,,; s/\.bundle$//' | tr '\n' ' ')"

	log "cache-dylib di hao ($HAO_REV)"
	if [ ! -f "$R/hao/release/host-tools/cache-dylib/cache_dylib.py" ]; then
		rm -rf "$R/hao"; git init -q "$R/hao"
		git -C "$R/hao" remote add origin https://github.com/lythka/hao
		git -C "$R/hao" config core.sparseCheckout true
		echo release/host-tools/cache-dylib/ > "$R/hao/.git/info/sparse-checkout"
		git -C "$R/hao" fetch -q --depth 1 origin "$HAO_REV"; git -C "$R/hao" checkout -q FETCH_HEAD
	fi
	T=$R/hao/release/host-tools/cache-dylib
	echo "$HAO_SHA_CACHE_DYLIB  $T/cache_dylib.py" | sha256sum -c - >/dev/null
	echo "$HAO_SHA_DSC  $T/dsc.py" | sha256sum -c - >/dev/null
	DRV=AppleIntelKBLGraphicsGLDriver
	python3 -I "$T/cache_dylib.py" extract "$C" "$ARCH" \
		"/System/Library/Extensions/$DRV.bundle/Contents/MacOS/$DRV" "$R/$DRV.dylib" --report "$R/$DRV.json" | tail -4

	log "librerie e numero di funzioni che il driver GL lega per nome (solo i nomi delle librerie)"
	python3 -I -c "
import json, sys
r = json.load(open(sys.argv[1]))
for lib, nomi in sorted(r.get('binds', {}).items()):
    print(f'  {lib}: {len(nomi)}')
for k, v in r.items():
    if k != 'binds' and isinstance(v, (int, str, bool)):
        print(f'  {k}: {v}'[:200])
" "$R/$DRV.json" | head -60

	log "radice dei pezzi"
	E=$R/radice/System/Library/Extensions; mkdir -p "$E"
	cp -a "$X/$DRV.bundle" "$E/"
	echo "  file del pacchetto in Tahoe (nomi): $(cd "$E/$DRV.bundle/Contents" && find . -type f ! -path './Resources/*' | sort | tr '\n' ' ')"
	echo "  risorse: $(find "$E/$DRV.bundle/Contents/Resources" -type f 2>/dev/null | wc -l) file"
	install -m 755 "$R/$DRV.dylib" "$E/$DRV.bundle/Contents/MacOS/$DRV"
	# il taglio dalla cache x86_64h lascia il sottotipo 8 (x86_64h): dyld di macOS 27 sulla macchina AMD lo rifiuta
	# («incompatible architecture»), come il plugin degli shader. Etichetta x86_64 (3), il codice resta quello (AVX2)
	python3 -I - "$E/$DRV.bundle/Contents/MacOS/$DRV" <<'PY'
import struct, sys
d = bytearray(open(sys.argv[1], "rb").read())
if d[:4] != b"\xcf\xfa\xed\xfe" or struct.unpack_from("<I", d, 4)[0] != 0x01000007:
    sys.exit("driver GL: non è un Mach-O x86_64 singolo")
s = struct.unpack_from("<I", d, 8)[0]
if s & 0xFFFFFF not in (3, 8):
    sys.exit(f"driver GL: sottotipo inatteso {s:#x}")
struct.pack_into("<I", d, 8, s & 0xFF000000 | 3)
open(sys.argv[1], "wb").write(d)
print(f"  driver GL: sottotipo {s:#x} -> {s & 0xFF000000 | 3:#x}, {len(d)} byte, tipo di file {struct.unpack_from('<I', d, 12)[0]}")
PY
	# la firma del pacchetto copre l'eseguibile di Tahoe, che non c'è più: si toglie e il nuovo si firma ad hoc da solo
	rm -rf "$E/$DRV.bundle/Contents/_CodeSignature"
	ID=$(python3 -I -c "import plistlib, sys; print(plistlib.load(open(sys.argv[1], 'rb'))['CFBundleIdentifier'])" "$E/$DRV.bundle/Contents/Info.plist")
	"$M27AOT" --sign "$E/$DRV.bundle/Contents/MacOS/$DRV" --ident "$ID"
	echo "  identità del pacchetto: $ID"
	if [ "${HML_GL_CONDIVISI:-si}" = si ]; then
		cp -a "$X/AppleIntelGraphicsShared.bundle" "$E/"
		"$REPO/tools/ricerca-igpu/metal-plugin-generico.sh" "$E/AppleIntelGraphicsShared.bundle" "$M27AOT"
	fi

	log "eseguibili nella radice: architettura e sottotipo, librerie che chiedono (solo nomi)"
	python3 -I - "$E" <<'PY'
import os, struct, sys
for d, _, fs in sorted(os.walk(sys.argv[1])):
    for f in sorted(fs):
        p = os.path.join(d, f)
        if "/Resources/" in p: continue
        b = open(p, "rb").read()
        if b[:4] != b"\xcf\xfa\xed\xfe": continue
        cpu, sub, tipo, ncmd = struct.unpack_from("<IIII", b, 4)
        libs, o = [], 32
        for _ in range(ncmd):
            cmd, size = struct.unpack_from("<II", b, o)
            if cmd in (0xC, 0x80000018, 0x8000001F, 0x80000023):  # LOAD/WEAK/REEXPORT/UPWARD_DYLIB
                n = struct.unpack_from("<I", b, o + 8)[0]
                libs.append(b[o + n:o + size].split(b"\0")[0].decode().rsplit("/", 1)[-1])
            o += size
        print(f"  {os.path.relpath(p, sys.argv[1])}: cpu {cpu:#x} sottotipo {sub & 0xFFFFFF}, tipo {tipo}, {len(b)} byte;"
              f" librerie: {', '.join(libs)}"[:900])
PY
	rm -rf "$R/tahoe"
fi

log "programma di prova HMLProvaGL e servizio di launchd"
D=$R/radice/usr/local/hml-gl; mkdir -p "$D" "$R/radice/Library/LaunchDaemons"
"$REPO/tools/ricerca-igpu/HMLProvaGL/build.sh" "$D"
python3 -I - "$R/radice/Library/LaunchDaemons/org.hackmate.provagl.plist" <<'PY'
import plistlib, sys
d = {"Label": "org.hackmate.provagl", "ProgramArguments": ["/usr/local/hml-gl/HMLProvaGL"],
     "RunAtLoad": True, "KeepAlive": False, "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console",
     # os_log dei framework anche sullo stderr; la sonda (HMLGLSonda.dylib): os_log con i valori, dlopen, IOKit
     "EnvironmentVariables": {"OS_ACTIVITY_DT_MODE": "1",
                              "DYLD_INSERT_LIBRARIES": "/usr/local/hml-gl/HMLGLSonda.dylib"}}
plistlib.dump(d, open(sys.argv[1], "wb"), fmt=plistlib.FMT_XML)
PY
(cd "$R/radice" && find . -type f -printf '%s\t%p\n' | sort -k2 | grep -v '/Resources/' | head -40)
echo "  file in tutto: $(find "$R/radice" -type f | wc -l)"
