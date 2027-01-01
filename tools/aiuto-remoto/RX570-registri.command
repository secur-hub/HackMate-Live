#!/bin/sh
# Copia sulla Scrivania i registri della prova RX 570 (partizione di avvio di questo disco e rapporti di macOS)
# e li comprime in registri-rx570.zip. Non cambia niente. Si apre con un doppio clic; chiede la password.
PATH=/usr/sbin:/usr/bin:/sbin:/bin; export PATH
if [ "$(id -u)" != 0 ]; then
	echo "Serve la password del Mac (mentre la scrivi non si vede)."
	exec sudo /bin/sh "$0" "$@"
fi
u=${SUDO_USER:-$(stat -f %Su /dev/console)}; h=$(eval echo "~$u")
O="$h/Desktop/registri-rx570"; rm -rf "$O"; mkdir -p "$O"
fine() { echo; echo "$*"; echo; printf 'Premi Invio per chiudere. '; read -r _; exit 0; }
d=$(diskutil info / 2>/dev/null | awk -F: '/APFS Physical Store/ {gsub(/ /, "", $2); print $2; exit}')
[ -n "$d" ] || fine "Non trovo il disco di macOS."
e=/dev/${d%s[0-9]*}s1
m=$(mktemp -d /private/tmp/hml-efi.XXXXXX)
if mount -t msdos -o ro,nobrowse "$e" "$m" 2>/dev/null; then
	for f in "$m"/anathema/*.log "$m"/anathema/*.txt; do [ -f "$f" ] && cp "$f" "$O/"; done
	ls -la "$m"/anathema > "$O/elenco-efi.txt" 2>&1
	umount "$m"
else
	echo "La partizione di avvio non si apre ($e)." > "$O/errore.txt"
fi
rmdir "$m" 2>/dev/null
mkdir -p "$O/rapporti"
for f in /Library/Logs/DiagnosticReports/* "$h"/Library/Logs/DiagnosticReports/*; do [ -f "$f" ] && cp "$f" "$O/rapporti/"; done
log show --last boot --style compact --predicate 'sender CONTAINS[c] "AMD" OR sender CONTAINS[c] "Radeon" OR eventMessage CONTAINS[c] "AMD"' > "$O/amd-adesso.txt" 2>/dev/null
system_profiler SPDisplaysDataType > "$O/schermo.txt" 2>/dev/null
chown -R "$u" "$O"
cd "$h/Desktop" && rm -f registri-rx570.zip && ditto -c -k --keepParent registri-rx570 registri-rx570.zip && chown "$u" registri-rx570.zip
echo; ls "$O"
fine "Fatto: sulla Scrivania c'è registri-rx570.zip. Mandalo a chi ti aiuta."
