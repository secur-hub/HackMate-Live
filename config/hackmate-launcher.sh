#!/bin/sh
# HackMate-Live — launcher (installato come /usr/local/bin/hackmate-launcher).
#
# Avviato dal servizio OpenRC "hackmate" come root, senza terminale. Decide
# come mostrare l'interfaccia e la lancia sullo schermo principale:
#
#   1. modalità grafica: cage (compositore Wayland "kiosk") + foot (terminale)
#      -> colori veri, caratteri grandi e leggibili, mouse/touchpad;
#   2. se la grafica non parte: console testuale di Linux su tty1.
#
# In entrambi i casi dentro il terminale gira /usr/local/bin/hml-session
# (procedura guidata, poi HackMate). Quando la sessione termina il launcher
# esce e supervise-daemon lo rilancia.
#
# Parametri kernel: hml.text (forza la console), hml.kbd=LAYOUT,
# hml.lang=it|en (lingua: salta la domanda iniziale), hml.fontpx=N (altezza
# del carattere in pixel), hml.serial (shell su ttyS0).

export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root
export LANG=C.UTF-8
export LC_ALL=C.UTF-8
export XDG_RUNTIME_DIR=/run/user/0

RUN=/run/hml
LOG=/var/log/hml-gui.log
mkdir -p "$RUN" "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
cd /root 2>/dev/null || cd /

cmdline=$(cat /proc/cmdline 2>/dev/null)
has_param() {
	case " $cmdline " in *" $1 "*) return 0 ;; esac
	return 1
}
param_value() {
	for _p in $cmdline; do
		case "$_p" in "$1="*) echo "${_p#*=}"; return 0 ;; esac
	done
	return 1
}

# --- Preparazione, una sola volta per avvio ---------------------------------
if [ ! -e "$RUN/prepared" ]; then
	# Niente messaggi del kernel sopra l'interfaccia.
	dmesg -n 1 2>/dev/null
	# Sorgenti a basso livello per la sonda hardware (MSR, CPUID, variabili EFI).
	modprobe -q msr 2>/dev/null
	modprobe -q cpuid 2>/dev/null
	if [ -d /sys/firmware/efi ] && ! mountpoint -q /sys/firmware/efi/efivars; then
		modprobe -q efivarfs 2>/dev/null
		mount -t efivarfs efivarfs /sys/firmware/efi/efivars 2>/dev/null
	fi
	if has_param hml.serial && [ -c /dev/ttyS0 ]; then
		setsid sh -c 'exec sh -l </dev/ttyS0 >/dev/ttyS0 2>&1' &
	fi
	# Lingua imposta dal menu di avvio: la guida non la chiede più.
	case "$(param_value hml.lang)" in
		it | en) param_value hml.lang >"$RUN/lang" ;;
	esac
	touch "$RUN/prepared"
fi

if [ ! -s "$RUN/keymap" ]; then
	km=$(param_value hml.kbd) || km=$(cat /etc/hackmate-live/keymap 2>/dev/null)
	echo "${km:-it}" >"$RUN/keymap"
fi
KEYMAP=$(cat "$RUN/keymap")

screen_size() {
	# Stampa "LARGHEZZA ALTEZZA" dello schermo principale.
	if [ -r /sys/class/graphics/fb0/virtual_size ]; then
		tr ',' ' ' </sys/class/graphics/fb0/virtual_size
		return
	fi
	for m in /sys/class/drm/card*-*/modes; do
		[ -s "$m" ] || continue
		head -n 1 "$m" | tr 'x' ' '
		return
	done
	echo "1024 768"
}

want_gui() {
	has_param hml.text && return 1
	[ -e "$RUN/gui-failed" ] && return 1
	command -v cage >/dev/null 2>&1 || return 1
	command -v foot >/dev/null 2>&1 || return 1
	command -v seatd-launch >/dev/null 2>&1 || return 1
	# Il dispositivo grafico può comparire qualche istante dopo udev.
	i=0
	while [ $i -lt 16 ]; do
		for c in /dev/dri/card*; do
			[ -e "$c" ] && return 0
		done
		sleep 0.5
		i=$((i + 1))
	done
	return 1
}

run_gui() {
	# shellcheck disable=SC2046
	set -- $(screen_size)
	w=${1:-1024}
	h=${2:-768}
	px=$(param_value hml.fontpx) || px=""
	if [ -z "$px" ]; then
		# Obiettivo: almeno ~110 colonne e ~38 righe, col carattere più
		# grande possibile (DejaVu Sans Mono: cella larga 0,6 e alta 1,17
		# volte l'altezza del carattere).
		pw=$((w * 1000 / (602 * 110)))
		ph=$((h * 100 / (117 * 38)))
		px=$pw
		[ "$ph" -lt "$px" ] && px=$ph
		[ "$px" -lt 12 ] && px=12
		[ "$px" -gt 72 ] && px=72
	fi
	sed "s/@FONTPX@/$px/" /etc/hackmate-live/foot.ini >"$RUN/foot.ini"

	rm -f "$RUN/session-started"
	chvt 1 2>/dev/null
	echo "== $(date) avvio grafico ${w}x${h} font ${px}px tastiera $KEYMAP" >>"$LOG"
	# pixman = disegno via software: funziona con qualsiasi scheda video,
	# anche con il solo framebuffer del firmware (nomodeset).
	# seatd-launch avvia seatd (il piccolo demone che concede a cage l'accesso
	# a schermo e tastiera) solo per la durata della sessione grafica.
	WLR_RENDERER=pixman \
		WLR_NO_HARDWARE_CURSORS=1 \
		WLR_LIBINPUT_NO_DEVICES=1 \
		XKB_DEFAULT_LAYOUT="$KEYMAP" \
		XCURSOR_SIZE=$((px + 8)) \
		seatd-launch -- cage -s -- foot --fullscreen --config="$RUN/foot.ini" /usr/local/bin/hml-session >>"$LOG" 2>&1
	rc=$?
	echo "== cage terminato con codice $rc" >>"$LOG"
	if [ ! -e "$RUN/session-started" ]; then
		# La grafica non è mai arrivata a mostrare la sessione: da ora in
		# poi si usa la console testuale.
		echo "== grafica non disponibile, passo alla console" >>"$LOG"
		touch "$RUN/gui-failed"
	fi
}

run_text() {
	chvt 1 2>/dev/null
	# shellcheck disable=SC2046
	set -- $(screen_size)
	w=${1:-1024}
	font=ter-v16n
	[ "$w" -ge 1600 ] && font=ter-v22n
	[ "$w" -ge 2560 ] && font=ter-v32n
	setfont "/usr/share/consolefonts/$font.psf.gz" -C /dev/tty1 2>/dev/null
	bmap="/usr/share/bkeymaps/$KEYMAP/$KEYMAP.bmap.gz"
	[ -r "$bmap" ] && zcat "$bmap" | loadkmap 2>/dev/null
	touch "$RUN/text-mode"
	# setsid + apertura di tty1: la sessione diventa proprietaria del terminale.
	setsid sh -c 'exec /usr/local/bin/hml-session </dev/tty1 >/dev/tty1 2>&1'
}

if want_gui; then
	rm -f "$RUN/text-mode"
	run_gui
	[ -e "$RUN/gui-failed" ] && exec "$0"
else
	run_text
fi
exit 0
