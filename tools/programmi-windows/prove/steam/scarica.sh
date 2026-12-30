#!/bin/bash
# Su un Mac: SteamSetup.exe dal sito di Valve, con la firma controllata.   scarica.sh CARTELLA
# L'indirizzo è quello del pulsante della pagina ufficiale; si accetta solo un nome di Valve, in https e senza cambiare sito.
set -euo pipefail
mkdir -p "$1"; F=$1/SteamSetup.exe
U=$(curl -fsSL --proto '=https' --retry 4 https://store.steampowered.com/about/ | grep -oE 'https://[^"]*/SteamSetup\.exe' | sort -u | head -1)
[[ "$U" =~ ^https://cdn\.[a-z]+\.steamstatic\.com/client/installer/SteamSetup\.exe$ ]] || { echo "::error::indirizzo inatteso: $U"; exit 1; }
curl -fsS --proto '=https' --retry 4 -o "$F" -w '%{url_effective} %{http_code} %{size_download} byte\n' "$U"; shasum -a 256 "$F" | cut -d' ' -f1
command -v osslsigncode > /dev/null || HOMEBREW_NO_AUTO_UPDATE=1 brew install -q osslsigncode > /dev/null 2>&1
osslsigncode verify -CAfile /etc/ssl/cert.pem -TSA-CAfile /etc/ssl/cert.pem -in "$F" > "$1/firma.txt" 2>&1 || true
grep -aE 'message digest|Subject:|Signature verification|verified|Succeeded|Failed|Timestamp' "$1/firma.txt" | cut -c1-200 | sort -u | head -20
A=$(grep -aiE '(current|stored) message digest|(current|calculated) message digest' "$1/firma.txt" | awk '{print toupper($NF)}' | sort -u | wc -l | tr -d ' ')
grep -aq 'Subject:.*Valve Corp' "$1/firma.txt" && [ "$A" = 1 ] || { echo "::error::la firma non è di Valve o il file è cambiato"; exit 1; }
echo "firma di Valve, file intero"
