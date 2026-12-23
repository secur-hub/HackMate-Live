#!/bin/bash
# Video Intel (passo 1 della proposta di A11, § 3.3): prepara i pezzi da mettere nel disco di macOS 27 per la decodifica e
# la codifica video hardware con i driver di Tahoe 26.7.3.
#   - anathema-media (apfs-edit, m27-extract) alla versione ANATHEMA_REV, come metal-pezzi.sh;
#   - con HML_VIDEO=si: da Tahoe 26.7.3 (solo la parte system, cartella Extensions) AppleIntelKBLGraphicsVADriver.bundle
#     e la VAME del modello (HML_MODELLO=cfl: AppleIntelCFLGraphicsVAME; skl, kbl: AppleIntelKBLGraphicsVAME;
#     HML_VAME=tutte: tutte e due). Sono già x86_64 su disco e firmati da Apple: si copiano così come sono
#     (HML_VIDEO_FIRMA=adhoc: senza _CodeSignature e con l'eseguibile firmato ad hoc da m27aot);
#   - sempre: il programma di prova HMLProvaVideo, la sua sonda HMLVideoSonda.dylib e il servizio di launchd che lo lancia
#     (org.hackmate.provavideo).
# Risultato: $W/video/radice (percorsi come nel disco), $W/video/anathema-media e $W/video/HMLLanciatoreVideo. I file di Apple restano nella macchina
# della prova, mai pubblicati. Va lanciato dalla cartella del repository, con LICENZE_APPLE=AGREE.
# Variabili: ANATHEMA_REV, HML_VIDEO (no|si), HML_MODELLO (cfl|skl|kbl), HML_VAME, HML_VIDEO_FIRMA, HML_VIDEO_FINTO,
# W (predefinita /work).
set -euo pipefail
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 1; }
REPO=$PWD
W=${W:-/work}; R=$W/video; mkdir -p "$R"
VIDEO=${HML_VIDEO:-no}; MODELLO=${HML_MODELLO:-cfl}
log() { echo "== $*"; }

log "anathema-media ($ANATHEMA_REV)"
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
if [ "$VIDEO" = si ]; then
	case "$MODELLO" in cfl) VAME=(AppleIntelCFLGraphicsVAME) ;; *) VAME=(AppleIntelKBLGraphicsVAME) ;; esac
	[ "${HML_VAME:-}" = tutte ] && VAME=(AppleIntelCFLGraphicsVAME AppleIntelKBLGraphicsVAME)
	PEZZI=(AppleIntelKBLGraphicsVADriver "${VAME[@]}")
	log "Tahoe 26.7.3: pacchetti video Intel (${PEZZI[*]})"
	P=$R/anathema/tools/m27/r273/pipeline
	python3 -I "$P/fetch_apple.py" 25G342 --dest "$R/licenze" --license-only >/dev/null
	URL=$(python3 -c "import sys; sys.path.insert(0, '$P'); import fetch_apple as f; print(f.find_product('25G342')[1])")
	if [ ! -d "$R/tahoe/system/System/Library/Extensions/AppleIntelKBLGraphicsVADriver.bundle" ]; then
		"$AM" m27-extract "$URL" --out "$R/tahoe" --work "$R/tahoe-lavoro" --parts system \
			--filter System/Library/Extensions 2>&1 | grep -vE '^\s*[0-9.]+%' | tail -6
		rm -rf "$R/tahoe-lavoro"
	fi
	X=$R/tahoe/system/System/Library/Extensions
	echo "  pacchetti video in Tahoe: $(cd "$X" && ls -d AppleIntel*VA*.bundle AppleIntel*VAME*.bundle 2>/dev/null | sort -u | sed 's/\.bundle$//' | tr '\n' ' ')"
	E=$R/radice/System/Library/Extensions; mkdir -p "$E"
	for b in "${PEZZI[@]}"; do
		[ -d "$X/$b.bundle" ] || { echo "::error::$b.bundle non c'è in Tahoe"; exit 1; }
		cp -a "$X/$b.bundle" "$E/"
	done
	if [ "${HML_VIDEO_FIRMA:-apple}" = adhoc ]; then
		log "firma ad hoc (m27aot)"
		M27AOT=$R/aot-target/release/m27aot
		[ -x "$M27AOT" ] || (cd "$R/anathema/tools/m27/aot" && CARGO_TARGET_DIR=$R/aot-target cargo build -q --release)
		for b in "${PEZZI[@]}"; do
			rm -rf "$E/$b.bundle/Contents/_CodeSignature"
			"$M27AOT" --sign "$E/$b.bundle/Contents/MacOS/$b" --ident "com.apple.$b"
		done
	fi
	log "pacchetti copiati: eseguibili (architetture), identità, firma"
	python3 -I - "$E" "${PEZZI[@]}" <<'PY'
import os, plistlib, struct, sys
E = sys.argv[1]
TIPI = {0x01000007: "x86_64", 0x0100000C: "arm64"}
for b in sys.argv[2:]:
    c = os.path.join(E, b + ".bundle", "Contents")
    info = plistlib.load(open(os.path.join(c, "Info.plist"), "rb"))
    ese = os.path.join(c, "MacOS", info.get("CFBundleExecutable", b))
    d = open(ese, "rb").read(4096)
    archi = []
    m = struct.unpack_from(">I", d, 0)[0]
    if m == 0xCAFEBABE:
        for i in range(struct.unpack_from(">I", d, 4)[0]):
            t, s = struct.unpack_from(">2I", d, 8 + 20 * i)
            archi.append(f"{TIPI.get(t, hex(t))}/{s & 0xFFFFFF}")
    else:
        t, s = struct.unpack_from("<2I", d, 4)
        archi.append(f"{TIPI.get(t, hex(t))}/{s & 0xFFFFFF}")
    firma = "sì" if os.path.isdir(os.path.join(c, "_CodeSignature")) else "no"
    print(f"  {b}: {info.get('CFBundleIdentifier')} {info.get('CFBundleShortVersionString', '')}, eseguibile "
          f"{os.path.getsize(ese)} byte, {', '.join(archi)}; _CodeSignature {firma}")
PY
fi

log "programma di prova HMLProvaVideo e servizio di launchd"
C=$R/radice/usr/local/hml-video; mkdir -p "$C" "$R/radice/Library/LaunchDaemons"
"$REPO/tools/ricerca-igpu/HMLProvaVideo/build.sh" "$C"
# il lanciatore dei servizi XPC dei video non va nella radice: lo mette il workflow al posto degli eseguibili (servizi=si)
mv "$C/HMLLanciatoreVideo" "$R/HMLLanciatoreVideo"
# HML_VIDEO_PILE="SECONDI ..." (solo prove): pile dei thread del servizio di codifica e dei passi «cod» (sonda.c)
[ -z "${HML_VIDEO_PILE:-}" ] || { printf '%s\n' "$HML_VIDEO_PILE" > "$C/pile.txt"; echo "  pile dei thread a: $HML_VIDEO_PILE s"; }
# HML_VIDEO_FINTO=MODELLO:BOARD-ID (solo prove): la sonda dà quell'identità ad AppleGVA nel programma e nei servizi XPC
[ -z "${HML_VIDEO_FINTO:-}" ] || { printf '%s' "$HML_VIDEO_FINTO" > "$C/finto.txt"; echo "  identità finta per la sonda: $HML_VIDEO_FINTO"; }
python3 -I - "$R/radice/Library/LaunchDaemons/org.hackmate.provavideo.plist" "${HML_VIDEO_FINTO:-}" <<'PY'
import plistlib, sys
d = {"Label": "org.hackmate.provavideo", "ProgramArguments": ["/usr/local/hml-video/HMLProvaVideo"],
     "RunAtLoad": True, "KeepAlive": False, "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console",
     # i messaggi di sistema (os_log) dei framework video nel nostro processo anche sullo stderr, quindi sulla console
     # e la sonda (HMLVideoSonda.dylib): os_log con i valori, dlopen, IOKit, sysctl dei framework video nel processo
     "EnvironmentVariables": {"OS_ACTIVITY_DT_MODE": "1",
                              "DYLD_INSERT_LIBRARIES": "/usr/local/hml-video/HMLVideoSonda.dylib"}}
if sys.argv[2]:
    d["EnvironmentVariables"]["HML_SONDA_FINTO"] = sys.argv[2]
plistlib.dump(d, open(sys.argv[1], "wb"), fmt=plistlib.FMT_XML)
PY
(cd "$R/radice" && find . -type f -printf '%s\t%p\n' | sort -k2 | grep -v '/Resources/' | head -40)
echo "  file in tutto: $(find "$R/radice" -type f | wc -l)"
