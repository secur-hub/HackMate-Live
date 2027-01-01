#!/bin/sh
# Raccoglie sulla Scrivania i rapporti d'arresto e il registro degli ultimi 30 minuti di Finder, anteprime e Meteo,
# in rapporti.zip. Non cambia niente. Si apre con un doppio clic; chiede la password.
PATH=/usr/sbin:/usr/bin:/sbin:/bin; export PATH
if [ "$(id -u)" != 0 ]; then
	echo "Serve la password del Mac (mentre la scrivi non si vede)."
	exec sudo /bin/sh "$0" "$@"
fi
u=${SUDO_USER:-$(stat -f %Su /dev/console)}; h=$(eval echo "~$u")
O="$h/Desktop/rapporti"; rm -rf "$O"; mkdir -p "$O"
for f in /Library/Logs/DiagnosticReports/* "$h"/Library/Logs/DiagnosticReports/*; do [ -f "$f" ] && cp "$f" "$O/"; done
log show --last 30m --style compact --predicate 'process CONTAINS[c] "thumbnail" OR process CONTAINS[c] "quicklook" OR process == "iconservicesagent" OR process == "Finder" OR process CONTAINS[c] "weather" OR process == "WindowServer"' > "$O/registro.txt" 2>/dev/null
sw_vers > "$O/versione.txt" 2>/dev/null
shasum -a 256 /usr/lib/HMLMetalAdattatore.dylib >> "$O/versione.txt" 2>/dev/null
chown -R "$u" "$O"
cd "$h/Desktop" && rm -f rapporti.zip && ditto -c -k --keepParent rapporti rapporti.zip && chown "$u" rapporti.zip
echo; echo "Fatto: sulla Scrivania c'è rapporti.zip. Mandalo a chi ti aiuta."
echo; printf 'Premi Invio per chiudere. '; read -r _
