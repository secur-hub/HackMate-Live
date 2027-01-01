#!/bin/bash
# Metal del banco, in un contenitore Ubuntu come root: l'installatore «i» e le prove «m» VERI di NVClean, con i comandi di macOS finti.
#   metal-finto.sh installa [N]    «i install» sull'albero montato in /System, /Library, /private e /usr/local/share; con N si uccide al
#                                  N-esimo spostamento di file (1 = le copie di prima, poi uno per file, l'ultimo è il collegamento)
#   metal-finto.sh togli           «i undo»: il riferimento per quello che fa la chiavetta
#   metal-finto.sh registri DOVE   tre registri di «m»: tutto bene (con PROVA-METAL.command, che mette anche i file), un errore della scheda
#                                  nel disegno, il PC fermo a metà
# /Volumes/HML-PROVA/metal è la cartella della chiavetta. Niente di Apple: i nomi sono quelli, i programmi li scrive questo file.
set -euo pipefail; trap 'echo "errore alla riga $LINENO"' ERR
M=/Volumes/HML-PROVA/metal; F=/finti; mkdir -p $F; export PATH=$F:$PATH
fai() { printf '#!/bin/bash\n%s\n' "$2" >$F/"$1"; chmod +x $F/"$1"; }
fai cp '[ "$1" != -X ] || shift; exec /bin/cp "$@"'
fai chown 'a=(); for x in "$@"; do [ "$x" != root:wheel ] || x=0:0; a+=("$x"); done; exec /bin/chown "${a[@]}"'
fai mount 'exit 0'
fai sw_vers 'echo 26C62'
fai shasum 'shift 2; exec sha256sum "$@"'
# ucciso: come la corrente che va via fra un file e l'altro
fai mv 'n=$(($(cat /tmp/mosse 2>/dev/null || echo 0) + 1)); echo $n >/tmp/mosse; if [ "$n" = "${UCCIDI:-0}" ]; then kill -9 $PPID; exit 1; fi; exec /bin/mv "$@"'
case $1 in
installa)
	if [ -n "${2:-}" ]; then rc=0; METAL_FOR=26C62 UCCIDI=$2 sh $M/i || rc=$?; [ $rc = 137 ]; echo "ucciso alla mossa $2"
	else METAL_FOR=26C62 sh $M/i; { sh $M/i 2>&1 || true; } | grep "ALREADY INSTALLED"; METAL_FOR=26C62 sh $M/i check; fi ;;
togli) sh $M/i undo ;;
registri)
	useradd -m -u 501 prova; export SUDO_USER=prova; S=/Volumes/HML-PROVA/metal
	fai launchctl '[ "$1" = asuser ]; shift 2; exec "$@"'
	fai sudo '[ "$1" != -u ] || shift 2; exec "$@"'
	fai sysctl 'echo "-v boot-uuid=11111111-2222-4333-8444-555555555555 anametal=1 kernel_stack_pages=8"'
	fai ioreg 'case "$*" in *MetalNub*) echo "  \"MetalPluginName\" = \"AnathemaMetal\"" ;; *) echo "  \"NVCleanGPUUp\" = Yes" ;; esac'
	fai dmesg 'echo "nvclean: client of /Users/prova/x at 0xffffff8012345678"; [ ! -e /tmp/xid ] || echo "NVRM: Xid (PCI:0000:01:00): 31, pid=4242, name=r2test, Ch 00000008, intr 10000000. MMU Fault"'
	fai pgrep 'echo 321'; fai caffeinate 'exit 0'; fai lsof 'echo libsystem'
	B=/tmp/stick; mkdir -p $B/metal/{bin,files} /System/Library/Extensions /private/var/db /private/tmp /Library; cp $S/i $S/m $S/sums $B/metal/; cp $S/files/* $B/metal/files/; cp /comandi/* $B/
	p() { printf '#!/bin/bash\n%s\n' "$2" >$B/metal/bin/"$1"; }
	p mtldevs 'if [ -n "${ANATHEMA_METAL:-}" ]; then echo "anametal: Vulkan device: NVIDIA GeForce GTX 1660 (NVK TU116), subgroups 32"; echo "MTLCreateSystemDefaultDevice -> <AnaDevice>"; else echo "MTLCreateSystemDefaultDevice -> nil"; fi'
	p mtltest 'echo "PASS $(basename "$(dirname "$1")")"'
	p rttest '[ ! -e /tmp/muori ] || [ "$1" != 7 ] || sleep 600; echo "PASS caso $1"'
	p r2test 'n=4; case $3 in perf|surfperf) n=3 ;; esac; for i in $(seq $n); do [ ! -e /tmp/rompi ] || [ "$3$i" != tex2 ] || { echo "FAIL tex 2: pixel 3"; touch /tmp/xid; continue; }; echo "PASS $3 $i"; done; [ ! -e /tmp/xid ]'
	p mtlpic 'echo finta >"$1"; echo "pic 1920x1080 right"'; p mtlwin 'echo "157 frames in 10.05 s"'; p mtlbench 'echo "bench $1 1.0"'
	mkdir -p /tmp/c; for n in $(seq 39); do mkdir -p /tmp/c/cases/c$n; : >/tmp/c/cases/c$n/case.mf; done; tar czf $B/metal/cases.tgz -C /tmp/c cases
	prendi() { f=$(ls $B/metal/metal-*.txt | tail -1); /bin/mv "$f" "$2/$1.txt"; rm -f $B/metal/metal-*.txt; echo "== $1: $(grep -a '^RESULT' "$2/$1.txt" || echo 'senza RESULT')"; }
	sh $B/PROVA-METAL.command | tail -4; ls $B/metal/metal-*.txt; prendi bene "$2"
	touch /tmp/rompi; bash $B/metal/m >/dev/null || true; prendi errore "$2"; rm -f /tmp/rompi /tmp/xid
	touch /tmp/muori; bash $B/metal/m >/dev/null 2>&1 &
	for i in $(seq 240); do sleep 0.5; f=$(ls $B/metal/metal-*.txt 2>/dev/null || true); [ -z "$f" ] || ! { grep -aq '===== runtime: RUNNING' "$f" && [ "$(tail -c 4 "$f")" = $'\n7: ' ]; } || break; done
	kill -9 $!; sleep 1; prendi fermo "$2"
	sh $B/TOGLI-METAL.command; [ ! -e /System/Library/Extensions/AnathemaMetal.bundle ] && [ ! -e /Library/Anathema ]
	sha256sum "$2"/*.txt ;;
*) echo "non so fare $1"; exit 2 ;;
esac
