#!/bin/bash
# costruisci.sh CARTELLA: fa «Apri DMG.app» (Intel, firma locale)
set -e; q=$(cd "$(dirname "$0")" && pwd); a="$1/Apri DMG.app"; mkdir -p "$a/Contents/MacOS"; cp "$q/Info.plist" "$a/Contents/"
clang -Wall -arch x86_64 -mmacosx-version-min=13.0 -O2 -fobjc-arc -framework Cocoa -framework UniformTypeIdentifiers "$q/apri-dmg.m" -o "$a/Contents/MacOS/apri-dmg"
codesign -s - -f "$a"; codesign --verify --strict "$a"
