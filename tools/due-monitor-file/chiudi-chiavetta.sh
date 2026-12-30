#!/bin/bash
# Smonta la chiavetta aperta da apri-chiavetta.sh e cancella la sua immagine
set -euo pipefail
sudo umount /work/ch; sudo losetup -d "$(cat /work/loop)"; sudo rm -f /work/arc/hackmate-live-macos27.img /work/loop
