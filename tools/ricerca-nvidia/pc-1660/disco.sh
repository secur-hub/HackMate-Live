#!/bin/bash
# Il disco della prova (USB, o un SSD che poi va dentro il PC): macOS 27 della copia personale con la sua collezione stabile e le
# correzioni della 1.13. Niente NVIDIA qui dentro.
#   disco.sh IMMAGINE      come root su Ubuntu, dalla radice del repository; /work/m27 è la copia aperta
# Non scarica niente da Apple. La password di macOS è quella proposta dalla guida (pubblica): è un disco di prova.
# Tutti i processori, come propone la 1.13; ed è anche come NVClean è partito sulle schede vere: con cpus=1 non è mai stato provato.
# Il caricatore è quello con le nostre correzioni (porte USB ricordate), compilato qui: la copia ha quello di Anathema.
# In /work restano stabile.bin (la collezione stabile) e gpt.txt (il codice del disco), per manifesto.py.
set -euo pipefail
I=$1; H=$PWD/rootfs-overlay/usr/local/lib/hackmate-live; export MTOOLS_SKIP_CHECK=1
alpine() { docker run --rm -i -e ANATHEMA_REV "$@"; }
# anathema-media serve a «scrivi» per la password, il Cestino e la lingua: nella copia non c'è, si compila dai sorgenti
if [ ! -x /work/metal/anathema-media ]; then
	mkdir -p /work/metal
	for t in 1 2 3; do alpine -v /work/metal:/uscita -v "$PWD/tools/ricerca-nvidia/pc-1660/banco:/b:ro" -v "$H/anathema:/hml:ro" alpine:3.25 sh /b/attrezzi.sh </dev/null | tail -4 && break; echo "attrezzi: tentativo $t non riuscito"; sleep $((t * 30)); done; fi
[ -x /work/metal/anathema-media ] && [ -s /work/metal/BOOTX64.EFI ] || { echo "manca anathema-media o il caricatore"; exit 2; }
# il caricatore nella copia prima di scrivere, con il segno che costruisci-in-alpine.sh si aspetta (caricatore_segna)
mcopy -o -i /work/m27/stick/stick.img /work/metal/BOOTX64.EFI ::/EFI/BOOT/BOOTX64.EFI
alpine -v /work:/work -v "$H/anathema:/hml:ro" alpine:3.25 sh -c 'apk add -q --no-cache bash >/dev/null </dev/null && exec bash -s /hml/costruisci-in-alpine.sh' <<-'FINE'
	set -euo pipefail; f=$1; pezzi=$(sed -n '/^patch_nomi() /,/^}/p; /^caricatore_correzioni() /,/^}/p' "$f"); [ -n "$pezzi" ]
	bash -euo pipefail -c "$pezzi"$'\n{ caricatore_correzioni; patch_nomi caricatore; } >/work/m27/caricatore' "$f"; cat /work/m27/caricatore
FINE
n=$(alpine -v /work:/work alpine:3.25 sh -c 'apk add -q --no-cache qemu-img >/dev/null && qemu-img info /work/m27/deb/pipe273.target.qcow2' | sed -n 's/.*virtual size.*(\([0-9]*\) bytes).*/\1/p')
rm -f "$I"; truncate -s "$(((n + 1048575) / 1048576 * 1048576))" "$I"; L=$(losetup --find --show "$I"); trap 'losetup -d $L 2>/dev/null || true' EXIT
sed -n 's/^LOGIN_BASE = "\(.*\)"$/\1/p' "$H/hmlanathema.py" | alpine --privileged -v /dev:/dev -e HML_DISCO_INTERO=0 -e HML_CPUS=tutti -e HML_ACCESSO=base \
	-v /work:/work -v "$H/anathema:/hml:ro" alpine:3.25 sh -c 'apk add -q --no-cache bash >/dev/null </dev/null && exec bash /hml/costruisci-in-alpine.sh scrivi "$0"' "$L" | tail -12
grep -vE 'disco=' /work/m27/scritto.txt; for r in accesso=base installato=1 attesa=corretta processori=tutti caricatore=corretto; do grep -qx $r /work/m27/scritto.txt || { echo "nel disco manca $r"; exit 6; }; done
# le porte USB: la scheda madre del PC della prova non è questa macchina, la riga si chiede per nome
python3 -I -c 'import importlib.util as u, sys
s = u.spec_from_file_location("p", sys.argv[1]); p = u.module_from_spec(s); s.loader.exec_module(p)
r, perche = p.riga("B85M-E45 (MS-7817)", "0x8086:0x8c31", set()); print(perche, file=sys.stderr); print(r or sys.exit(1))' "$H/anathema/usb-porte.py" >/work/usbmap.txt
mcopy -o -i "$L@@20480" /work/usbmap.txt ::/anathema/usbmap.txt
[ "$(mcopy -n -i "$L@@20480" ::/EFI/BOOT/BOOTX64.EFI - | sha256sum)" = "$(sha256sum </work/metal/BOOTX64.EFI)" ] || { echo "caricatore riletto diverso"; exit 6; }
# un codice nuovo per questo disco: la live riconosce solo lui, anche dentro il PC accanto a Windows e all'altro macOS
sgdisk -U R "$L" >/dev/null; sync; blkid -p -s PTUUID -o value "$L" >/work/gpt.txt; grep -qE '^[0-9a-f-]{36}$' /work/gpt.txt
# quello che hmlnvidia.py pretende dal disco: due partizioni sole, e niente di una prova già dentro
[ "$(sgdisk -p "$L" | grep -cE '^ +[0-9]+ ')" = 2 ] || { sgdisk -p "$L"; echo "il disco non ha due partizioni: la live lo rifiuterebbe"; exit 6; }
mdir -b -i "$L@@20480" ::/anathema >/work/efi.txt; ! grep -qiE 'try|tried|xreport|xwatchdog' /work/efi.txt || { cat /work/efi.txt; exit 6; }
mcopy -n -o -i "$L@@20480" ::/anathema/xkc.bin /work/stabile.bin; mcopy -n -o -i "$L@@20480" ::/anathema/xargs.txt /work/xargs.txt
grep -qi "boot-uuid=$(head -n1 /work/m27/target_uuid | tr -d '[:space:]')" /work/xargs.txt || { echo "boot-uuid diverso da quello della copia"; exit 6; }
sync; losetup -d "$L"; trap - EXIT; ls -ls "$I"
