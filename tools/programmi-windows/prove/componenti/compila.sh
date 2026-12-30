#!/bin/bash
# Su Linux o macOS: i programmi di prova dei componenti, tutti nostri.   compila.sh USCITA
# Serve mingw-w64 (32 e 64 bit) e l'SDK .NET 8. Dall'SDK arrivano da NuGet i pacchetti di riferimento di Microsoft
# (reference assembly, targeting pack): servono solo a compilare, restano nella cache di NuGet della macchina e
# non finiscono nell'uscita. Alla fine controlla.sh verifica che nell'uscita ci siano solo i file nostri.
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); mkdir -p "$1"; U=$(cd "$1" && pwd)
for b in 64 32; do
  G=x86_64-w64-mingw32; [ $b = 64 ] || G=i686-w64-mingw32
  o="-O2 -Wall -Wextra -Werror -Wno-cast-function-type -Wno-unused-function -static -s"
  for p in vcrun directx xaudio msxml; do "$G-gcc" $o -o "$U/$p$b.exe" "$Q/$p.c" -lole32 -loleaut32 -luuid; done
  "$G-gcc" $o -municode -o "$U/caratteri$b.exe" "$Q/caratteri.c" -lgdi32
done
T=$(mktemp -d)
# chiede.exe importa msvbvm60.dll all'avvio: la libreria d'importazione nasce da chiede.def, nessun file di Microsoft
i686-w64-mingw32-dlltool -d "$Q/chiede.def" -l "$T/libmsvbvm60.a"
i686-w64-mingw32-gcc -O2 -Wall -Wextra -Werror -Wno-unused-function -static -s -o "$U/chiede.exe" "$Q/chiede.c" -L"$T" -lmsvbvm60
i686-w64-mingw32-objdump -p "$U/chiede.exe" | grep 'DLL Name: msvbvm60.dll'
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1
dotnet build -nologo -v q -c Release "$Q/net48/net48.csproj" -o "$T/net48" -p:BaseIntermediateOutputPath="$T/obj48/" > "$T/net48.log" || { cat "$T/net48.log"; exit 1; }
dotnet publish -nologo -v q -c Release "$Q/net8/net8.csproj" -o "$T/net8" -p:BaseIntermediateOutputPath="$T/obj8/" > "$T/net8.log" || { cat "$T/net8.log"; exit 1; }
cp "$T/net48/prova-net48.exe" "$T/net48/prova-net48.exe.config" "$U/"
cp "$T/net8/prova-net8.dll" "$T/net8/prova-net8.runtimeconfig.json" "$T/net8/prova-net8.deps.json" "$U/"
echo "uscite di dotnet (solo queste si copiano):"; ls "$T/net48" "$T/net8"
bash "$Q/controlla.sh" programmi "$U"
