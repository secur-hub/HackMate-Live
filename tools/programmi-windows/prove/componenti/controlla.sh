#!/bin/bash
# Nessun file di Microsoft dove non deve stare.
#   controlla.sh programmi CARTELLA   solo i programmi nostri, con i nomi attesi
#   controlla.sh registri CARTELLA    solo testo: niente eseguibili, DLL, cab, msi, caratteri o archivi
#   controlla.sh repository CARTELLA  nessun eseguibile, DLL, cab, msi o carattere TrueType fra i file di git
set -uo pipefail
C=$2; male=0; [ -d "$C" ] || { echo "::error::$C non c'e'"; exit 1; }
no() { echo "::error::$1"; male=1; }
tipo() { # le prime parole magiche dei formati da non pubblicare
  local m; m=$(head -c 8 "$1" | od -An -tx1 | tr -d ' \n')
  case "$m" in
    4d5a*) echo eseguibile ;; 4d534346*) echo cab ;; d0cf11e0a1b11ae1*) echo msi-o-documento-ole ;;
    00010000*|4f54544f*|74746366*|74727565*) echo carattere ;; 504b0304*) echo zip ;; 1f8b*) echo gzip ;;
    377abcaf*) echo 7z ;; 4d534654*) echo tlb ;; *) echo ;;
  esac; }
case $1 in
  programmi)
    nostri=" chiede.exe prova-net48.exe prova-net48.exe.config prova-net8.dll prova-net8.runtimeconfig.json prova-net8.deps.json "
    for b in 64 32; do for p in vcrun directx xaudio msxml caratteri; do nostri+="$p$b.exe "; done; done
    while IFS= read -r -d '' f; do
      n=${f#"$C"/}; case "$nostri" in *" $n "*) ;; *) no "file non nostro fra i programmi: $n" ;; esac
    done < <(find "$C" -type f -print0)
    # i nostri .exe e la .dll non devono portare il nome di Microsoft come autore
    for f in "$C"/*.exe "$C"/*.dll; do
      [ -f "$f" ] || continue
      if LC_ALL=C grep -a -q -P 'Microsoft Corporation|M\x00i\x00c\x00r\x00o\x00s\x00o\x00f\x00t\x00 \x00C\x00o\x00r\x00p' "$f"; then no "$(basename "$f") dice di essere di Microsoft"; fi
    done ;;
  registri)
    while IFS= read -r -d '' f; do
      t=$(tipo "$f"); [ -z "$t" ] || no "${f#"$C"/}: e' un file $t, nei registri ci va solo testo"
      [ "$(wc -c < "$f")" -le 20000000 ] || no "${f#"$C"/}: troppo grande per un registro"
    done < <(find "$C" -type f -print0) ;;
  repository)
    while IFS= read -r -d '' f; do
      [ -f "$C/$f" ] || continue; t=$(tipo "$C/$f")
      case "$t" in eseguibile|cab|msi-o-documento-ole|carattere|tlb) no "$f nel repository: e' un file $t" ;; esac
      case "$(echo "$f" | tr "[:upper:]" "[:lower:]")" in *.dll|*.exe|*.cab|*.msi|*.msu|*.ttf|*.ttc) no "$f nel repository" ;; esac
    done < <(git -C "$C" ls-files -z) ;;
  *) echo "uso: controlla.sh programmi|registri|repository CARTELLA"; exit 2 ;;
esac
[ $male = 0 ] && echo "controllo $1: nessun file di Microsoft in $C"
exit $male
