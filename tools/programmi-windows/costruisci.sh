#!/bin/bash
# Su un Mac: monta il motore e costruisce «Programmi Windows.app» e la sua immagine .dmg.
#   costruisci.sh UNITO STRUMENTO.exe VERSIONE USCITA      (UNITO: l'artifact wine-unito; STRUMENTO: fatto da prove/compila.sh)
# Si scaricano solo pezzi liberi con l'impronta scritta qui: Wine per Mac di Gcenx (porta già Mono e Gecko) e Arrack.
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); N=$(cd "$1" && pwd); S=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); V=$3; mkdir -p "$4"; U=$(cd "$4" && pwd); L=$(mktemp -d); cd "$L"
prendi() { curl -fsSL --retry 4 -o "$3" "$2"; echo "$1  $3" | shasum -a 256 -c -; }
prendi 65b8b5c9a3efce2c9048e3f1210d2e16800266fd641b4ed608a74332fad23a40 https://github.com/Gcenx/macOS_Wine_builds/releases/download/11.23/wine-devel-11.23-macos-x64.tar.xz wine.tar.xz & a=$!
for _ in 1 2 3 4; do rm -rf arrack; git clone -q https://github.com/idiazraz/arrack && break; sleep 20; done; git -C arrack checkout -q cdfc9b1391cc8dca514ab351e070598ca645680a
wait $a

echo "== motore"; mkdir w; tar xf wine.tar.xz -C w
A="$L/Programmi Windows.app/Contents"; M="$A/Resources/motore"; mkdir -p "$A/"{MacOS,Frameworks,Resources/Licenze}; mv "w/Wine Devel.app/Contents/Resources/wine" "$M"
bash "$N/monta.sh" "$M"; (cd "$N" && shasum -a 256 -c SHA256.txt > /dev/null)
while read -r x f; do echo "$x  $M/${f#motore/}"; done < "$N/SHA256.txt" | shasum -a 256 -c - > /dev/null; echo "i pezzi del motore unito sono al loro posto"
# quello che serve solo a compilare
rm -rf "$M/include" "$M/share/man"; find "$M/lib" -name '*.a' -delete
[ -d "$M/share/wine/mono/wine-mono-11.3.0" ] && [ -d "$M/share/wine/gecko/wine-gecko-2.47.4-x86_64" ] && [ -d "$M/share/wine/gecko/wine-gecko-2.47.4-x86" ]
C="clang -arch x86_64 -mmacosx-version-min=15.0 -O2 -Wall"; R=arrack/src
$C -dynamiclib -framework Cocoa -framework Metal -framework QuartzCore -framework CoreAudio -framework AudioToolbox -install_name @rpath/winbridge.dylib -o "$M/lib/winbridge.dylib" $R/winbridge.m $R/fps.m $R/keys.m $R/cpus.c $R/audio.c
codesign -s - -f "$M/lib/winbridge.dylib"
# la versione cambia solo se cambia qualcosa che gli ambienti devono sapere
echo "wine-11.23 unito-$(cat "$N/SHA256.txt" "$N/office.reg" "$R"/*.m "$R"/*.c | shasum -a 256 | cut -c1-10) mono-11.3.0 gecko-2.47.4" | tee "$M/versione.txt"

echo "== app"; P="$Q/app"
swiftc -O -swift-version 5 -target x86_64-apple-macos15.0 -emit-library -module-name Programmi -o "$A/Frameworks/libProgrammi.dylib" -Xlinker -install_name -Xlinker @rpath/libProgrammi.dylib -framework AppKit "$P"/{Nucleo,Riconosci,Motore,Componenti,Avviatori,Attivita,Avviatore,Finestra,Script}.swift
$C -o "$A/MacOS/Programmi Windows" "$P/main.c" -L"$A/Frameworks" -lProgrammi -Wl,-rpath,@executable_path/../Frameworks
$C -fobjc-arc -framework AppKit -o "$A/Resources/avvia" "$P/avvia.m"
swiftc -o disegna "$P/icona.swift"; ./disegna "$A/Resources/icona.icns"; ./disegna --generica "$A/Resources/generica.icns"
sed "s/@VERSIONE@/$V/" "$P/Info.plist" > "$A/Info.plist"; plutil -lint "$A/Info.plist"; cp "$S" "$A/Resources/strumento.exe"; cp "$N/office.reg" "$Q/LEGGIMI.txt" "$A/Resources/"
# i componenti di Microsoft: solo il catalogo (indirizzi e impronte) e gli script, che li scaricano da Microsoft sul Mac dell'utente dopo il suo «Accetto»
mkdir "$A/Resources/componenti"; cp "$Q/componenti/"{catalogo.json,piano.js,installa-componente.sh,elenco-componenti.sh} "$A/Resources/componenti/"; chmod +x "$A/Resources/componenti/"*.sh
python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$A/Resources/componenti/catalogo.json"
Z="$A/Resources/Licenze"; cp "$N"/licenze/* "$N/CARATTERI.txt" "$Z/"; cp "$N/PATCH.txt" "$Z/correzioni-di-Wine.txt"; mkdir "$Z/correzioni"; cp "$N"/patches/* "$Z/correzioni/"
# ogni correzione del motore deve stare nelle licenze, con la sua provenienza
echo "correzioni di Wine nelle licenze: $(ls "$Z/correzioni" | wc -l | tr -d ' '), righe nell'elenco: $(wc -l < "$Z/correzioni-di-Wine.txt" | tr -d ' ')"
for f in 58-d2d1-shader-condivisi 59-d2d1-curve-coincidenti 60-d2d1-shader-piccoli finally-una-volta; do find "$Z/correzioni" -name "*-$f.patch" | grep . || { echo "::error::manca $f"; exit 1; }; grep -q "$f" "$Z/correzioni-di-Wine.txt" || { echo "::error::$f non è nell'elenco"; exit 1; }; done
cp arrack/LICENSE "$Z/GPL-3.0.txt"; cp "$Q/LICENZE.txt" "$Z/00-LEGGIMI.txt"
curl -fsSL --retry 4 -o "$Z/MPL-2.0-gecko.txt" https://www.mozilla.org/media/MPL/2.0/index.txt; echo "3f3d9e0024b1921b067d6f7f88deb4a60cbe7a78e76c64e3f1d7fc3b779b9d04  $Z/MPL-2.0-gecko.txt" | shasum -a 256 -c -
curl -fsSL --retry 4 -o "$Z/mono.txt" https://raw.githubusercontent.com/wine-mono/wine-mono/wine-mono-11.3.0/COPYING; echo "0265443ffc97c9450dbcf402c2430bf9fe87d7a6c92d5d7684fcecfe749bf75d  $Z/mono.txt" | shasum -a 256 -c -
echo "librerie portate dal Wine di Gcenx:"; (cd "$M/lib" && ls *.dylib | tr '\n' ' '); echo

echo "== controlli"
if find "$L/Programmi Windows.app" -iname '*lsteamclient*' | grep .; then echo "::error::c'è il ponte con Steam"; exit 1; fi
if [ -d "$A/Resources/componenti" ] && find "$A/Resources/componenti" -type f \( -iname '*.exe' -o -iname '*.dll' -o -iname '*.msi' -o -iname '*.cab' -o -iname '*.msu' -o -iname '*.ttf' -o -iname '*.zip' \) | grep .; then echo "::error::file binari fra i componenti: devono scaricarsi da Microsoft, non stare nell'app"; exit 1; fi
if find "$L/Programmi Windows.app" -type f \( -iname 'calibri*' -o -iname 'cambria*' -o -iname 'segoe*' -o -iname 'consola*' -o -iname 'winword*' -o -iname 'riched20.dll.ms' \) | grep .; then echo "::error::file di Microsoft"; exit 1; fi
for f in "$A/MacOS/Programmi Windows" "$A/Frameworks/libProgrammi.dylib" "$A/Resources/avvia" "$M/bin/wine" "$M/bin/wineserver" "$M/lib/winbridge.dylib"; do echo "$(basename "$f"): $(lipo -archs "$f"), da macOS $(otool -l "$f" | awk '/minos|LC_VERSION_MIN/{print $2; exit} /version /{print $2; exit}')"; done
xattr -cr "$L/Programmi Windows.app"; codesign -s - -f "$A/Frameworks/libProgrammi.dylib"; codesign -s - -f "$A/Resources/avvia"; codesign -s - -f "$L/Programmi Windows.app"; codesign --verify --strict "$L/Programmi Windows.app"; echo "firma buona"
du -sh "$L/Programmi Windows.app" "$M" "$M"/{bin,lib,share} "$M/share/wine/"{mono,gecko}
mkdir immagine; mv "$L/Programmi Windows.app" immagine/; ln -s /Applications immagine/Applicazioni; cp "$Q/LEGGIMI.txt" immagine/
# anche in .zip: nei PC con macOS 27 di Anathema le immagini .dmg non si aprono
(cd immagine && ditto -c -k --sequesterRsrc --keepParent "Programmi Windows.app" "$U/Programmi-Windows-$V.zip")
hdiutil create -quiet -volname "Programmi Windows" -srcfolder immagine -fs HFS+ -format ULMO "$U/Programmi-Windows-$V.dmg"; ls -l "$U"; shasum -a 256 "$U"/*.dmg "$U"/*.zip | tee "$U/SHA256.txt"
