#!/bin/bash
# Polaris (RX 470/480/570/580): prepara i pezzi dello spazio utente grafico e video di Tahoe 26.7.3 da mettere nel
# disco di macOS 27, come gl-pezzi.sh e metal-pezzi.sh per Intel (§ 3.3, § 3.4c).
#   - anathema-media (apfs-edit, m27-extract con la parte cryptex-x86) e m27aot (firma ad hoc) alla versione ANATHEMA_REV;
#   - con HML_POLARIS=si: da Tahoe 26.7.3 i pacchetti AMDMTLBronzeDriver (Metal), AMDRadeonX4000GLDriver (OpenGL),
#     AMDRadeonVADriver e AMDRadeonVADriver2 (video UVD/VCE) e AMDShared; polaris-taglia.py ricostruisce con cache-dylib
#     di hao (commit e impronte fissati) le immagini che stanno solo nella cache x86_64h, porta a x86_64 i Mach-O che
#     sul disco sono solo x86_64h, toglie _CodeSignature dove serve; poi m27aot li firma ad hoc (nessun diritto);
#   - sempre: il programma di prova HMLProvaPolaris e il servizio di launchd che lo lancia (org.hackmate.provapolaris).
# Risultato: $W/polaris/radice (percorsi come nel disco) e $W/polaris/anathema-media. Sono file di Apple: restano nella
# macchina della prova, mai pubblicati. Va lanciato dalla cartella del repository, con LICENZE_APPLE=AGREE.
# Variabili: ANATHEMA_REV, HAO_REV, HAO_SHA_CACHE_DYLIB, HAO_SHA_DSC, HML_POLARIS (si|no), HML_POLARIS_PACCHETTI
# (nomi dei pacchetti, predefiniti i cinque sopra), HML_POLARIS_ADATTATORE (si|no: HMLMetalAdattatore per i 12 metodi
# tolti in macOS 27, caricato nel programma di prova), HML_POLARIS_CORREZIONI (si|no: polaris-correzioni.py sul driver
# Metal, buffer Managed -> Shared e heap Shared, visti su una RX 580 vera da HacktinMac), HML_ADATTATORE_NEL_DRIVER (1: il
# driver Metal chiede lui l'adattatore, per gli Anathema con la lista di fiducia, come metal-pezzi.sh), W (predefinita /work).
set -euo pipefail
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 1; }
REPO=$PWD
QUI=$REPO/tools/ricerca-amd/polaris-utente
W=${W:-/work}; R=$W/polaris; mkdir -p "$R"
SI=${HML_POLARIS:-si}
PACCHETTI=${HML_POLARIS_PACCHETTI:-"AMDShared.bundle AMDMTLBronzeDriver.bundle AMDRadeonX4000GLDriver.bundle AMDRadeonVADriver.bundle AMDRadeonVADriver2.bundle"}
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
if [ "$SI" = si ]; then
	M27AOT=$R/aot-target/release/m27aot
	[ -x "$M27AOT" ] || (cd "$R/anathema/tools/m27/aot" && CARGO_TARGET_DIR=$R/aot-target cargo build -q --release)

	log "Tahoe 26.7.3: pacchetti di System/Library/Extensions e cache x86_64h"
	P=$R/anathema/tools/m27/r273/pipeline
	python3 -I "$P/fetch_apple.py" 25G342 --dest "$R/licenze" --license-only >/dev/null
	URL=$(python3 -c "import sys; sys.path.insert(0, '$P'); import fetch_apple as f; print(f.find_product('25G342')[1])")
	if [ ! -d "$R/tahoe/system/System/Library/Extensions/AMDShared.bundle" ]; then
		"$AM" m27-extract "$URL" --out "$R/tahoe" --work "$R/tahoe-lavoro" --parts system,cryptex-x86 \
			--filter System/Library/Extensions 2>&1 | grep -vE '^\s*[0-9.]+%' | tail -6
		rm -rf "$R/tahoe-lavoro"
	fi
	X=$R/tahoe/system/System/Library/Extensions
	C=$R/tahoe/cryptex-x86/System/Library/dyld
	echo "  pacchetti AMD in Tahoe: $(cd "$X" && ls -d AMD*.bundle ATI*.bundle 2>/dev/null | sed 's/\.bundle$//' | tr '\n' ' ')"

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

	log "pacchetti di Polaris: taglio, sottotipo, firma del pacchetto"
	E=$R/radice/System/Library/Extensions; mkdir -p "$E"
	# shellcheck disable=SC2086
	python3 -I "$QUI/polaris-taglia.py" --hao "$T" --cache "$C" --ext "$X" --out "$E" --firma "$R/da-firmare.txt" $PACCHETTI

	# prima della firma: correzioni del driver Metal e, se chiesto, l'adattatore fra le sue librerie
	BRONZE=$E/AMDMTLBronzeDriver.bundle/Contents/MacOS/AMDMTLBronzeDriver
	if [ "${HML_POLARIS_CORREZIONI:-si}" = si ] && [ -f "$BRONZE" ]; then
		log "correzioni del driver Metal (polaris-correzioni.py; HML_POLARIS_CORREZIONI=no per farne a meno)"
		python3 -I "$REPO/tools/ricerca-amd/polaris-correzioni.py" metal "$BRONZE"
	fi
	if [ "${HML_ADATTATORE_NEL_DRIVER:-0}" = 1 ] && [ -f "$BRONZE" ]; then
		[ "${HML_POLARIS_ADATTATORE:-si}" = si ] || { echo "HML_ADATTATORE_NEL_DRIVER=1 vuole HML_POLARIS_ADATTATORE=si"; exit 1; }
		log "adattatore fra le librerie del driver Metal (HML_ADATTATORE_NEL_DRIVER=1)"
		python3 -I "$REPO/tools/ricerca-igpu/aggiungi-dylib.py" "$BRONZE" /usr/lib/HMLMetalAdattatore.dylib --libera-sezioni
	fi

	log "firma ad hoc con m27aot (nessun diritto)"
	while IFS=$'\t' read -r f id; do
		"$M27AOT" --sign "$f" --ident "$id" >/dev/null
		echo "  ${f#"$E"/}: firmato ad hoc ($id)"
	done < "$R/da-firmare.txt"

	log "eseguibili nella radice: architettura e sottotipo, librerie che chiedono (solo nomi)"
	python3 -I - "$E" <<'PY'
import os, struct, sys
for d, _, fs in sorted(os.walk(sys.argv[1])):
    for f in sorted(fs):
        p = os.path.join(d, f)
        if "/Resources/" in p or os.path.islink(p): continue
        b = open(p, "rb").read()
        if b[:4] != b"\xcf\xfa\xed\xfe": continue
        cpu, sub, tipo, ncmd = struct.unpack_from("<IIII", b, 4)
        libs, o, firma = [], 32, "nessuna"
        for _ in range(ncmd):
            cmd, size = struct.unpack_from("<II", b, o)
            if cmd in (0xC, 0x80000018, 0x8000001F, 0x80000023):  # LOAD/WEAK/REEXPORT/UPWARD_DYLIB
                n = struct.unpack_from("<I", b, o + 8)[0]
                libs.append(b[o + n:o + size].split(b"\0")[0].decode().rsplit("/", 1)[-1])
            elif cmd == 0x1D:
                firma = "presente"
            o += size
        print(f"  {os.path.relpath(p, sys.argv[1])}: cpu {cpu:#x} sottotipo {sub & 0xFFFFFF}, tipo {tipo}, {len(b)} byte,"
              f" firma {firma}; librerie: {', '.join(libs)}"[:1000])
PY
	echo "  grandezza dei pacchetti: $(du -sh "$E" | cut -f1)"
	# i 12 metodi set*GlobalConstants* tolti in macOS 27 li chiama anche il driver Bronze (polaris-inventario.py, sezione
	# 15): lo stesso HMLMetalAdattatore del Metal Intel, caricato nel programma di prova con DYLD_INSERT_LIBRARIES
	if [ "${HML_POLARIS_ADATTATORE:-si}" = si ]; then
		mkdir -p "$R/radice/usr/lib"
		"$REPO/tools/ricerca-igpu/HMLMetalAdattatore/build.sh" "$R/radice/usr/lib" | tail -2
		rm -f "$R/radice/usr/lib/HMLLanciatoreCompilatore"
	fi
	rm -rf "$R/tahoe"
fi

log "programma di prova HMLProvaPolaris e servizio di launchd"
D=$R/radice/usr/local/hml-polaris; mkdir -p "$D" "$R/radice/Library/LaunchDaemons"
"$QUI/HMLProvaPolaris/build.sh" "$D"
python3 -I - "$R/radice/Library/LaunchDaemons/org.hackmate.provapolaris.plist" "$R/radice/usr/lib/HMLMetalAdattatore.dylib" \
	"${HML_ADATTATORE_NEL_DRIVER:-0}" <<'PY'
import os, plistlib, sys
d = {"Label": "org.hackmate.provapolaris", "ProgramArguments": ["/usr/local/hml-polaris/HMLProvaPolaris"],
     "RunAtLoad": True, "KeepAlive": False, "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console",
     # os_log dei framework (Metal, OpenGL, VideoToolbox, AppleGVA) anche sullo stderr, quindi sulla console
     "EnvironmentVariables": {"OS_ACTIVITY_DT_MODE": "1"}}
# con l'adattatore nel driver niente variabile: la prova dice se arriva davvero dal driver
if os.path.exists(sys.argv[2]) and sys.argv[3] != "1":
    d["EnvironmentVariables"]["DYLD_INSERT_LIBRARIES"] = "/usr/lib/HMLMetalAdattatore.dylib"
plistlib.dump(d, open(sys.argv[1], "wb"), fmt=plistlib.FMT_XML)
PY
echo "  file in tutto: $(find "$R/radice" -type f | wc -l)"
