#!/bin/sh
# HackMate, ricerca A36 (tools/ricerca-cpu/a36): quanti processori vede macOS 27 e come li usa, nel simulatore.
# Servizio di launchd messo nel disco solo dalla prova (prova-igpu-macos con l'input cpu). Scrive sulla console (quindi
# sulla seriale) righe che cominciano con HMLCPU: processori, argomenti di avvio, quando arrivano Dock e Finder (la
# scrivania), il carico e i programmi che usano più processore, il tempo di processore del compilatore degli shader.
# Niente numeri di serie né indirizzi.
riapri() { exec >/dev/console 2>&1; }   # dopo il cambio di sessione la console vecchia non scrive più: si riapre
riapri
p() { while IFS= read -r l; do echo "HMLCPU $1 $l"; done; }
avvio=$(/usr/sbin/sysctl -n kern.boottime 2>/dev/null | sed -E 's/.*sec = ([0-9]+).*/\1/')
dall() { echo $(( $(/bin/date +%s) - ${avvio:-0} )); }
echo "HMLCPU inizio a $(dall) s dall'avvio"
/usr/sbin/sysctl hw.ncpu hw.activecpu hw.physicalcpu hw.logicalcpu hw.physicalcpu_max hw.logicalcpu_max \
	machdep.cpu.brand_string machdep.cpu.core_count machdep.cpu.thread_count machdep.cpu.cores_per_package \
	machdep.cpu.logical_per_package machdep.tsc.frequency kern.bootargs 2>&1 | p cpu
dock=; finder=; i=0
while [ $i -lt 150 ]; do   # 150 x 20 s = 50 minuti al massimo
	riapri
	t=$(dall)
	elenco=$(/bin/ps -axo comm 2>/dev/null)
	if [ -z "$dock" ] && echo "$elenco" | grep -q '/Dock$'; then dock=$t; echo "HMLCPU scrivania: Dock acceso a $t s dall'avvio"; fi
	if [ -z "$finder" ] && echo "$elenco" | grep -q '/Finder$'; then finder=$t; echo "HMLCPU scrivania: Finder acceso a $t s dall'avvio"; fi
	if [ $((i % 3)) = 0 ]; then
		echo "HMLCPU stato t=$t s activecpu=$(/usr/sbin/sysctl -n hw.activecpu 2>&1) carico=$(/usr/sbin/sysctl -n vm.loadavg 2>&1) processi=$(echo "$elenco" | wc -l | tr -d ' ')"
		/bin/ps -Arco pcpu,time,comm 2>&1 | sed -n '2,6p' | p "primi t=$t"
		/bin/ps -axo time,comm 2>/dev/null | grep -E 'MTLCompilerService|WindowServer$|loginwindow$' | sed 's#/.*/##' | p "tempo t=$t"
	fi
	sleep 20; i=$((i + 1))
done
echo "HMLCPU fine a $(dall) s"
