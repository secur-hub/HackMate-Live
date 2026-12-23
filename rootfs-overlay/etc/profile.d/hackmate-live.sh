# Ambiente delle shell di emergenza di HackMate-Live.
export PYTHONPATH=/usr/local/lib/hackmate-live
export EDITOR=nano
alias ll='ls -la'
if [ -t 1 ] && [ -z "${HML_MOTD_SHOWN:-}" ]; then
	export HML_MOTD_SHOWN=1
	if [ "$(cat /run/hml/lang 2>/dev/null)" = en ]; then
		export HML_LANG=en
		cat <<'MOTD'

  HackMate-Live — root shell (no password).
    hackmate                       start HackMate by hand
    python3 -m hwprobe --summary   summary of the detected hardware
    rc-service hackmate restart    relaunch the interface on the main screen
    Ctrl+Alt+F1                    back to the main screen

MOTD
	else
		cat <<'MOTD'

  HackMate-Live — shell di root (nessuna password).
    hackmate                       avvia HackMate a mano
    python3 -m hwprobe --summary   riepilogo dell'hardware rilevato
    rc-service hackmate restart    rilancia l'interfaccia sullo schermo principale
    Ctrl+Alt+F1                    torna allo schermo principale

MOTD
	fi
fi
