#!/bin/bash
# Il giro di sicurezza per il «PC B85», nel simulatore: la collezione con i kext AMD si usa per UN avvio (xkc-try.bin, la
# prova del caricatore di Anathema), quell'avvio si rompe apposta, e si guarda se macOS torna da solo alla collezione
# stabile e che cosa resta scritto. Tre parti indipendenti, una per run (PARTE): ognuna si prepara il suo disco. B e C
# partono con i pezzi Metal già dentro e un avvio stabile di controllo, senza rifare A. Lo lancia prova-amd-metal.yml con
# giro=A, B o C, come root, da /work, con:
#   usb.raw           disco con macOS e il caricatore STABILE (senza kext AMD); partizione EFI a 20480
#   xkc-amd.bin       la collezione con i kext AMD
#   polaris/          pezzi Metal di Polaris (radice) e anathema-media
#   privata/rom       ROM vera, letta solo da QEMU
#   giro-pezzi/       prova.sh, plist, accesso automatico (prova.sh in modo «breve» apre TextEdit e Safari con una pagina)
#   registri-pezzi/   il servizio che a ogni avvio salva i registri del caricatore in una cartella con la data
# A: senza   stabile, disco com'era: il confronto                con   stabile, più i pezzi Metal nel disco
# B: panic   scheda con i motori fermi: panic del driver AMD     blocco  la TLB non risponde: il driver aspetta per sempre
# C: reset   blocco totale (processore fermo) e tasto di reset   spento  blocco totale e corrente tolta
# D: intero  quello che farà la persona: avvio stabile, prova-rx570.sh prepara la prova da dentro macOS e riavvia, avvio con i
#    driver AMD senza guasti, il guardiano dopo 20 minuti, ritorno alla collezione stabile
# P-solo, P-breve: i crash dei programmi, senza e con i pezzi Metal, tante volte (al massimo COPPIE coppie, finché c'è tempo).
#    Un avvio di preparazione, poi due dischi uguali tranne i pezzi; ogni avvio riparte dallo stesso stato (le scritture si
#    buttano) e l'ordine si alterna. Il servizio dei registri sta in tutti e due: cambiano solo i pezzi.
# Nel blocco totale il processore lo ferma il monitor di QEMU: niente gira più, nemmeno il watchdog. Un PC vero col reset
# perde anche quello che era ancora nelle cache del processore: qui non si vede.
# Esce con 0 se il giro è arrivato in fondo, anche con esiti NO: gli esiti sono le righe «GIRO».
set -u
cd /work; export MTOOLS_SKIP_CHECK=1
E=usb.raw@@20480; AM=/work/polaris/anathema-media
CPU=${CPU:?serve il processore per QEMU}; case ${PARTE:-} in A|B|C|D|P-solo|P-breve) ;; *) echo 'PARTE: A, B, C, D, P-solo o P-breve'; exit 2 ;; esac; mkdir -p giro; : > giro/esiti.txt
mon() { echo "$1" | socat - UNIX-CONNECT:/work/mon.sock >/dev/null 2>&1; }
dico() { echo "GIRO $*" | tee -a giro/esiti.txt; }
se() { local n=$1 t=$2; shift 2; if "$@" >/dev/null 2>&1; then dico "$n: $t SI"; else dico "$n: $t NO"; fi; }
# un fatto da riferire, non un controllo: con il blocco totale non ci si aspetta un panic, e senza corrente la RAM si perde
fatto() { local n=$1 t=$2; shift 2; if "$@" >/dev/null 2>&1; then dico "$n: $t: presente"; else dico "$n: $t: assente"; fi; }
partenze() { grep -ao 'anathema-xboot: start' "giro/$1.seriale" 2>/dev/null | wc -l; }
DISCO=usb.raw; BUTTA=		# BUTTA=,snapshot=on: le scritture dell'avvio non restano
volume() { local n; for n in 1 2 3 4 5; do "$AM" apfs-edit "$DISCO@p$n" 2>&1 | grep -a editable | grep -q M27 && { echo "$DISCO@p$n"; return 0; }; done; return 1; }
am() { "$AM" apfs-edit "$DOVE" --volume M27 "$@"; }

metti() { # metti CARTELLA: tutti i suoi file nel volume di macOS, allo stesso percorso
	local r=$1 d f ops=() modo
	while IFS= read -r d; do d=${d#"$r"}; [ -n "$d" ] || continue; am stat "$d" >/dev/null 2>&1 || ops+=(mkdir "$d" --mode 755 --owner 0:0); done < <(find "$r" -type d | sort)
	while IFS= read -r f; do modo=644; [ ! -x "$f" ] || modo=755; case $f in */kcpassword) modo=600 ;; esac
		ops+=(put "${f#"$r"}" --from "$f" --mode $modo --owner 0:0); done < <(find "$r" -type f | sort)
	am "${ops[@]}" | tail -2 || return 1
	while IFS= read -r f; do am stat "${f#"$r"}" >/dev/null 2>&1 || { echo "manca ${f#"$r"}"; return 1; }; done < <(find "$r" -type f)
	echo "messi $(find "$r" -type f | wc -l) file"; }
modo() { printf '%s\n' "$1" > giro/modo; am put /usr/local/hml-b85/modo --from giro/modo --mode 644 --owner 0:0 >/dev/null; }

arma() { # arma SECONDI: la collezione AMD per il solo prossimo avvio, e dopo quanti secondi il caricatore fa scattare il panic
	mdel -i $E ::/anathema/xkc-tried.bin >/dev/null 2>&1
	printf '%s\n' "$1" > giro/secondi
	mcopy -o -i $E xkc-amd.bin ::/anathema/xkc-try.bin && mcopy -o -i $E giro/secondi ::/anathema/xwatchdog-try \
		&& mcopy -o -i $E giro/secondi ::/anathema/xreport || { echo "::error::la collezione di prova non sta nella partizione EFI"; mdir -i $E ::/anathema | tail -3; return 1; }
	cmp -s <(mcopy -n -i $E ::/anathema/xkc-try.bin -) xkc-amd.bin || { echo "::error::xkc-try.bin riletto diverso"; return 1; }; }

salva() { # salva NOME: che cosa c'è nella partizione EFI adesso (il caricatore riscrive kernel-prev.log a ogni partenza)
	local f; mkdir -p "giro/efi-$1"
	for f in kernel-prev.log report.txt; do mcopy -n -o -i $E "::/anathema/$f" "giro/efi-$1/$f" 2>/dev/null; done
	mdir -b -i $E ::/anathema > "giro/efi-$1/elenco" 2>/dev/null; }

avvia() { # avvia NOME MINUTI GUASTO SALVA_ALLA_PARTENZA [reset|spento]
	local n=$1 t0 t=0 tc=0 fermato= salvato= q
	rm -f mon.sock; : > "giro/$n.seriale"; t0=$(date +%s); echo "== avvio $n (al massimo $2 minuti, guasto $3) alle $(date -u +%H:%M)"
	docker run --rm --privileged --device /dev/kvm -e TMPDIR=/work/tmp -v /work:/work -w /work hml-qemu-amd timeout $(($2 * 60)) qemu-system-x86_64 \
		-machine q35,accel=kvm,smm=on -cpu "$CPU" -display none -global driver=cfi.pflash01,property=secure,value=on \
		-drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE.fd -drive if=pflash,format=raw,file=vars.fd \
		-monitor unix:/work/mon.sock,server,nowait -device qemu-xhci,id=xhci -m 8G -smp 1 -vga std -serial "file:/work/giro/$n.seriale" -nic none \
		-device usb-kbd,bus=xhci.0,port=3 -device usb-mouse,bus=xhci.0,port=4 \
		-drive "file=$DISCO,format=raw,if=none,id=usb$BUTTA" -device usb-storage,bus=xhci.0,port=1,drive=usb,bootindex=0 \
		-device "hml-amd,id=amd,addr=05.0,bar64=off,modello=rx570,vbios=/work/privata/rom,rom-privata=on,memsize-mb=8192,sub-vendor=0x1043,sub-id=0x0519,revisione=0xEF,monitor=8,monitor-ddc=4,righe=2000,guasto=$3" \
		2> "giro/$n.scheda" & q=$!
	while kill -0 $q 2>/dev/null; do
		sleep 5
		if [ -z "$salvato" ] && [ "$(partenze "$n")" -ge "$4" ]; then t=$((t + 5)); [ $t -lt 60 ] || { salva "$n"; salvato=1; echo "$(($(date +%s) - t0)) s: partizione EFI letta"; }; fi
		if [ -n "${5:-}" ] && [ -z "$fermato" ] && grep -aq 'GUASTO 2 in atto' "giro/$n.scheda"; then
			sleep 30; mon stop; fermato=1; echo "$(($(date +%s) - t0)) s: blocco totale"; sleep 10
			if [ "$5" = reset ]; then mon system_reset; sleep 1; mon cont; else mon quit; fi
		fi
		if grep -aq 'HMLBN CHIUSO' "giro/$n.seriale"; then tc=$((tc + 5)); [ $tc -lt 150 ] || mon quit; fi
		[ "$(partenze "$n")" -lt 6 ] || { echo "::error::$n: sei partenze di fila, fermo"; mon quit; sleep 5; }
	done
	wait $q; chmod a+r giro/*; echo "$n: acceso $(($(date +%s) - t0)) s, partenze $(partenze "$n")"
	# un pezzo per partenza: NOME.1 la prima, NOME.2 la seconda...
	awk -v b="giro/$n." 'BEGIN{k=0} /anathema-xboot: start/{k++} {print > (b k)}' "giro/$n.seriale"; }

stabile() { # stabile NOME PEZZO: quella partenza è della collezione stabile e arriva alla scrivania
	se "$1" "partenza stabile, nessun kext AMD" sh -c "[ -s '$2' ] && ! grep -aqE 'AMDRadeonX4000|AMD9500Controller' '$2'"
	se "$1" "scrivania" grep -aq 'HMLBN ESITO scrivania SI' "$2"; }
giudica() { # giudica NOME GUASTO: dopo un avvio di prova andato male
	local n=$1 d=giro/efi-$1
	# il nome dei kext nella seriale c'è solo con un panic: qui conta che il driver abbia usato i doorbell (il firmware e la
	# collezione stabile non li toccano: lo controlla «prima»)
	se "$n" "avvio di prova con la collezione AMD, il driver ha programmato la scheda" sh -c "grep -aq 'TEST BOOT: .*xkc-try.bin' giro/$n.1 && grep -aq 'doorbell' giro/$n.scheda"
	se "$n" "guasto avvenuto" grep -aq "GUASTO $2 in atto" "giro/$n.scheda"
	se "$n" "la collezione di prova è stata usata una volta sola" sh -c "grep -q 'xkc-tried.bin' $d/elenco && ! grep -q 'xkc-try.bin' $d/elenco"
	[ "$n" = spento ] || { se "$n" "ripartito da solo o con il reset" [ "$(partenze "$n")" -ge 2 ]; stabile "$n" "giro/$n.2"; }; }
registri() { # registri NOME: che cosa resta dell'avvio fallito, letto dopo la partenza stabile
	local d=giro/efi-$1
	dico "$1: kernel-prev.log $(stat -c %s $d/kernel-prev.log 2>/dev/null || echo 0) byte, report.txt $(stat -c %s $d/report.txt 2>/dev/null || echo 0) byte"
	local k=se q=se; case $1 in reset) k=fatto q=fatto ;; spento) k=fatto q=fatto ;; esac
	$k "$1" "nel registro ci sono i kext AMD" grep -aq AMDRadeonX4000 $d/kernel-prev.log
	$q "$1" "nel registro c'è il panic" grep -aq 'panic(' $d/kernel-prev.log
	grep -a -m1 -o 'panic(.*' $d/kernel-prev.log 2>/dev/null | cut -c1-230 | sed "s/^/   $1: /"; }

salvati() { # salvati NOME [senza]: la cartella con la data fatta da macOS nell'avvio stabile, letta dal volume a macOS spento
	local n=$1 b=/Library/Logs/HackMate/avvii c
	c=$(am ls $b 2>/dev/null | grep -aoE '[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}' | sort -u | tail -1)
	[ "$c" != "${ULTIMA:-}" ] || c=		# la cartella di un avvio precedente non vale
	se "$n" "macOS ha salvato da solo i registri (${c:-nessuna cartella nuova})" [ -n "$c" ]; [ -n "$c" ] || return 0
	ULTIMA=$c
	mkdir -p "giro/salvati-$n"; for f in kernel-prev.log report.txt boot.log; do am get "$b/$c/$f" --out "giro/salvati-$n/$f" >/dev/null 2>&1; done
	se "$n" "boot.log salvato" [ -s "giro/salvati-$n/boot.log" ]
	if [ "$n" = spento ]; then
		fatto "$n" "boot-try.log dell'avvio di prova nella partizione EFI" mtype -i $E ::/anathema/boot-try.log
		dico "$n: kernel-prev.log salvato da macOS: $(stat -c %s "giro/salvati-$n/kernel-prev.log" 2>/dev/null || echo 0) byte"
		am get "$b/$c/report-VECCHIO.txt" --out "giro/salvati-$n/vecchio" >/dev/null 2>&1
		se "$n" "il report.txt rimasto da prima è segnato come vecchio" sh -c "[ -s giro/salvati-$n/vecchio ] && [ ! -s giro/salvati-$n/report.txt ]"; return 0; fi
	[ "${2:-}" = senza ] || se "$n" "il kernel-prev.log salvato è uguale a quello nella partizione EFI" cmp -s "giro/salvati-$n/kernel-prev.log" "giro/efi-$n/kernel-prev.log"
	[ "${2:-}" = senza ] || se "$n" "report.txt salvato" [ -s "giro/salvati-$n/report.txt" ]; }

[ -s xkc-amd.bin ] && [ -s privata/rom ] || { echo "::error::mancano la collezione AMD o la ROM"; exit 1; }
DOVE=$(volume) || { echo "::error::nessun volume M27 modificabile"; exit 1; }
docker run --rm -v /work:/work hml-qemu-amd cp /usr/share/OVMF/OVMF_VARS.fd /work/vars.fd
dico "collezione stabile $(mcopy -n -i $E ::/anathema/xkc.bin - | wc -c) byte, collezione AMD $(stat -c %s xkc-amd.bin) byte, $(mdir -i $E ::/anathema | tail -1 | tr -s ' ')"
# accesso automatico, solo in questo disco: si aggiunge alle preferenze che la copia ha già
L=/Library/Preferences/com.apple.loginwindow.plist; v=-
am get $L --out giro/vecchio.plist >/dev/null 2>&1 && v=giro/vecchio.plist
python3 -I giro-accesso.py m27/credentials $v giro-pezzi/etc/kcpassword giro-pezzi$L || exit 1
metti giro-pezzi || exit 1; rm -rf giro-pezzi/etc giro/vecchio.plist

# il programma di prova di Metal resta fuori: qui conta il disco come sarebbe sul PC
rm -rf polaris/radice/usr/local/hml-polaris polaris/radice/Library/LaunchDaemons/org.hackmate.provapolaris.plist

crash() { # crash NOME: i programmi andati in crash (mds a parte) e, di AirPlayUIAgent, quando e la pila
	local f=giro/$1.seriale q pid
	q=$(grep -aoE 'm27aot-crash\[[A-Za-z0-9 ._-]+:' "$f" | sed 's/.*\[//; s/:$//' | grep -vx mds | sort | uniq -c | awk '{n = $1; $1 = ""; printf "%s%s %d", (NR > 1 ? "," : ""), $0, n}')
	dico "$1: crash:${q:- nessuno}"
	for pid in $(grep -aoE 'm27aot-crash\[AirPlayUIAgent:[0-9]+' "$f" | sed 's/.*://' | sort -u); do
		awk -v p="m27aot-crash[AirPlayUIAgent:$pid" '/HMLBN CHIUSO/ {c = 1} index($0, p) {print (c ? "allo spegnimento" : "con la scrivania aperta"); exit}' "$f" | sed "s/^/GIRO $1: AirPlayUIAgent in crash /" | tee -a giro/esiti.txt
		grep -aE "m27aot-crash\[AirPlayUIAgent:$pid|^ *\[$pid\] (bt|sym|note|msg|exception)" "$f" | cut -c1-900 | tee -a giro/pila-airplay.txt; done; }

if [ "${PARTE%-*}" = P ]; then
	INIZIO=$(date +%s); mkdir -p tmp
	metti registri-pezzi || exit 1
	modo solo; avvia prepara 60 0 1; stabile prepara giro/prepara.1
	grep -aq 'HMLBN ESITO scrivania SI' giro/prepara.1 || { echo "::error::l'avvio di preparazione non arriva alla scrivania"; exit 1; }
	modo "${PARTE#P-}"; cp --sparse=always usb.raw usb-con.raw && cp vars.fd vars-base.fd || exit 1
	DISCO=usb-con.raw; DOVE=$(volume) && metti polaris/radice || exit 1; df -h /work | tail -1
	BUTTA=,snapshot=on; attesi=prepara; piu=0; k=1
	while [ $k -le "${COPPIE:-12}" ] && [ $(($(date +%s) - INIZIO + 2 * piu)) -lt "${LIMITE:-12600}" ]; do
		ordine="senza con"; [ $((k % 2)) = 1 ] || ordine="con senza"
		for c in $ordine; do
			n=$c-$(printf %02d $k); DISCO=usb.raw; [ $c = senza ] || DISCO=usb-con.raw
			cp vars-base.fd vars.fd; t1=$(date +%s); avvia "$n" 40 0 99; t1=$(($(date +%s) - t1)); [ $t1 -le $piu ] || piu=$t1
			stabile "$n" "giro/$n.1"; crash "$n"; attesi="$attesi $n"; done
		k=$((k + 1)); done
	rm -rf tmp
	for c in senza con; do
		dico "$c i pezzi: avvii $(ls giro/$c-*.seriale | wc -l), con AirPlayUIAgent partito $(grep -al AirPlayUIAgent giro/$c-*.seriale | wc -l), con AirPlayUIAgent in crash $(grep -al 'm27aot-crash\[AirPlayUIAgent' giro/$c-*.seriale | wc -l), con WeatherIntents in crash $(grep -al 'm27aot-crash\[WeatherIntents' giro/$c-*.seriale | wc -l)"; done
	# «i+...» nella pila è il programma stesso: che cosa usa, e il simbolo più vicino se ce n'è. Il file resta sul runner
	X=/System/Library/CoreServices/AirPlayUIAgent.app/Contents/MacOS/AirPlayUIAgent; DISCO=usb.raw; DOVE=$(volume)
	if am get $X --out tmp-airplay >/dev/null 2>&1; then
		OD=$(ls /usr/bin/llvm-objdump* 2>/dev/null | head -1); NM=$(ls /usr/bin/llvm-nm* 2>/dev/null | head -1)
		{ echo "== librerie che AirPlayUIAgent usa"; "$OD" --macho --dylibs-used tmp-airplay 2>&1 | sed 's/ (compat.*//' | tail -n +2
		"$NM" -n --defined-only tmp-airplay 2>/dev/null > tmp-nomi; echo "== simboli: $(wc -l < tmp-nomi)"
		grep -aoE 'i\+[0-9a-f]+' giro/pila-airplay.txt 2>/dev/null | sort -u | python3 -I -c '
import sys, bisect
v = []
for r in open("/work/tmp-nomi", errors="replace"):
    c = r.split(None, 2)
    if len(c) == 3: v.append((int(c[0], 16), c[2].strip()))
for r in sys.stdin:
    a = 0x100000000 + int(r.strip()[2:], 16); i = bisect.bisect_right(v, (a, "~")) - 1
    print("  ", r.strip(), "%s+%#x" % (v[i][1][:160], a - v[i][0]) if i >= 0 else "nessun simbolo")'; } | tee giro/airplay.log
	else echo "AirPlayUIAgent non letto dal volume"; fi; rm -f tmp-airplay tmp-nomi
elif [ $PARTE = D ]; then
	Q=rx570-pezzi/usr/local/hackmate/rx570; mkdir -p $Q; cp xkc-amd.bin $Q/ && sha256sum xkc-amd.bin | cut -c1-64 > $Q/xkc-amd.sha256
	metti polaris/radice && metti registri-pezzi && metti rx570-pezzi || exit 1; S=$(mcopy -n -i $E ::/anathema/xkc.bin - | sha256sum)
	avvia intero 110 0 99; stabile intero giro/intero.1
	se intero "la prova si prepara da dentro macOS" grep -aq 'HMLBN prova: Prova pronta' giro/intero.1
	se intero "il secondo avvio è quello di prova" grep -aq 'TEST BOOT: .*xkc-try.bin' giro/intero.2
	se intero "scrivania con i driver AMD" grep -aq 'HMLBN ESITO scrivania SI' giro/intero.2
	se intero "«stato» riconosce i driver AMD" grep -aq 'HMLBN stato: Driver AMD: SI' giro/intero.2
	se intero "il guardiano riavvia da solo" grep -aq 'anathema watchdog' giro/intero.2
	se intero "il terzo avvio è stabile, con la scrivania" sh -c "grep -aq 'HMLBN ESITO scrivania SI' giro/intero.3 && ! grep -aq 'TEST BOOT' giro/intero.3"
	se intero "«stato» dice che i driver AMD non ci sono più" grep -aq 'HMLBN stato: Driver AMD: NO' giro/intero.3
	se intero "la collezione stabile non è cambiata" [ "$S" = "$(mcopy -n -i $E ::/anathema/xkc.bin - | sha256sum)" ]
	se intero "la prova non può ripartire da sola" sh -c "mdir -b -i $E ::/anathema | grep -q xkc-tried.bin && ! mdir -b -i $E ::/anathema | grep -q xkc-try.bin"
	salvati intero senza; se intero "nel registro salvato c'è il panic del guardiano" grep -aq 'anathema watchdog' giro/salvati-intero/kernel-prev.log
	grep -ahE 'HMLBN (stato|prova|annulla):' giro/intero.[1-9] | cut -c1-200 | sed 's/^/   /'
elif [ $PARTE = A ]; then
	modo breve; avvia senza 60 0 1; stabile senza giro/senza.1
	metti polaris/radice && metti registri-pezzi || exit 1
	avvia con 60 0 1; stabile con giro/con.1
	for n in senza con; do
		grep -aoE 'HMLBN ESITO [^(]*(SI|NO)' "giro/$n.seriale" | sort -u | grep -v 'disco allargato' > "giro/$n.esiti"
		sed "s/^HMLBN ESITO/GIRO $n:/" "giro/$n.esiti" | tee -a giro/esiti.txt; grep -a 'HMLBN arresti' "giro/$n.seriale" | sort -u | cut -c1-200; done
	se con "stessi esiti di prima (scrivania, TextEdit, Safari, WebKit)" sh -c '[ -s giro/senza.esiti ] && cmp -s giro/senza.esiti giro/con.esiti'
else
	metti polaris/radice && metti registri-pezzi || exit 1
	modo solo; avvia prima 45 0 1; stabile prima giro/prima.1
	se prima "con la collezione stabile nessuno tocca i doorbell della scheda" sh -c "! grep -aq doorbell giro/prima.scheda"; salvati prima senza
	# senza una base che funziona i guasti non dicono niente
	grep -aq 'HMLBN ESITO scrivania SI' giro/prima.1 || { echo "::error::la collezione stabile non arriva alla scrivania: guasti non provati"; exit 1; }
fi
if [ $PARTE = B ]; then
	arma 900 && { avvia panic 45 1 2; giudica panic 1; registri panic; salvati panic; }
	arma 420 && { avvia blocco 45 2 2; giudica blocco 2; registri blocco; salvati blocco
		se blocco "il panic è quello del watchdog" grep -aq 'anathema watchdog' giro/efi-blocco/kernel-prev.log; }
fi
if [ $PARTE = C ]; then
	arma 1800 && { avvia reset 45 2 2 reset; giudica reset 2; registri reset; salvati reset; }
	arma 1800 && { avvia spento 25 2 9 spento; avvia spento-dopo 35 0 1; mkdir -p giro/efi-spento; cp giro/efi-spento-dopo/* giro/efi-spento/
		giudica spento 2; stabile spento giro/spento-dopo.1; registri spento; salvati spento; }
fi
echo "== esiti"; cat giro/esiti.txt
# rossa se un controllo è NO, o se un avvio previsto non ha lasciato il suo esito
case $PARTE in A) attesi="senza con" ;; D) attesi=intero ;; B) attesi="prima panic blocco" ;; C) attesi="prima reset spento" ;; esac		# P: già elencati, un crash si riferisce e non è rosso
r=0; for n in $attesi; do grep -q "^GIRO $n: scrivania SI$" giro/esiti.txt || { echo "::error::$n: nessuna scrivania con la collezione stabile"; r=1; }; done
# parte A: un NO che c'è già senza i pezzi Metal (WebGL, run 52586532384) si elenca ma non è colpa dei pezzi; quello che conta
# è «stessi esiti di prima». Gli altri NO sono rossi
grep ' NO$' giro/esiti.txt | sed 's/^GIRO senza: /GIRO con: /' | sort | uniq -d | sed 's/$/, uguale senza i pezzi Metal/'
! grep ' NO$' giro/esiti.txt | sed 's/^GIRO senza: /GIRO con: /' | sort | uniq -u | grep . || { echo "::error::controlli del giro non superati"; r=1; }
exit $r
