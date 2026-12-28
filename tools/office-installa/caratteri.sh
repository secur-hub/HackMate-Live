#!/bin/bash
# Dopo aver installato Office: dice al resto di Windows (GDI e DirectWrite) quali caratteri ha installato Office per sé. I file
# restano dove li ha messi Office, sul Mac di chi li ha: qui non si copia e non si scarica niente. Si può ripetere.
#   caratteri.sh MOTORE PREFISSO      MOTORE: cartella con bin/wine; PREFISSO: quello dove è installato Office, a programmi chiusi
set -euo pipefail
motore=$(cd "$1" && pwd); export WINEPREFIX; WINEPREFIX=$(cd "$2" && pwd); C="$WINEPREFIX/drive_c"; r="$C/hml-caratteri.reg"; n=0
{ printf 'REGEDIT4\n\n[HKEY_LOCAL_MACHINE\\Software\\Microsoft\\Windows NT\\CurrentVersion\\Fonts]\n'
  for d in "Program Files" "Program Files (x86)"; do
    F="$C/$d/Microsoft Office/root/vfs/Fonts/private"; [ -d "$F" ] || continue
    for f in "$F"/*; do case $f in *.[tToO][tT][fFcC]) ;; *) continue;; esac
      printf '"HML %s (TrueType)"="C:\\\\%s\\\\Microsoft Office\\\\root\\\\vfs\\\\Fonts\\\\private\\\\%s"\n' "$(basename "$f")" "$d" "$(basename "$f")"; done
  done; } > "$r"
n=$(grep -c '^"HML' "$r" || true); echo "caratteri di Office: $n"; [ "$n" -gt 0 ] || { rm -f "$r"; exit 1; }
"$motore/bin/wine" regedit /S 'C:\hml-caratteri.reg'; rm -f "$r"
"$motore/bin/wineserver" -k || true; "$motore/bin/wineserver" -w || true   # i programmi li leggono al prossimo avvio
