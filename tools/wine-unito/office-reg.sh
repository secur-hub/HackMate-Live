#!/bin/bash
# Le impostazioni per Office: quelle della serie Office più le nostre.   office-reg.sh OFFICE.REG > office.reg
# Con Office vero, senza accelerazione Word non crea nessuna catena di immagini e le finestre restano vuote: qui resta accesa.
set -euo pipefail
r=$(sed -e 's/^; Office disegna senza accelerazione propria/; Office disegna con Direct3D: senza, le finestre restano vuote/' \
        -e 's/^\("DisableHardwareAcceleration"=dword:\)00000001/\100000000/' "$1")
grep -q '^"DisableHardwareAcceleration"=dword:00000000' <<< "$r" || { echo "office.reg è cambiato: manca DisableHardwareAcceleration" >&2; exit 1; }
printf '%s\n' "$r"; cat "$(dirname "$0")/office-aggiunte.reg"
