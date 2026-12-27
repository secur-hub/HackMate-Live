#!/bin/sh
# Prova pratica del modo «solo EFI» su una partizione FAT32 vera (immagine + loop device), con HackMate vero.
#
# Uso (da root): tools/solo-efi/prova-loop.sh <cartella di HackMate> [cartella risultati]
#   <cartella di HackMate>: un clone di github.com/hackmatelabs/hackmate (serve src/).
#
# 1. crea un'immagine FAT32 da 256 MB e ci mette una «EFI vecchia» finta (con un numero di serie);
# 2. fa preparare a HackMate la sola EFI e la scrive con hmlsoloefi (prova-loop.py);
# 3. controlla in sola lettura la EFI scritta e verifica che il dispositivo non cambi;
# 4. elenca il contenuto finale dell'immagine.
# Se il kernel non ha il modulo vfat (succede in alcuni contenitori), mount e umount passano per fusefat.
set -eu
HM=$(cd "${1:?cartella di HackMate}" && pwd)
OUT=$(mkdir -p "${2:-./risultati-solo-efi}" && cd "${2:-./risultati-solo-efi}" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d)
IMG="$WORK/chiavetta.img"
trap 'umount "$WORK/m" 2>/dev/null || fusermount -u "$WORK/m" 2>/dev/null || true; [ -n "${LO:-}" ] && losetup -d "$LO"; rm -rf "$WORK"' EXIT

mkdir -p "$WORK/bin" "$WORK/m" "$WORK/run"
if ! grep -qw vfat /proc/filesystems && ! modprobe vfat 2>/dev/null; then
	command -v fusefat >/dev/null || { echo "serve il modulo vfat oppure fusefat"; exit 1; }
	# mount -t vfat -o OPZIONI DISPOSITIVO CARTELLA  ->  fusefat -o ro|rw+ DISPOSITIVO CARTELLA
	cat >"$WORK/bin/mount" <<'EOF'
#!/bin/sh
[ "$1" = "-t" ] && [ "$2" = "vfat" ] || exec /usr/bin/mount "$@"
case "$4" in ro,*|ro) mode=ro ;; *) mode=rw+ ;; esac
exec fusefat -o "$mode" "$5" "$6" >/dev/null
EOF
	cat >"$WORK/bin/umount" <<'EOF'
#!/bin/sh
fusermount -u "$1" 2>/dev/null || exec /usr/bin/umount "$@"
EOF
	chmod +x "$WORK/bin/mount" "$WORK/bin/umount"
	echo "kernel senza vfat: uso fusefat"
fi
export PATH="$WORK/bin:$PATH"

truncate -s 256M "$IMG"
mkfs.vfat -F 32 -n PROVAEFI "$IMG" >/dev/null
LO=$(losetup -f --show "$IMG")
echo "immagine FAT32 su $LO"

# La «EFI vecchia» di chi ha già un hackintosh: stesso modello di Mac, un suo numero di serie.
mount -t vfat -o rw,utf8 "$LO" "$WORK/m"
mkdir -p "$WORK/m/EFI/BOOT" "$WORK/m/EFI/OC/Kexts/Lilu.kext/Contents" "$WORK/m/Documenti"
printf 'MZ vecchio BOOTx64\n' >"$WORK/m/EFI/BOOT/BOOTx64.efi"
printf 'MZ vecchio OpenCore\n' >"$WORK/m/EFI/OC/OpenCore.efi"
printf '<plist><dict/></plist>\n' >"$WORK/m/EFI/OC/Kexts/Lilu.kext/Contents/Info.plist"
printf 'file personale\n' >"$WORK/m/Documenti/appunti.txt"
python3 - "$WORK/m/EFI/OC/config.plist" <<'EOF'
import plistlib, sys
cfg = {"Kernel": {"Add": []}, "PlatformInfo": {"Generic": {
    "SystemProductName": "MacBookPro15,2", "SystemSerialNumber": "C02PROVA0001", "MLB": "C02PROVA0001MLB00",
    "SystemUUID": "11111111-2222-3333-4444-555555555555", "ROM": bytes.fromhex("112233445566")}}}
open(sys.argv[1], "wb").write(plistlib.dumps(cfg))
EOF
umount "$WORK/m"
sha256sum "$LO" | cut -d' ' -f1 >"$OUT/sha256-prima.txt"

rc=0
HML_RUN="$WORK/run" HML_GUIDE_LOG="$OUT/guide.log" HML_HACKMATE_DIR="$HM" \
	python3 "$HERE/prova-loop.py" "$LO" "$OUT" || rc=$?

echo "--- contenuto finale della chiavetta ---"
mount -t vfat -o ro,utf8 "$LO" "$WORK/m"
(cd "$WORK/m" && find . -maxdepth 3 | sort) | tee "$OUT/contenuto.txt"
cat "$WORK/m/HackMate-Live-solo-EFI.txt" 2>/dev/null | tee "$OUT/nota.txt" || true
umount "$WORK/m"
exit "$rc"
