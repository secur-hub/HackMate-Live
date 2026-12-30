#!/bin/bash
# Monta Wine e i nostri pezzi per le prove di Office, copiando soltanto file: non serve un Mac. Nessun file di Office.
# Il lettore dello schermo (misura.m) lo compila il Mac che lo usa; in macOS 27 non serve.
#   motore.sh CARTELLA RUN_DEL_MOTORE_UNITO      (MOTORE_DA e GH_TOKEN dall'ambiente; crea CARTELLA/motore.tar.gz)
set -euo pipefail
D=$1 UNITO=$2; Q=$(cd "$(dirname "$0")" && pwd); L=$D/lavoro; mkdir -p "$L"; cd "$D"; REPO=$GITHUB_REPOSITORY
gh run download "$MOTORE_DA" -R "$REPO" -n wine-m27 -D m & a=$!
gh run download "$UNITO" -R "$REPO" -n wine-unito -D unito
[ -f unito/monta.sh ] || { mkdir -p u; for t in unito/*.t*gz; do tar xzf "$t" -C u; done; rm -rf unito; mv "$(dirname "$(find u -name monta.sh | head -1)")" unito; }
gh run download "$PROGRAMMI_DA" -R "$REPO" -n programmi-prove; tar xzf prove.tgz
mkdir -p "$L/pezzi/solo-senza-scheda-grafica"; cp "$(find . -name opengl-processore.dylib | head -1)" "$L/pezzi/solo-senza-scheda-grafica/"; cp unito/office.reg "$L/pezzi/"
v() { curl -fsSL --retry 3 -o "$3" "$2"; echo "$1  $3" | shasum -a 256 -c -; }
G=https://dl.winehq.org/wine/wine-gecko/2.47.4/wine-gecko-2.47.4
v e590b7d988a32d6aa4cf1d8aa3aa3d33766fdd4cf4c89c2dcc2095ecb28d066f $G-x86_64.msi "$L/wine-gecko-2.47.4-x86_64.msi"
v 26cecc47706b091908f7f814bddb074c61beb8063318e9efc5a7f789857793d6 $G-x86.msi "$L/wine-gecko-2.47.4-x86.msi"
wait $a; tar xzf m/wine-m27.tar.gz -C "$L"; rm -rf m
cp "$L/run/lib/wine/x86_64-windows/wineboot.exe" "$L/pezzi/wineboot-base.exe"
if [ -n "${PRIMA_DA:-}" ]; then   # i pezzi del motore di prima, per rimetterli uno alla volta
  gh run download "$PRIMA_DA" -R "$REPO" -n wine-unito -D prima; X=lib/wine/x86_64-windows Y=lib/wine/x86_64-unix; mkdir -p "$L/pezzi/prima/"{$X,$Y}
  for f in $X/dnsapi.dll $Y/dnsapi.so $X/schedsvc.dll $Y/winemac.so $Y/win32u.so; do if [ -f "prima/motore/$f" ]; then cp "prima/motore/$f" "$L/pezzi/prima/$f"; else cp "$L/run/$f" "$L/pezzi/prima/$f"; fi; done
fi
[ -z "${WINEBOOT_DA:-}" ] || gh run download "$WINEBOOT_DA" -R "$REPO" -n wineboot-prove -D "$L/pezzi"
echo "motore unito $UNITO:"; (cd unito; find . -maxdepth 1 -type f -exec sha256sum {} +) | tee somme.txt
bash unito/monta.sh "$L/run"
if [ -n "${D2D1_PRIMA_DA:-}" ]; then   # giro finale e quinto giro: si prova il motore com'è; la d2d1 di prima serve solo a confrontare l'aspetto
  gh run download "$D2D1_PRIMA_DA" -R "$REPO" -n wine-unito -D vecchio; [ -d vecchio/motore ] || for t in $(find vecchio -name '*.t*gz'); do tar xzf "$t" -C vecchio; done
  for a in x86_64 i386; do mkdir -p "$L/pezzi/d2d1/$a-windows" "$L/pezzi/d2d1-prima/$a-windows"; cp "$L/run/lib/wine/$a-windows/d2d1.dll" "$L/pezzi/d2d1/$a-windows/"
    cp "$(find vecchio -path "*lib/wine/$a-windows/d2d1.dll" | head -1)" "$L/pezzi/d2d1-prima/$a-windows/"; done; rm -rf vecchio
  echo "d2d1 del motore e di prima:"; (cd "$L/pezzi"; sha256sum d2d1/*/d2d1.dll d2d1-prima/*/d2d1.dll) | tee -a somme.txt
  for a in ${UNITO_SHA:-}; do grep -q "^$a  d2d1/" somme.txt || { echo "::error::il motore non è quello annunciato: manca $a"; exit 1; }; done
fi
gh run download "$GITHUB_RUN_ID" -R "$REPO" -n office-nostre -D nostre; cp nostre/*.exe "$L/"
if [ -d nostre/d2d1 ]; then for a in x86_64 i386; do mkdir -p "$L/pezzi/d2d1-prima/$a-windows"; cp "$L/run/lib/wine/$a-windows/d2d1.dll" "$L/pezzi/d2d1-prima/$a-windows/"; cp nostre/d2d1/$a-windows/d2d1.dll "$L/run/lib/wine/$a-windows/"; done; cp -R nostre/d2d1* "$L/pezzi/"; fi
mkdir "$L/attrezzi"; cp "$Q"/{prova.sh,dopo-office.sh,dubbi.sh,blocco.sh,finale.sh,quinto.sh,conta.pl,riassunto.py} "$L/attrezzi/"; printf %s "$OFFICE_VERSIONE" > "$L/versione"
COPYFILE_DISABLE=1 tar czf motore.tar.gz -C "$L" run pezzi finestre.exe uso.exe pile.exe curve.exe curve32.exe attrezzi versione wine-gecko-2.47.4-x86_64.msi wine-gecko-2.47.4-x86.msi; ls -l motore.tar.gz
if tar tzf motore.tar.gz | grep -iE 'winword|excel|powerpnt|stream\.x64|lsteamclient'; then echo "::error::file da non caricare"; exit 1; fi
# Su Linux due nomi diversi solo per le maiuscole convivono, sul Mac no: uno coprirebbe l'altro
if tar tzf motore.tar.gz | tr '[:upper:]' '[:lower:]' | sort | uniq -d | grep .; then echo "::error::nomi doppi"; exit 1; fi
