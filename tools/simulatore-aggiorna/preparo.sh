#!/bin/bash
# I passi comuni delle prove di «Aggiorna Anathema» (prova-aggiorna.yml). Vuole TMPDIR libero, GH_TOKEN e HML_CHIAVE.
#   preparo.sh spazio                         /work, grande quanto si può
#   preparo.sh strumenti                      anathema-media in /work/strumenti
#   preparo.sh copia RUN REV CARTELLA_SCRIPT  la copia personale cifrata, aperta in /work/m27
#   preparo.sh chiavetta RUN                  macOS 27 e i pezzi Metal di una chiavetta completa, in /work/m27 e /work/metal
#   preparo.sh intel REV CARTELLA_SCRIPT      come la guida: i driver Intel con Metal, già pronti nella chiavetta
#   preparo.sh chiudi USCITA CARTELLA         una cartella cifrata con la stessa chiave; preparo.sh riapri FILE CARTELLA
set -euo pipefail
STRUMENTI_DA=52400827431 NUOVA=070cf06ac279470e83da11e4fde85b65909a51d5
prendi() { for _ in 1 2 3; do gh run download "$1" -R "$GITHUB_REPOSITORY" -n "$2" -D "$3" && return 0; rm -rf "$3"; sleep 20; done; echo "::error::$2 della run $1 non si scarica"; return 1; }
case $1 in
spazio)
	[ "${#HML_CHIAVE}" -ge 12 ] || { echo "::error::Manca il segreto CHIAVE_PERSONALE."; exit 1; }
	sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc /opt/hostedtoolcache/CodeQL /usr/local/share/boost /usr/local/.ghcup /usr/share/swift || true
	sudo apt-get update -qq; sudo apt-get install -y -qq lvm2 mtools gdisk socat qemu-utils zstd >/dev/null
	GB=$((1024 * 1024 * 1024)); pvs=(); libero=$(df --output=avail -B1 / | tail -1)
	sudo fallocate -l $((libero - 8 * GB)) /pv-root.img; pvs+=("$(sudo losetup --find --show /pv-root.img)")
	if mountpoint -q /mnt; then libero=$(df --output=avail -B1 /mnt | tail -1)
		sudo fallocate -l $((libero - 2 * GB)) /mnt/pv-mnt.img; pvs+=("$(sudo losetup --find --show /mnt/pv-mnt.img)"); fi
	sudo pvcreate -q "${pvs[@]}"; sudo vgcreate -q lavoro "${pvs[@]}"; sudo lvcreate -q -y -l 100%FREE -n work lavoro
	sudo mkfs.ext4 -q -m 0 /dev/lavoro/work; sudo mkdir -p /work; sudo mount /dev/lavoro/work /work; sudo chmod 777 /work; df -h /work ;;
strumenti)
	prendi "$STRUMENTI_DA" "anathema-strumenti-$NUOVA" /work/strumenti; chmod +x /work/strumenti/bin/anathema-media ;;
copia)
	prendi "$2" PERSONALE-cifrato-anathema-risultato-finale /work/copia; f=$(ls /work/copia/*.aes)
	[[ $f == *"anathema-risultato-${3:0:7}."* ]] || { echo "::error::La copia non è di ${3:0:7}"; exit 1; }
	sudo --preserve-env=HML_CHIAVE docker run --rm -e HML_CHIAVE -e ANATHEMA_REV="$3" -v /work:/work -v "$4:/hml:ro" alpine:3.25 \
		sh -c 'apk add -q --no-cache bash >/dev/null && exec bash /hml/costruisci-in-alpine.sh importa risultato "$0"' "$f" | tail -3
	rm -rf /work/copia; df -h /work | tail -1 ;;
chiavetta)
	sudo apt-get install -y -qq p7zip-full >/dev/null
	prendi "$2" PERSONALE-cifrato-chiavetta-completa /work/arc
	LC_ALL=C.UTF-8 7z x -y -p"$HML_CHIAVE" -o/work/img /work/arc/hackmate-live-macos27.7z hackmate-live-macos27.img >/dev/null; rm -rf /work/arc
	L=$(sudo losetup -r -P --find --show /work/img/hackmate-live-macos27.img); sudo udevadm settle || true
	for p in "$L"p*; do [ "$(sudo blkid -o value -s LABEL "$p")" != HML-MACOS27 ] || P=$p; done
	sudo mkdir -p /mnt/m27; sudo mount -o ro,noload "$P" /mnt/m27; sudo cp -a /mnt/m27/alpine/work/m27 /mnt/m27/alpine/work/metal /work/
	sudo umount /mnt/m27; sudo losetup -d "$L"; sudo rm -rf /work/img; ls /work/m27/corredo; df -h /work | tail -1 ;;
intel)
	sudo docker run --rm -v /work:/work -v "$3:/hml:ro" -e ANATHEMA_REV="$2" -e HML_MODELLO=cfl -e HML_IGPU= -e HML_HDMI=no -e HML_MEMORIA= -e HML_RETE=0 \
		-e HML_AUDIO= -e HML_METAL=1 alpine:3.25 sh -c 'apk add -q --no-cache bash zstd mtools python3 >/dev/null && exec bash /hml/costruisci-in-alpine.sh intel' > /work/intel.txt 2>&1 || { tail -40 /work/intel.txt; exit 1; }
	tail -3 /work/intel.txt; cat /work/m27/intel.txt ;;
chiudi) sudo tar -C "$3" -c . | zstd -q -3 -T0 | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -pass env:HML_CHIAVE -out "$2" ;;
riapri) mkdir -p "$3"; openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:HML_CHIAVE -in "$2" | zstd -dq | tar -x -C "$3" ;;
esac
