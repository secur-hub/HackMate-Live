#!/bin/bash
# Su Linux, dalla radice del deposito: l'archivio del sorgente corrispondente di «Programmi Windows» (LGPL-2.1 e GPL-3.0).
#   sorgente.sh VERSIONE MOTORE USCITA      (MOTORE: l'artifact wine-unito usato per l'app, già scaricato e controllato)
# Dentro: Wine 11.23 originale, tutte le correzioni nell'ordine in cui sono applicate, gli script che costruiscono motore e
# app (questo commit), i pezzi degli altri rami presi dai commit fissati in tools/wine-unito/prendi.sh, Arrack e DXMT ai
# commit usati, FreeType e l'intestazione inotify usate per compilare. Ogni file esterno ha la sua impronta fissata.
set -euo pipefail
V=$1; M=$(cd "$2" && pwd); mkdir -p "$3"; U=$(cd "$3" && pwd); R=$(git rev-parse --show-toplevel); C=$(git rev-parse HEAD)
N="Programmi-Windows-$V-sorgente"; T=$(mktemp -d); D="$T/$N"; mkdir -p "$D"/{hackmate,motore,esterni}
prendi() { curl -fsSL --retry 4 -o "$3" "$2"; echo "$1  $3" | sha256sum -c -; }

echo "== il nostro codice, al commit $C"
P=(tools/programmi-windows tools/wine-unito tools/arrack tools/arrack-velocita tools/wine-aggiorna tools/pubblica-wine
   .github/workflows/pubblica-wine.yml .github/workflows/prova-wine-unito.yml .github/workflows/prova-arrack.yml .github/workflows/prova-programmi-windows.yml)
git -C "$R" archive "$C" "${P[@]}" | tar x -C "$D/hackmate"
printf 'https://github.com/secur-hub/HackMate-Live\ncommit %s\n' "$C" > "$D/hackmate/COMMIT.txt"
cp "$R/tools/pubblica-wine/LEGGIMI.txt" "$D/LEGGIMI.txt"

echo "== pezzi degli altri rami (correzioni per Office, finestre, disegno, Direct2D), dai commit fissati"
(cd "$R" && bash tools/wine-unito/prendi.sh "$D/hackmate/altri") > /dev/null

echo "== le correzioni così come sono state applicate al motore dell'app"
cp -R "$M/patches" "$M/licenze" "$D/motore/"; cp "$M"/{PATCH.txt,SHA256.txt,LEGGIMI.txt,office.reg,CARATTERI.txt,monta.sh,office.sh} "$D/motore/"
n=$(ls "$D/motore/patches" | wc -l); echo "$n correzioni"; [ "$n" -gt 50 ]
echo "== sorgenti esterni, con le impronte fissate"
cd "$D/esterni"
prendi b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f https://dl.winehq.org/wine/source/11.x/wine-11.23.tar.xz wine-11.23.tar.xz
prendi 0550350666d427c74daeb85d5ac7bb353acba5f76956395995311a9c6f063289 https://download.savannah.gnu.org/releases/freetype/freetype-2.13.3.tar.xz freetype-2.13.3.tar.xz
curl -fsSL --retry 4 -o inotify.h https://raw.githubusercontent.com/libinotify-kqueue/libinotify-kqueue/0de168e0a9363f6f261e59f93b9f976b57d4fab6/sys/inotify.h
# Arrack (GPL-3.0; winbridge.dylib, sincronizzazione veloce, correzioni a Wine e a DXMT), al commit usato
for _ in 1 2 3 4; do rm -rf "$T/arrack"; git clone -q https://github.com/idiazraz/arrack "$T/arrack" && break; sleep 20; done
git -C "$T/arrack" archive --prefix=arrack-cdfc9b1/ cdfc9b1391cc8dca514ab351e070598ca645680a | xz -9 > arrack-cdfc9b1.tar.xz
# DXMT 0.81 (LGPL-2.1), con il sottomodulo delle intestazioni; la correzione di Arrack è in arrack-cdfc9b1/patches
git init -q "$T/dxmt"; git -C "$T/dxmt" remote add origin https://github.com/3Shain/dxmt
for _ in 1 2 3 4; do git -C "$T/dxmt" fetch -q --depth 1 origin ca4f7fb1865e8b5bf4e09026ed1763898b2e6709 && break; sleep 20; done
git -C "$T/dxmt" checkout -q FETCH_HEAD; git -C "$T/dxmt" submodule update -q --init --depth 1 include/native/directx
tar --exclude=.git -C "$T" --transform 's#^dxmt#dxmt-0.81#' -cJf dxmt-0.81.tar.xz dxmt
# i pezzi di Arrack applicati al motore sono gli stessi dell'archivio di Arrack
mkdir -p "$T/arrack-sorgente"; tar xJf arrack-cdfc9b1.tar.xz -C "$T/arrack-sorgente"
# ogni correzione applicata al motore deve stare, identica, in un file del sorgente (qui, negli altri rami o in Arrack)
for p in "$D"/motore/patches/*.patch; do
    b=$(basename "$p" | sed 's/^[0-9][0-9]-//'); trovata=no
    while read -r f; do cmp -s "$p" "$f" && { trovata=si; break; }; done < <(find "$D/hackmate" "$T/arrack-sorgente" -name "$b")
    [ $trovata = si ] || { echo "::error::$b non sta identica nel sorgente"; exit 1; }
done; echo "tutte le correzioni del motore stanno nel sorgente"
cp "$R/tools/pubblica-wine/SORGENTI-ESTERNI.txt" "$D/esterni/LEGGIMI.txt"

echo "== controlli"
# niente programmi di Microsoft o di Apple: solo testo, sorgenti e archivi di sorgenti
if find "$D" -type f \( -iname '*.exe' -o -iname '*.dll' -o -iname '*.msi' -o -iname '*.cab' -o -iname '*.msu' -o -iname '*.dylib' -o -iname '*.so' -o -iname '*.kext' -o -iname '*.ttf' -o -iname '*.otf' -o -iname '*.dmg' -o -iname '*.pkg' \) | grep .; then echo "::error::file binari nel sorgente"; exit 1; fi
cd "$D"; find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS; cd "$T"
tar --owner=0 --group=0 --sort=name -cf - "$N" | xz -T0 -9 > "$U/$N.tar.xz"; ls -l "$U/$N.tar.xz"
du -sh "$D" "$D"/*
