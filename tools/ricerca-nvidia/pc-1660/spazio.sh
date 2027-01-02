#!/bin/bash
# Una cartella /work grande su un runner di GitHub (i due dischi uniti), e i programmi che servono ai workflow della prova.
set -euo pipefail
sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc /opt/hostedtoolcache/CodeQL /usr/local/share/boost /usr/local/.ghcup /usr/share/swift || true
sudo apt-get update -qq; sudo apt-get install -y -qq lvm2 mtools dosfstools gdisk p7zip-full "$@" >/dev/null
GB=$((1024 * 1024 * 1024)); pvs=()
sudo fallocate -l $(($(df --output=avail -B1 / | tail -1) - 6 * GB)) /pv-root.img; pvs+=("$(sudo losetup --find --show /pv-root.img)")
if mountpoint -q /mnt; then sudo fallocate -l $(($(df --output=avail -B1 /mnt | tail -1) - 2 * GB)) /mnt/pv-mnt.img; pvs+=("$(sudo losetup --find --show /mnt/pv-mnt.img)"); fi
sudo pvcreate -q "${pvs[@]}"; sudo vgcreate -q lavoro "${pvs[@]}"; sudo lvcreate -q -y -l 100%FREE -n work lavoro
sudo mkfs.ext4 -q -m 0 /dev/lavoro/work; sudo mkdir -p /work; sudo mount /dev/lavoro/work /work; sudo chmod 777 /work; df -h /work
bash "$(dirname "$0")/alpine-tenace.sh"
