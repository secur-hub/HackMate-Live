#!/bin/bash
# Il disco USB separato per la prova della RX 570 sul «PC B85»: macOS 27 già installato, come lo scrive la live 1.13, più la
# prova dei driver AMD da far partire a mano, per un avvio solo. Non è la chiavetta della 1.13 e non la cambia.
#   sudo -E tools/ricerca-amd/pc-b85/costruisci.sh BASE        (lo lancia chiavetta-rx570-b85.yml, dalla radice del repository)
#     BASE   un secondo checkout del repository, a prossima-versione b042a6b: da lì vengono la live e il caricatore stabile
#   /work/polaris  i pezzi già fatti da polaris-pezzi.sh (radice e anathema-media), con HML_ADATTATORE_NEL_DRIVER=1
#   /work/m27  la copia personale già aperta (costruisci-in-alpine.sh importa, con gli script di BASE)
# Variabili: ANATHEMA_REV, LICENZE_APPLE=AGREE.
#
# Risultato: /work/rx570-b85.img (GPT: EFI e macOS), da scrivere con balenaEtcher su un disco USB.
#   \anathema\xkc.bin       la collezione stabile che la guida 1.13 sceglie per questo PC (tests/test_pc_b85.py): rete
#                           Realtek (AnathemaRE), audio ALC887 (IOAudioHDA), attesa della grafica corretta, nessun kext AMD
#   \anathema\usbmap.txt    la riga delle porte USB di quella scheda madre (usb-porte.py), come farebbe la live lì
#   /usr/local/hackmate/rx570/xkc-amd.bin   la collezione con i kext AMD, stessa rete e stesso audio. NON è nella partizione
#                           EFI: ce la copia prova-rx570.sh come xkc-try.bin quando la persona è pronta. Così il primo avvio è
#                           sempre quello stabile
#   salva-registri.sh       a ogni avvio salva i registri del caricatore dentro macOS (solo amministratori, 64 MB al massimo)
#   pacchetti Polaris       driver Metal, OpenGL e video di Tahoe 26.7.3, con l'adattatore: fermi finché non c'è la collezione AMD
# Nel disco NON ci sono la ROM della scheda, programmi di prova automatici, accesso automatico né numeri di serie.
# Un processore solo (cpus=1), come la copia: il guardiano è stato provato così.
#
# Da Apple (serve il sì del proprietario, per ogni costruzione): KDK di macOS 27.3 (26C60) e di Tahoe 26.7.3 (25G342),
# intestazioni del kernel dall'SDK, e dall'installatore di Tahoe 26.7.3 la licenza, System/Library/Extensions e la cache dyld
# x86_64h. Niente altro: macOS 27.3 viene dalla copia personale cifrata.
set -euo pipefail
BASE=$(cd "${1:?serve la cartella con prossima-versione}" && pwd); QUI=$PWD; B85=$QUI/tools/ricerca-amd/pc-b85
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
: "${ANATHEMA_REV:?serve ANATHEMA_REV}"; export MTOOLS_SKIP_CHECK=1
[ -s /work/m27/target_uuid ] && [ -f /work/m27/stick/stick.img ] || { echo "manca la copia aperta in /work/m27"; exit 2; }
[ -x /work/polaris/anathema-media ] && [ -d /work/polaris/radice/System/Library/Extensions/AMDMTLBronzeDriver.bundle ] || { echo "mancano i pezzi di Polaris"; exit 2; }
grep -q "$ANATHEMA_REV" "$BASE/rootfs-overlay/usr/local/lib/hackmate-live/hmlanathema.py" || { echo "la live di BASE usa un altro Anathema"; exit 4; }
log() { echo; echo "== [$(date -u +%H:%M:%S)] $*"; }
alpine() { docker run --rm -i -e ANATHEMA_REV -e LICENZE_APPLE "$@"; }
leggi() { mcopy -n -i "$1" "::/anathema/$2" -; }
impronta() { sha256sum | cut -c1-64; }

log "gli script della live 1.13, con la cartella intel come nella ISO"
rm -rf /work/hml /work/T; mkdir -p /work/T; cp -R "$BASE/rootfs-overlay/usr/local/lib/hackmate-live/anathema" /work/hml
sed -n '/^I="\$T/,/^log "Compilo la libreria/p' "$BASE/scripts/03-configure-autostart.sh" | sed '$d' > /work/copia.sh
T=/work/T SRC=$BASE sh -eu /work/copia.sh; cp -R /work/T/usr/local/lib/hackmate-live/anathema/intel /work/hml/intel

log "collezione stabile: quella della guida per questo PC (skl|59120000|CD||re|ioaudiohda, senza Metal)"
alpine -e HML_MODELLO=skl -e HML_IGPU=59120000 -e HML_HDMI=CD -e HML_RETE=re -e HML_AUDIO=ioaudiohda -e HML_METAL=0 -e HML_SENZA_INTEL=1 \
	-e HML_ATTESA_OBBLIGATORIA=1 -v /work:/work -v /work/hml:/hml:ro alpine:3.25 \
	sh -c 'apk add -q --no-cache bash >/dev/null && exec bash /hml/costruisci-in-alpine.sh intel' | tail -25
cat /work/m27/intel.txt; grep -qx rete=re /work/m27/intel.txt; grep -qx audio=ioaudiohda /work/m27/intel.txt; grep -qx attesa=corretta /work/m27/intel.txt
cp /work/m27/stick/stick.img /work/stabile.img; STABILE=$(leggi /work/stabile.img xkc.bin | impronta)
[ -f /work/terzi/IOAudioHDA.kext/Contents/MacOS/IOAudioHDA ] || { echo "manca IOAudioHDA compilato"; exit 4; }

log "collezione con i kext AMD, stessa rete e stesso audio (KDK e SDK sono quelli appena scaricati)"
mkdir -p /work/kca; ln -sfn ../kci/kdk /work/kca/kdk; ln -sfn ../kci/sdk /work/kca/sdk
K=com.apple.kext
alpine -e HML_AMD_RADICI="$K.AMD9500Controller $K.AMDRadeonX4000 $K.AMDRadeonX4000HWServices $K.AMDFramebuffer $K.AMDRadeonX4000HWLibs" \
	-e HML_HWLIBS=AMDRadeonX4000HWLibs -e HML_AMD_ENTITLEMENT=1 -e HML_RETE=re -e HML_IOAUDIOHDA_KEXT=/work/terzi/IOAudioHDA.kext \
	-v /work:/work -v /work/hml:/hml:ro -v "$QUI/tools/ricerca-amd:/ricerca-amd:ro" -v "$QUI/tools/ricerca-igpu:/ricerca:ro" alpine:3.25 \
	sh -c 'apk add -q --no-cache bash >/dev/null && exec bash /ricerca-amd/chiavetta-amd.sh' | tail -30
# la stessa correzione dei blocchi di 10 secondi della collezione stabile
alpine -v /work:/work -v /work/hml:/hml:ro alpine:3.25 sh -c 'apk add -q --no-cache python3 mtools >/dev/null && python3 -I /hml/attesa_grafica.py immagine metti /work/m27/stick/stick.img'
leggi /work/m27/stick/stick.img xkc.bin > /work/xkc-amd.bin
# il resto del caricatore deve essere uguale: si cambia solo la collezione
for f in xkernel xcp.bin xcp2.bin xcp3.bin xmark.bin xargs.txt; do
	[ "$(leggi /work/stabile.img $f | impronta)" = "$(leggi /work/m27/stick/stick.img $f | impronta)" ] || { echo "$f diverso fra stabile e prova"; exit 5; }; done
[ "$(mcopy -n -i /work/stabile.img ::/EFI/BOOT/BOOTX64.EFI - | impronta)" = "$(mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI - | impronta)" ] || { echo "caricatori diversi"; exit 5; }
# nella mappa «bundle id, indirizzo, grandezza» devono esserci i kext AMD, la rete e l'audio
for k in $K.AMD9500Controller $K.AMDRadeonX4000 $K.AMDRadeonX4000HWLibs com.chris1111.IOAudioHDA com.apple.iokit.IONetworkingFamily net.summyt.anathema.re; do
	grep -q "^$k " /work/mappa-amd.txt || { echo "nella collezione di prova manca $k"; exit 5; }; done
leggi /work/stabile.img xkc.bin > /work/stabile.bin; grep -aq net.summyt.anathema.re /work/stabile.bin && grep -aq com.chris1111.IOAudioHDA /work/stabile.bin || { echo "rete o audio mancano nella collezione stabile"; exit 5; }
! grep -aqE 'AMDRadeonX4000|AMD9500Controller' /work/stabile.bin || { echo "kext AMD nella collezione stabile"; exit 5; }; rm -f /work/stabile.bin
cp /work/stabile.img /work/m27/stick/stick.img; echo "stabile ${STABILE:0:16}, prova $(impronta < /work/xkc-amd.bin | cut -c1-16), $(stat -c %s /work/xkc-amd.bin) byte"

rm -rf /work/polaris/radice/usr/local /work/polaris/radice/Library      # il programma di prova e il suo servizio restano fuori
rm -rf /work/kci/kdk /work/polaris/anathema/target /work/polaris/aot-target; df -h /work | tail -1

log "le nostre aggiunte al sistema (rx570), con i controlli di «nel-disco»"
R=/work/hml/nel-disco/rx570/radice; mkdir -p "$R/usr/local/hackmate/rx570" "$R/Library/LaunchDaemons"
cp "$B85/radice/usr/local/hackmate/prova-rx570.sh" "$QUI/tools/ricerca-amd/salva-registri/salva-registri.sh" "$R/usr/local/hackmate/"
cp "$QUI/tools/ricerca-amd/salva-registri/org.hackmate.salva-registri.plist" "$R/Library/LaunchDaemons/"
cp /work/xkc-amd.bin "$R/usr/local/hackmate/rx570/"; impronta < /work/xkc-amd.bin > "$R/usr/local/hackmate/rx570/xkc-amd.sha256"

log "disco"
I=/work/rx570-b85.img; rm -f $I
n=$(alpine -v /work:/work alpine:3.25 sh -c 'apk add -q --no-cache qemu-img >/dev/null && qemu-img info /work/m27/deb/pipe273.target.qcow2' | sed -n 's/.*virtual size.*(\([0-9]*\) bytes).*/\1/p')
truncate -s "$(( (n + 1048575) / 1048576 * 1048576 ))" $I; L=$(losetup --find --show $I); trap 'losetup -d $L 2>/dev/null || true' EXIT
# la password è quella proposta dalla guida (pubblica): è un disco di prova, senza dati di nessuno
sed -n 's/^LOGIN_BASE = "\(.*\)"$/\1/p' "$BASE/rootfs-overlay/usr/local/lib/hackmate-live/hmlanathema.py" | alpine --privileged -v /dev:/dev \
	-e HML_DISCO_INTERO=0 -e HML_ACCESSO=base -e HML_NEL_DISCO=rx570 -v /work:/work -v /work/hml:/hml:ro alpine:3.25 \
	sh -c 'apk add -q --no-cache bash >/dev/null </dev/null && exec bash /hml/costruisci-in-alpine.sh scrivi "$0"' "$L" | tail -12
cat /work/m27/scritto.txt; grep -qx aggiunte=cestino,rx570 /work/m27/scritto.txt; grep -qx accesso=base /work/m27/scritto.txt; grep -qx caricatore=corretto /work/m27/scritto.txt
# le porte USB: qui la scheda madre non è quella, la riga si chiede per nome
python3 -I -c 'import importlib.util as u, sys
s = u.spec_from_file_location("p", sys.argv[1]); p = u.module_from_spec(s); s.loader.exec_module(p)
r, perche = p.riga("B85M-E45 (MS-7817)", "0x8086:0x8c31", set()); print(perche, file=sys.stderr); print(r or sys.exit(1))' /work/hml/usb-porte.py > /work/usbmap.txt
cat /work/usbmap.txt; mcopy -o -i "$L@@20480" /work/usbmap.txt ::/anathema/usbmap.txt; sync

log "pacchetti Polaris nel volume di macOS"
AM=/work/polaris/anathema-media; P=/work/polaris/radice; D=
for k in 1 2 3 4 5; do r=$("$AM" apfs-edit "$L@p$k" 2>&1 || true); if grep -q editable <<<"$r" && grep -q M27 <<<"$r"; then D=$L@p$k; break; fi; done
[ -n "$D" ] || { echo "volume M27 non trovato"; exit 6; }
am() { "$AM" apfs-edit "$D" --volume M27 "$@"; }
ops=(); while IFS= read -r d; do d=${d#"$P"}; [ -z "$d" ] || am stat "$d" >/dev/null 2>&1 || ops+=(mkdir "$d" --mode 755 --owner 0:0); done < <(find $P -type d | sort)
while IFS= read -r f; do m=644; [ ! -x "$f" ] || m=755; ops+=(put "${f#"$P"}" --from "$f" --mode $m --owner 0:0); done < <(find $P -type f | sort)
am "${ops[@]}" | tail -2

log "controlli sul disco finito"
while IFS= read -r f; do am stat "${f#"$P"}" >/dev/null 2>&1 || { echo "manca ${f#"$P"}"; exit 6; }; done < <(find $P -type f)
am get /usr/local/hackmate/rx570/xkc-amd.bin --out /work/riletta.bin >/dev/null; cmp /work/riletta.bin /work/xkc-amd.bin; rm -f /work/riletta.bin
[ "$(leggi "$L@@20480" xkc.bin | impronta)" = "$STABILE" ] || { echo "la collezione nella EFI non è quella stabile"; exit 6; }
mdir -b -i "$L@@20480" ::/anathema > /work/efi.txt; cat /work/efi.txt
! grep -qiE 'xkc-try|xkc-tried|xwatchdog|xreport' /work/efi.txt || { echo "nella EFI c'è già qualcosa della prova"; exit 6; }
libero=$(mdir -i "$L@@20480" ::/ | sed -n 's/^ *\([0-9 ]*\) bytes free$/\1/p' | tr -d ' '); echo "liberi nella EFI: $libero byte"; [ "$libero" -gt $(($(stat -c %s /work/xkc-amd.bin) * 2 + 8388608)) ] || { echo "poco posto nella EFI: $libero byte"; exit 6; }
sync; losetup -d "$L"; trap - EXIT; ls -ls $I; log "fatto: $I"
