#!/bin/bash
# Metal, fase 2b: prepara i pezzi Metal Intel da mettere nel disco di macOS 27 (metal-installa.py).
#   - anathema-media (con la parte cryptex-x86) e m27aot (che firma ad hoc), alla versione ANATHEMA_REV;
#   - da Tahoe 26.7.3: i pacchetti AppleIntelKBLGraphicsMTLDriver e AppleIntelGraphicsShared e la cache x86_64h;
#   - il driver Metal ricostruito dalla cache con cache-dylib di hao (commit e impronte fissati), firmato ad hoc;
#   - HMLMetalAdattatore (i 12 metodi tolti in macOS 27).
# Risultato: $W/metal/radice (percorsi come nel disco) e $W/metal/anathema-media. Sono file di Apple: restano nella
# macchina della prova (o sul PC, nella live), mai pubblicati. Va lanciato con LICENZE_APPLE=AGREE dalla cartella del
# repository, oppure con HML_RICERCA = la cartella con gli altri file di tools/ricerca-igpu (nella live /hml/intel).
# La usano le prove (prova-igpu-macos.yml) e la live (costruisci-in-alpine.sh intel, con HML_METAL=1). Si può fermare e
# rilanciare: quello che è già scaricato per intero non si riscarica.
# Variabili: ANATHEMA_REV, W (predefinita /work); HAO_REV, HAO_SHA_CACHE_DYLIB, HAO_SHA_DSC (predefinite qui sotto).
# HML_SOLO_STRUMENTI=1: solo la parte senza file di Apple (attrezzi e adattatore), per provarla dovunque.
set -euo pipefail
[ "${LICENZE_APPLE:-}" = AGREE ] || [ "${HML_SOLO_STRUMENTI:-0}" = 1 ] || { echo "serve LICENZE_APPLE=AGREE"; exit 1; }
RIC=${HML_RICERCA:-$PWD/tools/ricerca-igpu}
# cache-dylib di hao (github.com/lythka/hao, MIT): commit e impronte fissati
HAO_REV=${HAO_REV:-63b057bdd84307c0dba9582d0945977cafe4d1f2}
HAO_SHA_CACHE_DYLIB=${HAO_SHA_CACHE_DYLIB:-f6c2f712537de58134dcdfb8d8c26362988a5252defa377b8de5a63dd8439af6}
HAO_SHA_DSC=${HAO_SHA_DSC:-724e63e109ab6aa1f3d4ad47f010c5795540ca27b49806e88ae63e7fa0e3ad77}
W=${W:-/work}; R=$W/metal; mkdir -p "$R"
log() { echo "== $*"; }

log "anathema-media e m27aot ($ANATHEMA_REV)"
if [ ! -x "$R/anathema/target/release/anathema-media" ]; then
	rm -rf "$R/anathema"; git init -q "$R/anathema"
	git -C "$R/anathema" remote add origin https://github.com/summythq/anathema
	git -C "$R/anathema" fetch -q --depth 1 origin "$ANATHEMA_REV"; git -C "$R/anathema" checkout -q FETCH_HEAD
	# i driver di Anathema (da installer-v0.1.3 un sottomodulo): qui servono solo al controllo dei diritti, in fondo
	[ ! -f /hml/sottomodulo.sh ] || sh /hml/sottomodulo.sh "$R/anathema" || echo "  driver di Anathema non scaricati: niente controllo dei diritti"
	git -C "$R/anathema" apply "$RIC/anathema-media-x86.patch"
	# scambiare e copiare file nel volume, per «Aggiorna Anathema» (nella live sta accanto, nel repository in tools/attrezzo-volume)
	for p in "$RIC/apfs-edit-scambio.patch" "$RIC/../attrezzo-volume/apfs-edit-scambio.patch"; do
		[ ! -f "$p" ] || { git -C "$R/anathema" apply "$p"; break; }
	done
	(cd "$R/anathema" && cargo build -q --release --locked -p anathema-media)
fi
AM=$R/anathema/target/release/anathema-media
M27AOT=$R/aot-target/release/m27aot
[ -x "$M27AOT" ] || (cd "$R/anathema/tools/m27/aot" && CARGO_TARGET_DIR=$R/aot-target cargo build -q --release --locked)
cp "$AM" "$R/anathema-media"

if [ "${HML_SOLO_STRUMENTI:-0}" = 1 ]; then
	log "adattatore (senza file di Apple)"
	bash "$RIC/HMLMetalAdattatore/build.sh" "$R/solo-strumenti"
	exit 0
fi

log "Tahoe 26.7.3: pacchetti Intel e cache x86_64h"
P=$R/anathema/tools/m27/r273/pipeline
python3 -I "$P/fetch_apple.py" 25G342 --dest "$R/licenze" --license-only >/dev/null
URL=$(python3 -c "import sys; sys.path.insert(0, '$P'); import fetch_apple as f; print(f.find_product('25G342')[1])")
if [ ! -f "$R/.fatto-tahoe" ]; then     # senza il segno: mai scaricato, o scaricato a metà
	rm -rf "$R/tahoe"
	"$AM" m27-extract "$URL" --out "$R/tahoe" --work "$R/tahoe-lavoro" --parts system,cryptex-x86 \
		--filter System/Library/Extensions 2>&1 | grep -vE '^\s*[0-9.]+%' | tail -6
	rm -rf "$R/tahoe-lavoro"
	[ -d "$R/tahoe/system/System/Library/Extensions/AppleIntelKBLGraphicsMTLDriver.bundle" ] || { echo "Tahoe estratto senza i pacchetti Intel"; exit 4; }
	: >"$R/.fatto-tahoe"
fi
C=$R/tahoe/cryptex-x86/System/Library/dyld
ARCH=x86_64h; [ -f "$C/dyld_shared_cache_x86_64h" ] || ARCH=x86_64

# solo nomi: quali driver grafici Intel ha Tahoe (pacchetti e driver Metal nella cache). La HD 530 (skl) usa gli stessi
# pezzi KBL della 655: HMLGraficaIntel la presenta come 5912 e il kernel le dà AppleIntelKBLGraphics, che chiede il
# driver Metal KBL (MetalPluginName)
log "Tahoe: driver grafici Intel"
echo "  pacchetti: $(cd "$R/tahoe/system/System/Library/Extensions" && ls -d AppleIntel*Graphics*.bundle 2>/dev/null | sed 's/\.bundle$//' | tr '\n' ' ')"
echo "  driver Metal nella cache: $(LC_ALL=C grep -aoh 'Extensions/AppleIntel[A-Za-z]*MTLDriver\.bundle' "$C/dyld_shared_cache_$ARCH" 2>/dev/null | sort -u | sed 's,.*/,,; s/\.bundle$//' | tr '\n' ' ')"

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
DRV=AppleIntelKBLGraphicsMTLDriver
python3 -I "$T/cache_dylib.py" extract "$C" "$ARCH" \
	"/System/Library/Extensions/$DRV.bundle/Contents/MacOS/$DRV" "$R/$DRV.dylib" --report "$R/$DRV.json" | tail -4

log "funzioni che il driver Metal usa dalle librerie di sistema (solo i nomi)"
python3 -I -c "
import json, sys
r = json.load(open(sys.argv[1]))
for lib, nomi in r['binds'].items():
    if any(k in lib for k in ('IOAccelerator', 'IOKit', 'IOSurface', 'libSystem', 'CoreFoundation')):
        print(f'  {lib.rsplit(\"/\", 1)[-1]}: ' + ', '.join(nomi))
" "$R/$DRV.json" | cut -c1-3000

log "radice dei pezzi"
E=$R/radice/System/Library/Extensions
rm -rf "$R/radice"; mkdir -p "$E" "$R/radice/usr/lib"
for b in "$DRV.bundle" AppleIntelGraphicsShared.bundle; do
	cp -a "$R/tahoe/system/System/Library/Extensions/$b" "$E/"
done
# il plugin del compilatore degli shader è solo x86_64h: in macOS 27 sulla macchina virtuale AMD non risulta caricato.
# HML_PLUGIN_ORIGINALE=1 lo lascia com'è in Tahoe (per provarlo su un processore Intel)
if [ "${HML_PLUGIN_ORIGINALE:-0}" = 1 ]; then
	echo "  plugin del compilatore: originale (x86_64h), nessuna correzione"
else
	bash "$RIC/metal-plugin-generico.sh" "$E/AppleIntelGraphicsShared.bundle" "$M27AOT"
fi
install -m 755 "$R/$DRV.dylib" "$E/$DRV.bundle/Contents/MacOS/$DRV"
# la firma del pacchetto copre l'eseguibile di Tahoe, che qui non c'è più: si toglie, l'eseguibile nuovo è firmato
# ad hoc da solo (come fanno gli strumenti di Anathema per i programmi ricompilati)
rm -rf "$E/$DRV.bundle/Contents/_CodeSignature"
# HML_ADATTATORE_NEL_DRIVER=1: il driver chiede lui l'adattatore (LC_LOAD_WEAK_DYLIB), per gli Anathema in cui
# WindowServer è un programma di piattaforma e DYLD_INSERT_LIBRARIES non vale più (lista di fiducia, main d7a1104).
# Provato da F6 (51605491826) e, con la lista accesa sulla HD 530, da F11 (51663470721)
if [ "${HML_ADATTATORE_NEL_DRIVER:-0}" = 1 ]; then
	log "adattatore fra le librerie del driver Metal (HML_ADATTATORE_NEL_DRIVER=1)"
	python3 -I "$RIC/aggiungi-dylib.py" "$E/$DRV.bundle/Contents/MacOS/$DRV" /usr/lib/HMLMetalAdattatore.dylib --libera-sezioni
fi
"$M27AOT" --sign "$E/$DRV.bundle/Contents/MacOS/$DRV" --ident "com.apple.driver.$DRV"
bash "$RIC/HMLMetalAdattatore/build.sh" "$R/radice/usr/lib"
# il lanciatore di MTLCompilerService non va nella radice: lo mette metal-installa.py --xpc-lanciatore (si-servizio)
mv "$R/radice/usr/lib/HMLLanciatoreCompilatore" "$R/HMLLanciatoreCompilatore"
# con un Anathema che controlla i diritti all'avvio (AnathemaAMFI dal main d7a1104 in poi): nessun pezzo deve essere rifiutato
# (solo un controllo scritto nel registro; con le versioni di prima controlla.sh non fa niente)
if [ -f "$RIC/diritti-amfi/controlla.sh" ] && { command -v cc >/dev/null || command -v clang >/dev/null; }; then
	log "diritti dei pezzi e AnathemaAMFI ($ANATHEMA_REV)"
	bash "$RIC/diritti-amfi/controlla.sh" "$R/anathema" "$R/radice" || echo "  diritti: controllo non riuscito (si va avanti)"
fi
(cd "$R/radice" && find . -type f -printf '%s\t%p\n' | sort -k2)
