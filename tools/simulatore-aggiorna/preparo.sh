#!/bin/bash
# I passi comuni delle prove di «Aggiorna Anathema» (prova-aggiorna.yml). Vuole TMPDIR libero, GH_TOKEN e HML_CHIAVE.
#   preparo.sh spazio                         /work, grande quanto si può
#   preparo.sh strumenti                      anathema-media in /work/strumenti
#   preparo.sh copia RUN REV CARTELLA_SCRIPT  la copia personale cifrata, aperta in /work/m27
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
chiudi) sudo tar -C "$3" -c . | zstd -q -3 -T0 | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -pass env:HML_CHIAVE -out "$2" ;;
riapri) mkdir -p "$3"; openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:HML_CHIAVE -in "$2" | zstd -dq | tar -x -C "$3" ;;
esac
