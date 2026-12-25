#!/bin/sh
# HackMate, ricerca A36 (tools/ricerca-cpu/a36): quanti processori vede macOS 27 e come li usa, nel simulatore.
# Servizio di launchd messo nel disco solo dalla prova (prova-igpu-macos con l'input cpu). Scrive sulla console (quindi
# sulla seriale) righe che cominciano con HMLCPU: processori, argomenti di avvio, quando arrivano Dock e Finder (la
# scrivania), il carico e i programmi che usano più processore, il tempo di processore del compilatore degli shader.
# Niente numeri di serie né indirizzi.
riapri() { exec >/dev/console 2>&1; }   # dopo il cambio di sessione la console vecchia non scrive più: si riapre
riapri
p() { while IFS= read -r l; do echo "HMLCPU $1 $l"; done; }
# secondi dall'avvio: da quanto gira launchd (pid 1); kern.boottime qui non si legge bene
dall() { /bin/ps -o etime= -p 1 2>/dev/null | awk -F'[-:]' '{n=NF; s=$n+60*$(n-1); if (n>=3) s+=3600*$(n-2); if (n>=4) s+=86400*$(n-3); print s}'; }
echo "HMLCPU inizio a $(dall) s dall'avvio"
/usr/sbin/sysctl hw.ncpu hw.activecpu hw.physicalcpu hw.logicalcpu hw.physicalcpu_max hw.logicalcpu_max \
	machdep.cpu.brand_string machdep.cpu.core_count machdep.cpu.thread_count machdep.cpu.cores_per_package \
	machdep.cpu.logical_per_package machdep.tsc.frequency kern.bootargs 2>/dev/null | p cpu
dock=; finder=; sa=; i=0
while [ $i -lt 150 ]; do   # 150 x 20 s = 50 minuti al massimo
	riapri
	t=$(dall)
	elenco=$(/bin/ps -axo comm 2>/dev/null)
	if [ -z "$dock" ] && echo "$elenco" | grep -q '/Dock$'; then dock=$t; echo "HMLCPU scrivania: Dock acceso a $t s dall'avvio"; fi
	if [ -z "$finder" ] && echo "$elenco" | grep -q '/Finder$'; then finder=$t; echo "HMLCPU scrivania: Finder acceso a $t s dall'avvio"; fi
	if [ -z "$sa" ] && echo "$elenco" | grep -q '/SecurityAgent$'; then sa=$t; echo "HMLCPU accesso: SecurityAgent (finestra di accesso) acceso a $t s dall'avvio"; fi
	if [ $((i % 3)) = 0 ]; then
		echo "HMLCPU stato t=$t s activecpu=$(/usr/sbin/sysctl -n hw.activecpu 2>/dev/null) carico=$(/usr/sbin/sysctl -n vm.loadavg 2>/dev/null) processi=$(echo "$elenco" | wc -l | tr -d ' ')"
		/bin/ps -Arco pcpu,time,comm 2>&1 | sed -n '2,6p' | p "primi t=$t"
		/bin/ps -axo time,comm 2>/dev/null | grep -E 'MTLCompilerService|WindowServer$|loginwindow$' | sed 's#/.*/##' | p "tempo t=$t"
	fi
	# ogni 3 minuti i thread di WindowServer che usano più processore (uno che gira a vuoto si vede qui)
	if [ $((i % 9)) = 0 ]; then
		ws=$(/bin/ps -axo pid,comm 2>/dev/null | awk '/\/WindowServer$/{print $1; exit}')
		# il primo numero con la virgola di ogni riga è il %CPU del thread: si tengono quelli sopra lo 0,4%
		[ -z "$ws" ] || /bin/ps -M -p "$ws" 2>/dev/null | awk '{for (i = 1; i <= NF; i++) if ($i ~ /^[0-9]+\.[0-9]$/) { if ($i + 0 > 0.4) print; break }}' | head -8 | cut -c1-140 | p "thread t=$t"
	fi
	sleep 20; i=$((i + 1))
done
echo "HMLCPU fine a $(dall) s"
