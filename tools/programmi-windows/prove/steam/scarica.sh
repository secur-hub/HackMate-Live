#!/bin/bash
# Su un Mac: SteamSetup.exe dal sito di Valve, con la firma controllata.   scarica.sh CARTELLA
# L'indirizzo è quello del pulsante della pagina ufficiale; si accetta solo un nome di Valve, in https e senza cambiare sito.
set -euo pipefail
mkdir -p "$1"; F=$1/SteamSetup.exe
U=$(curl -fsSL --proto '=https' --retry 4 https://store.steampowered.com/about/ | grep -oE 'https://[^"]*/SteamSetup\.exe' | sort -u | head -1)
[[ "$U" =~ ^https://cdn\.[a-z]+\.steamstatic\.com/client/installer/SteamSetup\.exe$ ]] || { echo "::error::indirizzo inatteso: $U"; exit 1; }
curl -fsS --proto '=https' --retry 4 -o "$F" -w '%{url_effective} %{http_code} %{size_download} byte\n' "$U"; shasum -a 256 "$F" | cut -d' ' -f1
python3 -m venv "$1/py"; "$1/py/bin/pip" install -q asn1crypto certifi 2>&1 | grep -v notice || true
PYTHONIOENCODING=utf-8 "$1/py/bin/python" -I "$(dirname "$0")/firma.py" "$F" 'Valve Corp.' "$("$1/py/bin/python" -c 'import certifi; print(certifi.where())')"
