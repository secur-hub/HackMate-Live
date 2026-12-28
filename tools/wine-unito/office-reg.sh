#!/bin/bash
# Le impostazioni per Office: quelle della serie Office più le nostre.   office-reg.sh OFFICE.REG > office.reg
set -euo pipefail
r=$(cat "$1")   # senza Direct3D le finestre di Office restano vuote: qui deve essere acceso
grep -q '^"DisableHardwareAcceleration"=dword:00000000' <<< "$r" || { echo "office.reg è cambiato: manca DisableHardwareAcceleration" >&2; exit 1; }
printf '%s\n' "$r"; cat "$(dirname "$0")/office-aggiunte.reg"
