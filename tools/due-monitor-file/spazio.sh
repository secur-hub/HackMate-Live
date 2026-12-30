#!/bin/bash
# /work grande quanto si può, e gli attrezzi che servono sulla macchina di GitHub
set -euo pipefail
sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc /opt/hostedtoolcache/CodeQL /usr/share/swift || true
sudo apt-get update -qq
sudo apt-get install -y -qq lvm2 7zip mtools zstd socat >/dev/null
Z=$(command -v 7zz || command -v 7z) || { echo "::error::7-Zip non installato"; exit 1; }
echo "SETTE_ZIP=$Z" >> "$GITHUB_ENV"
GB=$((1024 * 1024 * 1024)); pvs=()
root_free=$(df --output=avail -B1 / | tail -1)
sudo fallocate -l $((root_free - 6 * GB)) /pv-root.img; pvs+=("$(sudo losetup --find --show /pv-root.img)")
if mountpoint -q /mnt; then
	mnt_free=$(df --output=avail -B1 /mnt | tail -1)
	sudo fallocate -l $((mnt_free - 2 * GB)) /mnt/pv-mnt.img; pvs+=("$(sudo losetup --find --show /mnt/pv-mnt.img)")
fi
sudo pvcreate -q "${pvs[@]}"; sudo vgcreate -q lavoro "${pvs[@]}"; sudo lvcreate -q -y -l 100%FREE -n work lavoro
sudo mkfs.ext4 -q -m 0 /dev/lavoro/work; sudo mkdir -p /work; sudo mount /dev/lavoro/work /work; sudo chmod 777 /work
df -h /work | tail -1
