#!/bin/bash
# Costruisce Anathema (macOS 27 sui PC, progetto di ricerca: https://github.com/summythq/anathema)
# dentro Alpine Linux, lo stesso sistema su cui si basa HackMate-Live. Serve a dimostrare, prima di
# portarla nella live, che l'intera strada funziona senza Ubuntu, senza Arch e senza un Mac.
#
#   costruisci-in-alpine.sh strumenti   compila gli strumenti di Anathema (nessun file Apple)
#   costruisci-in-alpine.sh completa    in più scarica da Apple macOS 27.3 beta e le intestazioni
#                                       dell'SDK, costruisce il sistema, la chiavetta e lo avvia in QEMU
#   costruisci-in-alpine.sh scrivi DEV  scrive il disco costruito (sistema + caricatore) sul disco USB DEV
#   costruisci-in-alpine.sh importa TIPO FILE
#                                       usa la copia personale cifrata fatta dalla prova su GitHub (opzione
#                                       copia_personale): TIPO risultato = disco e chiavetta già pronti,
#                                       TIPO programmi = i programmi ricompilati (la costruzione salta il passo 40).
#                                       FILE è il .tar.zst.aes oppure lo .zip scaricato da GitHub, su un disco
#                                       oppure a un indirizzo http(s):// (uno spazio personale su Internet: il
#                                       file si scarica nell'area, riprendendo se si interrompe); la password
#                                       arriva nella variabile HML_CHIAVE, mai sulla riga di comando.
#
#   costruisci-in-alpine.sh intel       rifà solo il caricatore di una copia già pronta, con in più i driver grafici Intel
#                                       di Tahoe (intel/chiavetta-intel.sh, copiato nella ISO da tools/ricerca-igpu):
#                                       HML_MODELLO, HML_IGPU, HML_HDMI, HML_RETE (0, 1 Intel, re Realtek, alc
#                                       Killer/Atheros, wifi adattatori USB e Wi-Fi Intel con itlwm, anawifi Ethernet
#                                       Intel e Wi-Fi Intel 9260/9560/AX2xx con il driver di Anathema), HML_MEMORIA (meno memoria
#                                       riservata, per i portatili con 32 MB); vuole LICENZE_APPLE=AGREE. Il disco
#                                       con macOS non cambia; il caricatore di prima resta in stick.img.originale.
#                                       HML_METAL=1: prepara anche i pezzi Metal Intel di Tahoe (intel/metal-pezzi.sh);
#                                       «scrivi» li mette nel disco scelto, dopo averci scritto macOS 27.
#                                       HML_AUDIO (spento di base): ioaudiohda = IOAudioHDA corretto, compilato qui dal
#                                       sorgente (analogico e HDMI); 1 o anathemahda = AnathemaHDA (solo analogico).
#                                       Uno solo: tutti e due insieme è un errore (vedi intel/chiavetta-intel.sh).
#                                       HML_GL=1: in più prepara l'OpenGL accelerato Intel (intel/opengl-intel.sh), che
#                                       «scrivi» copia nel volume di macOS 27 dopo averlo scritto (sperimentale).
#                                       HML_PORTATILE: driver da portatile (M27_LAPTOP=1: batteria, coperchio, EC e,
#                                       prima di d7a1104, tastiera e touchpad I2C); vuoto = da solo con la 59160000.
#
#   costruisci-in-alpine.sh corredo     per la «chiavetta completa» (chiavetta-completa.yml): prepara in m27/corredo il
#                                       caricatore con i driver Intel per ogni scheda conosciuta, e i pezzi Metal. Poi
#                                       «intel» prende da lì quello giusto, senza Internet e senza scaricare da Apple.
#                                       Con HML_AUDIO (spento di base) anche ogni caricatore con quel driver audio, in più.
#                                       HML_CORREDO_PIU: caricatori in più per combinazioni precise di rete e audio
#                                       («modello|piattaforma|hdmi|memoria|rete|audio», rete 0, 1, re, alc, wifi o anawifi).
#
#   costruisci-in-alpine.sh caricatore  compila solo il caricatore (BOOTX64.EFI) con le nostre correzioni, con gli stessi
#                                       passi di «completa»: niente di Apple. Serve a metterlo in una copia già fatta.
#
#   costruisci-in-alpine.sh volume AZIONE DISCO
#                                       «Aggiorna Anathema», secondo passo: i file di sistema dentro un macOS 27 già installato su
#                                       DISCO (aggiorna_volume.py). AZIONE: elenco (senza DISCO: fa l'elenco dei file di questa
#                                       copia, e lo tiene), stato, prepara, scambia, torna, pulisci.
#
# Gira come root in un contenitore Alpine 3.25 con /work montato (almeno 100 GB per "completa").
# Variabili:
#   ANATHEMA_REV      commit del codice ufficiale (obbligatoria: la versione è sempre fissata)
#   LICENZE_APPLE     deve valere AGREE per "completa" e "intel": vuol dire che chi ha avviato la prova ha letto
#                     e accettato la licenza di macOS 27.3 beta e quella dell'SDK di macOS
#   BOOT_SECS         quanto lasciare acceso QEMU nella prova di avvio (predefinito 900)
#   SKIP_BOOT=1       niente prova di avvio in QEMU (HackMate-Live: si prova sul PC vero)
#   HML_CPUS          quanti processori fa partire macOS 27 (sperimentale): 1 (cpus=1), tutti, oppure un
#                     numero. In «completa» tutti/numero vuol dire M27_CPUS=0 al passo 70; in «scrivi» si cambia
#                     \anathema\xargs.txt sul disco appena scritto (la guida chiede «tutti», e la riga a un processore
#                     resta in xargs-prima.txt). Non impostata: il caricatore resta com'è.
#
# Nulla di Apple esce da /work: i registri in /work/logs sono solo testo prodotto dagli script.
set -euo pipefail

FASE=${1:-strumenti}
W=${ANATHEMA_W:-/work}   # cartella di lavoro (le prove automatiche ne usano una temporanea)
SRC=$W/src
[ "$FASE" != caricatore ] || SRC=$W/caricatore      # a parte: non tocca una costruzione in corso
T=$W/strumenti
LOGS=$W/logs
: "${ANATHEMA_REV:?serve ANATHEMA_REV (commit fissato del codice ufficiale)}"
mkdir -p "$T/bin" "$T/lib" "$LOGS"

log() { printf '\n=== [%s] %s\n' "$(date -u +%H:%M:%S)" "$*"; }
exec 3>&1   # il registro principale, anche da dentro un passo (che scrive nel suo)
passo() {  # passo NOME comando...: esegue, registra durata ed esito in $LOGS/riepilogo.txt
	local nome=$1; shift
	local t0=$SECONDS rc=0
	log "$nome"
	"$@" >"$LOGS/$nome.log" 2>&1 || rc=$?
	tail -n $([ $rc = 0 ] && echo 15 || echo 80) "$LOGS/$nome.log"
	printf '%-28s %s  %4d min\n' "$nome" "$([ $rc = 0 ] && echo OK || echo "ERRORE $rc")" $(((SECONDS - t0) / 60)) \
		| tee -a "$LOGS/riepilogo.txt"
	return $rc
}
copia_giusta() {  # copia_giusta CARTELLA: la copia lì dentro è fatta con questa versione di Anathema (copia-rev)? I
	# driver e il caricatore nuovi su un macOS preparato con un'altra versione non vanno insieme: meglio fermarsi prima.
	local r nome=anathema-risultato-${ANATHEMA_REV:0:7}.tar.zst.aes
	r=$(head -c 64 "$1/copia-rev" 2>/dev/null | tr -d ' \r\n') || r=
	if [[ $r =~ ^[0-9a-f]{7,40}$ && $ANATHEMA_REV == "$r"* ]]; then echo "copia di Anathema ${r:0:7}: è la versione di questa live"; return 0; fi
	if [[ $r =~ ^[0-9a-f]{7,40}$ ]]; then
		echo "Questa copia di macOS 27 è fatta con un'altra versione di Anathema: ${r:0:7}, qui serve ${ANATHEMA_REV:0:7}."
		echo "This macOS 27 copy was made with another version of Anathema: ${r:0:7}, this live needs ${ANATHEMA_REV:0:7}."
	else
		echo "Non si sa con quale versione di Anathema è fatta questa copia di macOS 27: qui serve ${ANATHEMA_REV:0:7}."
		echo "The Anathema version of this macOS 27 copy is unknown: this live needs ${ANATHEMA_REV:0:7}."
	fi
	echo "Mi fermo senza cambiare niente. Elimina l'area di lavoro e rifai la copia, oppure scarica di nuovo quella giusta senza cambiarle nome: $nome (o lo .zip di GitHub)."
	echo "Stopping, nothing was changed. Delete the work area and build the copy again, or download the right one again and keep its name: $nome (or the GitHub .zip)."
	return 1
}
copia_ferma() {  # prima di usare la copia in $M: se è di un'altra versione, o non si sa, finisce qui con uscita 8
	passo copia-versione copia_giusta "$M" || exit 8
}
lavori_aot() {  # lavori_aot KB_DI_MEMORIA PROCESSORI: quanti pezzi il ricompilatore (m27aot) compila insieme.
	# Ogni pezzo di un programma grande può chiedere qualche GB a clang: un lavoro ogni 3 GB, tenendone 4 per la live e
	# il sistema, mai più dei processori. Con 16 GB e 4 processori (le macchine di GitHub, collaudate) restano 4; con
	# 16 GB e 16 processori 4 invece di 16, che finivano nello swap e sembravano fermi per ore.
	local gb=$((($1 + 524288) / 1048576)) cpus=$2 n   # GB arrotondati: un PC «da 16 GB» ne mostra circa 15,6
	n=$(((gb - 4) / 3))
	[ "$n" -lt 1 ] && n=1
	[ "$n" -gt "$cpus" ] && n=$cpus
	echo "$n"
}
metal_disco() {  # metal_disco DISCO CARTELLA: i pezzi Metal nel disco con macOS 27 appena scritto (come nella prova 51424006639).
	local dev=$1 intel=$2 am=$W/metal/anathema-media rc=0
	[ -x "$am" ] && [ -f "$W/metal/.pronto" ] || { echo "mancano i pezzi Metal ($W/metal)"; return 1; }
	# prima si guarda soltanto: 3 = la correzione di Anathema da togliere c'è, 0 = già tolta; altro = cache inattesa
	python3 -I "$intel/metal-iop.py" --am "$am" --img "$dev" --verifica || rc=$?
	[ $rc = 3 ] || [ $rc = 0 ] || return 1
	python3 -I "$intel/metal-installa.py" --am "$am" --img "$dev" --radice "$W/metal/radice" \
		--togli-fix39 --togli-fix65 --tieni-ca OCCLUSION_CULLING --coredisplay useIOP=YES --coredisplay useIOP_onIG=YES \
		$(adattatore_inserisci) --ambiente HML_METAL_TRACCIA=1 \
		--ambiente HML_METAL_REGISTRO=/private/var/tmp/HMLMetal.log || return 1
	python3 -I "$intel/metal-iop.py" --am "$am" --img "$dev" || return 1
	(cd "$W/metal/radice" 2>/dev/null && find . -type f | sed 's|^\.||' | LC_ALL=C sort) | nel_volume metal messo "$W/metal/radice"
	# e quello che metal-installa.py e metal-iop.py cambiano nei file di macOS
	printf '%s\n' /System/Library/LaunchDaemons/com.apple.WindowServer.plist /Library/Preferences/com.apple.CoreDisplay.plist \
		'/System/Library/dyld/dyld_shared_cache_x86_64*' | nel_volume metal cambiato
	sync
}
# L'adattatore Metal (HMLMetalAdattatore, i 12 metodi tolti in macOS 27) arriva in WindowServer in due modi:
# - «inserito»: DYLD_INSERT_LIBRARIES nel plist di WindowServer (Anathema fino alla 0.1.2: prove R4, F7, A39);
# - «driver»: il driver Metal rifirmato lo chiede lui fra le sue librerie (LC_LOAD_WEAK_DYLIB, HML_ADATTATORE_NEL_DRIVER=1).
#   Serve dal main di Anathema d7a1104: con la lista di fiducia WindowServer è un programma di piattaforma e AnathemaAMFI
#   gli toglie le variabili DYLD_ (F4). Provato da F6 (51605491826) e, con la lista accesa sulla HD 530, da F11 (51663470721).
# Si sceglie dalla copia: con la lista dei programmi di sistema (trustcache.bin, che anathema-prova mette nella copia dal
# main d7a1104) «driver», altrimenti «inserito». HML_ADATTATORE_NEL_DRIVER=0 o 1 forza la scelta. Il modo con cui i pezzi
# sono stati fatti resta in metal/.adattatore: metal_disco lo legge da lì.
adattatore_modo() {
	case ${HML_ADATTATORE_NEL_DRIVER:-} in
	1) echo driver ;;
	0) echo inserito ;;
	*) if [ -s "$W/m27/trustcache.bin" ]; then echo driver; else echo inserito; fi ;;
	esac
}
adattatore_inserisci() {  # le opzioni di metal-installa.py per l'adattatore, secondo come sono fatti i pezzi
	[ "$(cat "$W/metal/.adattatore" 2>/dev/null || echo inserito)" = driver ] || echo "--inserisci /usr/lib/HMLMetalAdattatore.dylib"
}
con_metal() {
	local modo; modo=$(adattatore_modo)
	if [ -f "$W/metal/.pronto" ] && [ "$(cat "$W/metal/.pronto")" = "$ANATHEMA_REV" ] \
		&& [ "$(cat "$W/metal/.adattatore" 2>/dev/null || echo inserito)" = "$modo" ]; then
		echo "pezzi Metal già pronti (adattatore: $modo)"; return 0
	fi
	rm -f "$W/metal/.pronto"
	[ ! -f "$HOME/.cargo/env" ] || . "$HOME/.cargo/env"
	echo "adattatore Metal: $modo"
	HML_ADATTATORE_NEL_DRIVER=$([ "$modo" = driver ] && echo 1 || echo 0) \
	HML_RICERCA=$INTEL W=$W bash "$INTEL/metal-pezzi.sh" 2>&1 | while IFS= read -r riga; do
		printf '%s\n' "$riga"
		case $riga in "== "*) printf '  %s\n' "${riga#== }" >&3 ;; esac
	done || return 1
	# servono solo i pezzi e l'attrezzo che li scrive: via Tahoe e le cartelle di compilazione (circa 8 GB)
	rm -rf "$W/metal/tahoe" "$W/metal/.fatto-tahoe" "$W/metal/anathema" "$W/metal/aot-target"
	printf '%s' "$modo" >"$W/metal/.adattatore"
	printf '%s' "$ANATHEMA_REV" >"$W/metal/.pronto"
}
# Disco intero. Il passo 82 di Anathema fa un disco con il contenitore APFS di circa 36 GB, e «scrivi» lo copia così com'è:
# su un disco più grande il resto restava vuoto (sul PC di un amico macOS vedeva 35 GB su 120). Linux non sa allargare un
# contenitore APFS, e nemmeno Anathema (anathema-media apfs-edit cambia i file, non la grandezza). Allora nel volume M27 va
# un servizio di launchd (disco-intero/): al primo avvio macOS allarga da solo partizione e contenitore fino alla fine del
# disco con diskutil apfs resizeContainer <partizione> 0, scrive com'è andata in /Library/Logs/HackMate/allarga-disco.log
# e si toglie (se non riesce riprova ai due avvii dopo, poi si toglie lo stesso). La tabella GPT resta quella di sgdisk -e:
# lo spazio libero deve stare dopo la partizione, perché diskutil allarga la partizione dentro lo spazio libero che la
# segue. Allungare noi la voce della partizione non va: con la partizione già lunga diskutil risponde «-69743: The new
# size must be different than the existing size» (prova 52031791669).
# Si fa solo se dopo la partizione restano almeno 2 GiB. HML_DISCO_INTERO=0 lascia il disco come prima.
DISCO_MIN_LIBERO=4194304          # settori da 512 byte: 2 GiB
nel_volume() {  # nel_volume PEZZO messo|cambiato [RADICE]: i percorsi (uno per riga) scritti nel volume M27, per
	# installato.py; con RADICE (la cartella da cui vengono) anche lo SHA-256 di ognuno
	local f s
	while IFS= read -r f; do
		[ -n "$f" ] || continue
		s=; [ -z "${3:-}" ] || s=$(sha256sum <"$3$f" | cut -d' ' -f1) || s=
		printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$s" "$f" >>"$W/m27/nel-volume.txt" || true
	done
}
gpt_campo() { sed -n "s/^$1: *//p" | head -n 1; }
gpt_ultimo() { sgdisk -p "$1" | sed -n 's/.*last usable sector is \([0-9][0-9]*\).*/\1/p'; }
disco_libero() {  # disco_libero DISCO [N]: settori liberi fra la fine della partizione N (di base 2, quella del disco
	# intero) e l'inizio della partizione che la segue, o l'ultimo settore usabile. Accanto agli altri sistemi (HML_DOVE) è
	# lo spazio che diskutil darà a macOS: resizeContainer con 0 prende solo lo spazio libero subito dopo la partizione
	local fine dopo
	fine=$(sgdisk -i "${2:-2}" "$1" | gpt_campo 'Last sector' | cut -d' ' -f1)
	[ -n "$fine" ] || { echo 0; return; }
	dopo=$(sgdisk -p "$1" | awk -v f="$fine" '$1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ && $2 > f {print $2}' | sort -n | head -n 1)
	[ -n "$dopo" ] || dopo=$(($(gpt_ultimo "$1") + 1))
	echo $((dopo - 1 - fine))
}
volume_m27() {  # volume_m27 DISCO: l'attrezzo che scrive nel volume di macOS (am) e la partizione dove sta M27 (dove)
	local dev=$1 n r; am= dove=
	for r in "$W/metal/anathema-media" "$W/kci/src/target/release/anathema-media" "$SRC/target/release/anathema-media"; do
		[ -x "$r" ] && { am=$r; break; }
	done
	[ -n "$am" ] || { echo "manca anathema-media (serve per scrivere nel volume di macOS)"; return 1; }
	# accanto agli altri sistemi si sa quale partizione è (M27_PARTE): mai cercare M27 in quelle degli altri
	for n in ${M27_PARTE:-1 2 3 4 5}; do
		r=$("$am" apfs-edit "$dev@p$n" 2>&1 || true)
		if printf '%s' "$r" | grep -q editable && printf '%s' "$r" | grep -q M27; then dove=$dev@p$n; break; fi
	done
	[ -n "$dove" ] || { echo "volume M27 non trovato"; return 1; }
}
# Aggiunte al sistema installato: AGGANCIO per tutto quello che la live vuole mettere nel macOS appena scritto.
#   anathema/nel-disco/NOME/radice/...   una cartella pronta: ogni file va allo stesso percorso nel volume M27
#   HML_NEL_DISCO="NOME ..."             quali mettere (nomi con a-z 0-9 e -); vuoto = nessuna, il disco resta come prima
# Proprietario root:wheel (0:0), permessi 755 per le cartelle, i file eseguibili (anche Contents/MacOS) e i .sh, 644 per
# gli altri. Solo roba con il nostro nome: /usr/local/hackmate*, /Library/Application Support/HackMate*,
# /Library/Logs/HackMate*, /Applications/HackMate*.app e i servizi org.hackmate.*.plist in /Library/LaunchDaemons e
# LaunchAgents. Mai com.apple.*, mai sopra un file che c'è già. «assistenza» non può mettere niente in LaunchDaemons e
# LaunchAgents: parte solo se la apre l'utente. Niente file di sistema né /System, quindi
# la lista di fiducia di AnathemaAMFI e il volume di sistema restano com'erano. Servizi e script fatti girare dai programmi
# di macOS (/bin/bash) sono provati (disco-intero); un programma nostro compilato non è in quella lista e va provato a
# parte. Se non riesce macOS parte lo stesso; che cosa è andato a posto sta in m27/scritto.txt (aggiunte=).
nel_disco_ammesso() {  # nel_disco_ammesso NOME PERCORSO [cartella]: è fra quelli dove quell'aggiunta può scrivere?
	case /${2,,}/ in
	*/../*|*/./*|*//*|*/com.apple.*) return 1 ;;
	*/launchdaemons/*|*/launchagents/*) [ "$1" != assistenza ] || return 1 ;;
	esac
	case $2 in      # solo roba con il nostro nome
	Applications/HackMate*.app/?*|usr/local/hackmate*/?*|"Library/Application Support/HackMate"*/?*|Library/Logs/HackMate*/?*) return 0 ;;
	Library/LaunchDaemons/*/*|Library/LaunchAgents/*/*) return 1 ;;
	Library/LaunchDaemons/org.hackmate.?*.plist|Library/LaunchAgents/org.hackmate.?*.plist) return 0 ;;
	esac
	[ "${3:-}" = cartella ] || return 1
	case $2 in      # le nostre cartelle, e quelle di macOS che le contengono (vuote non aggiungono niente)
	Applications/HackMate*.app|usr/local/hackmate*|"Library/Application Support/HackMate"*|Library/Logs/HackMate*) ;;
	Applications|usr|usr/local|Library|Library/LaunchDaemons|Library/LaunchAgents|"Library/Application Support"|Library/Logs) ;;
	*) return 1 ;;
	esac
}
nel_disco() {  # nel_disco DISCO NOME: la cartella nel-disco/NOME/radice nel volume M27 (con apfs-edit)
	local dev=$1 nome=$2 base am dove f modo ops=() file=()
	case $nome in ''|*[!a-z0-9-]*) echo "nome non valido: $nome"; return 1 ;; esac
	base=$(cd "$(dirname "$0")" && pwd)/nel-disco/$nome/radice
	[ -d "$base" ] || { echo "manca $base"; return 1; }
	[ -z "$(find "$base" ! -type d ! -type f)" ] || { echo "$nome: solo cartelle e file normali"; return 1; }
	volume_m27 "$dev" || return 1
	while IFS= read -r f; do
		[ -n "$f" ] || continue
		if [ -d "$base/$f" ]; then modo=cartella; else modo=file; fi
		nel_disco_ammesso "$nome" "$f" "$modo" || { echo "$nome: /$f non è fra le cartelle ammesse"; return 1; }
		if [ -d "$base/$f" ]; then
			if ! "$am" apfs-edit "$dove" --volume M27 stat "/$f" >/dev/null 2>&1; then ops+=(mkdir "/$f" --mode 755 --owner 0:0)
			else case $f in Applications/*) echo "$nome: /$f c'è già nel disco, non lo tocco"; return 1 ;; esac; fi
		else
			! "$am" apfs-edit "$dove" --volume M27 stat "/$f" >/dev/null 2>&1 || { echo "$nome: /$f c'è già nel disco, non lo tocco"; return 1; }
			modo=644; case $f in *.sh|*/Contents/MacOS/*) modo=755 ;; *) [ ! -x "$base/$f" ] || modo=755 ;; esac
			ops+=(put "/$f" --from "$base/$f" --mode $modo --owner 0:0); file+=("/$f")
		fi
	done <<<"$(cd "$base" && find . -mindepth 1 | sed 's|^\./||' | LC_ALL=C sort)"     # prima le cartelle, poi il contenuto
	[ ${#file[@]} -gt 0 ] || { echo "$nome: cartella vuota"; return 1; }
	"$am" apfs-edit "$dove" --volume M27 "${ops[@]}" | tail -n 3 || return 1
	for f in "${file[@]}"; do
		"$am" apfs-edit "$dove" --volume M27 stat "$f" >/dev/null 2>&1 || { echo "$f non è nel volume"; return 1; }
	done
	printf '%s\n' "${file[@]}" | nel_volume "$nome" messo "$base/"
	sync; echo "$nome: ${#file[@]} file nel volume M27 ($dove)"
}
servizio_disco() {  # servizio_disco DISCO: il servizio che allarga il contenitore, nel volume M27 (con apfs-edit)
	local dev=$1 qui am dove r d ops=()
	qui=$(cd "$(dirname "$0")" && pwd)/disco-intero
	[ -f "$qui/allarga-disco.sh" ] && [ -f "$qui/org.hackmate.allarga-disco.plist" ] || { echo "manca $qui"; return 1; }
	volume_m27 "$dev" || return 1
	for d in /usr/local /usr/local/hackmate /Library/LaunchDaemons /Library/Logs /Library/Logs/HackMate; do
		"$am" apfs-edit "$dove" --volume M27 stat "$d" >/dev/null 2>&1 || ops+=(mkdir "$d" --mode 755 --owner 0:0)
	done
	"$am" apfs-edit "$dove" --volume M27 "${ops[@]}" \
		put /usr/local/hackmate/allarga-disco.sh --from "$qui/allarga-disco.sh" --mode 755 --owner 0:0 \
		put /Library/LaunchDaemons/org.hackmate.allarga-disco.plist --from "$qui/org.hackmate.allarga-disco.plist" \
			--mode 644 --owner 0:0 | tail -n 3 || return 1
	for r in /usr/local/hackmate/allarga-disco.sh /Library/LaunchDaemons/org.hackmate.allarga-disco.plist; do
		"$am" apfs-edit "$dove" --volume M27 stat "$r" >/dev/null 2>&1 || { echo "$r non è nel volume"; return 1; }
	done
	# questi due si tolgono da soli dopo il primo avvio
	printf '%s\n' /usr/local/hackmate/allarga-disco.sh /Library/LaunchDaemons/org.hackmate.allarga-disco.plist \
		| nel_volume disco-intero messo
	echo "servizio org.hackmate.allarga-disco nel volume M27 ($dove)"
}
disco_intero() {  # disco_intero DISCO: il servizio che allarga macOS al primo avvio, se dopo la partizione c'è spazio
	local libero
	libero=$(disco_libero "$1" "${M27_PARTE:-2}")
	if [ "$libero" -lt "$DISCO_MIN_LIBERO" ]; then
		echo "il disco è grande quanto il sistema ($((libero / 2048)) MiB in più): niente da allargare"; return 0
	fi
	echo "dopo macOS restano $((libero / 2097152)) GiB liberi: macOS li prenderà al primo avvio"
	servizio_disco "$1" || return 1
	sync
	printf 'libero=%s\n' "$libero" >"$W/m27/disco-intero.txt"
}
# Accanto agli altri sistemi (HML_DOVE=libero o partizione; di base «intero», il disco si cancella tutto come prima).
# accanto.py legge la tabella e decide, poi qui: copia della tabella (sgdisk --backup), le partizioni nuove con una sola
# chiamata di sgdisk (accanto.py applica, che poi controlla che le altre siano rimaste identiche), il solo contenitore APFS
# del disco costruito nella partizione nuova (qemu-img, stessi byte: stesso UUID del volume, quindi il boot-uuid del
# caricatore vale così com'è), il caricatore nella partizione EFI che c'è già (solo \anathema\, con BOOTX64.EFI lì dentro)
# o in una nuova, e la voce di avvio senza cambiare l'ordine (HML_AVVIO_PRIMO=1 la mette prima). Il contenitore resta
# grande come nel disco costruito e lo spazio scelto avanza subito dopo: al primo avvio il servizio «disco intero» lo dà a
# macOS (disco_libero DISCO M27_PARTE). Tutto quello che si controlla, si controlla prima di scrivere.
# Le prove: tests/test_accanto.py, con dischi finti (Windows, macOS, Linux, EFI piccola, MBR).
accanto_qui() { if [ -n "${ACC_QUI:-}" ]; then echo "$ACC_QUI"; else cd "$(dirname "$0")" && pwd; fi; }
accanto_finestra() {  # accanto_finestra IMMAGINE OFFSET BYTE FILE: un pezzo del disco costruito (qcow2) in un file
	qemu-img convert -O raw --image-opts "driver=raw,offset=$2,size=$3,file.driver=qcow2,file.file.driver=file,file.file.filename=$1" "$4"
}
accanto_driver() { if [ -b "$1" ]; then echo host_device; else echo file; fi; }
accanto_prepara() {  # accanto_prepara DISCO IMMAGINE CARTELLA_ESP: legge e decide (niente scritto); mette le ACC_* nella shell
	local dev=$1 img=$2 t sorg vars
	t=$(mktemp -d "$W/accanto.XXXXXX") || return 1
	accanto_finestra "$img" 0 1048576 "$t/testa" || { rm -rf "$t"; return 1; }
	sorg=$(python3 -I "$(accanto_qui)/accanto.py" sorgente "$t/testa") || { rm -rf "$t"; return 1; }
	accanto_finestra "$img" "$sorg" 4096 "$t/sb" || { rm -rf "$t"; return 1; }
	vars=$(HML_ESP_CARTELLA="$3" HML_M27_UUID="$(head -c 64 "$W/m27/target_uuid" 2>/dev/null)" HML_ACCANTO_JSON="$W/accanto.json" \
		python3 -I "$(accanto_qui)/accanto.py" piano "$dev" "$t/testa" "$t/sb") || { rm -rf "$t"; return 1; }
	cp "$t/sb" "$W/accanto.sb"; rm -rf "$t"
	eval "$vars"
	echo "macOS 27 nella partizione $ACC_APFS_N (settori $ACC_APFS_INIZIO-$ACC_APFS_FINE, $((ACC_CONTENITORE / 1048576)) MiB)"
	[ "$ACC_CANCELLA" = 0 ] || echo "si cancella la partizione $ACC_CANCELLA"
	echo "$ACC_ESP_PERCHE"
	echo "dopo macOS restano $((ACC_LIBERO_DOPO / 2048)) MiB liberi: macOS li prenderà al primo avvio"
}
accanto_variabili() {  # accanto_variabili CARTELLA_ESP: dopo accanto_prepara, i file del caricatore e le variabili per il resto
	# In una partizione EFI che c'è già il caricatore sta in \anathema\ (BOOTX64.EFI compreso): \EFI\BOOT (quello che il PC
	# avvia se non sa cosa avviare), \EFI\Microsoft, \EFI\OC... restano degli altri. \EFI\BOOT solo in una EFI nuova su un
	# disco che non ne aveva nessuna (ACC_FALLBACK=1)
	CARICATORE='\EFI\BOOT\BOOTX64.EFI'
	if [ "$ACC_FALLBACK" != 1 ]; then
		mv "$1/EFI/BOOT/BOOTX64.EFI" "$1/anathema/BOOTX64.EFI" && rm -rf "${1:?}/EFI" || return 1
		CARICATORE='\anathema\BOOTX64.EFI'
	fi
	ESP_OFF=$((ACC_ESP_INIZIO * 512)) M27_PARTE=$ACC_APFS_N ESP_N=$ACC_ESP_N
	export HML_M27_PARTE=$M27_PARTE     # anche per Metal e OpenGL (tools/ricerca-igpu)
}
accanto_tabella() {  # accanto_tabella DISCO FILE: la copia della tabella delle partizioni, prima di cambiarla
	mkdir -p "$(dirname "$2")" && sgdisk --backup="$2" "$1" >/dev/null && [ -s "$2" ] || { echo "copia della tabella non riuscita"; return 1; }
	echo "copia della tabella delle partizioni: $2"
	echo "per rimetterla com'era (dalla live, con il disco non in uso): sgdisk --load-backup=$2 $1"
}
accanto_partizioni() {  # accanto_partizioni DISCO: le partizioni nuove (e quella cancellata), poi il controllo delle altre
	python3 -I "$(accanto_qui)/accanto.py" applica "$1" "$W/accanto.json" || return 1
	command -v blockdev >/dev/null && [ -b "$1" ] && { blockdev --rereadpt "$1" 2>/dev/null || partx -u "$1" 2>/dev/null || true; }
	return 0
}
accanto_copia() {  # accanto_copia DISCO IMMAGINE: il solo contenitore APFS, dal disco costruito alla partizione nuova
	local dst=$((ACC_APFS_INIZIO * 512))
	qemu-img convert -p -n --image-opts --target-image-opts \
		"driver=raw,offset=$ACC_SORGENTE,size=$ACC_CONTENITORE,file.driver=qcow2,file.file.driver=file,file.file.filename=$2" \
		"driver=raw,offset=$dst,size=$ACC_CONTENITORE,file.driver=$(accanto_driver "$1"),file.filename=$1" || return 1
	sync
	# riletto: all'inizio della partizione ci deve essere lo stesso superblocco del disco costruito
	cmp -s -n 4096 "$W/accanto.sb" <(dd if="$1" bs=512 skip="$ACC_APFS_INIZIO" count=8 2>/dev/null) \
		|| { echo "il contenitore riletto dalla partizione $ACC_APFS_N non è quello scritto"; return 1; }
	echo "contenitore APFS ($ACC_CONTENITORE byte) nella partizione $ACC_APFS_N"
}
accanto_esp() {  # accanto_esp DISCO CARTELLA: il caricatore nella partizione EFI (se è nuova, prima la si formatta)
	local dev=$1 dir=$2 img=$W/esp-nuova.img
	export MTOOLS_SKIP_CHECK=1
	if [ "$ACC_ESP_NUOVA" = 1 ]; then
		rm -f "$img"; truncate -s $(((ACC_ESP_FINE - ACC_ESP_INIZIO + 1) * 512)) "$img" || return 1
		mkfs.vfat -F 32 -S 512 -s 1 -n EFI "$img" >/dev/null || { rm -f "$img"; return 1; }
		qemu-img convert -n -f raw "$img" --target-image-opts \
			"driver=raw,offset=$((ACC_ESP_INIZIO * 512)),size=$(stat -c %s "$img"),file.driver=$(accanto_driver "$dev"),file.filename=$dev" \
			|| { rm -f "$img"; return 1; }
		rm -f "$img"
	fi
	# un \anathema\ rimasto da un'installazione di prima di questo stesso macOS 27 (accanto.py lo lascia usare solo con lo
	# stesso boot-uuid): via, così non restano file vecchi. Tutto il resto della partizione EFI non si tocca
	if mdir -i "$dev@@$ESP_OFF" ::/anathema >/dev/null 2>&1; then mdeltree -i "$dev@@$ESP_OFF" ::/anathema || return 1; fi
	(cd "$dir" && mcopy -s -o -i "$dev@@$ESP_OFF" ./* ::/) || return 1
	mdir -i "$dev@@$ESP_OFF" ::/anathema
	echo "caricatore in ${CARICATORE} (partizione EFI $ACC_ESP_N)"
}
accanto_voce() {  # accanto_voce DISCO: la voce «macOS 27 Golden Gate» nel menu di avvio del PC; l'ordine resta com'era
	local prima out nuova
	prima=$(efibootmgr 2>/dev/null | sed -n 's/^BootOrder: *//p')
	out=$(efibootmgr -c -d "$1" -p "$ACC_ESP_N" -L "macOS 27 Golden Gate" -l "$CARICATORE") || return 1
	nuova=$(printf '%s\n' "$out" | sed -n 's/^BootOrder: *//p' | cut -d, -f1)      # efibootmgr -c la mette per prima
	if [ "${HML_AVVIO_PRIMO:-0}" != 1 ] && [ -n "$nuova" ]; then
		efibootmgr -o "${prima:+$prima,}$nuova" >/dev/null || return 1
		echo "voce Boot$nuova «macOS 27 Golden Gate» aggiunta in fondo: l'ordine di avvio resta $prima"
	else
		echo "voce Boot$nuova «macOS 27 Golden Gate» aggiunta, al primo posto"
	fi
}
accesso_disco() {  # accesso_disco DISCO: la password scelta nella guida ($ACCESSO) nel record dell'utente di macOS.
	# Uscita 1 = vale ancora quella della copia, 2 = non si sa. Se il programma si interrompe si rilegge il disco e si decide
	# da quello che c'è (accesso-macos.py quale). Il record passa da /dev/shm (memoria), non dalla chiavetta.
	local dev=$1 am dove t r utente che
	utente=$(head -n 1 "$W/m27/credentials/user" 2>/dev/null) || utente=
	[ -n "$utente" ] || { echo "la copia non dice come si chiama l'utente"; return 1; }
	volume_m27 "$dev" || return 1
	t=$(umask 077; mktemp -d /dev/shm/hml.XXXXXX 2>/dev/null || mktemp -d "$W/accesso.XXXXXX") || return 1
	for che in cambia quale; do
		r=0
		printf '%s' "$ACCESSO" | python3 -I "$(cd "$(dirname "$0")" && pwd)/accesso-macos.py" $che "$am" "$dove" "$utente" "$t" "$W/m27/credentials/password" || r=$?
		case $r in 0|3) break ;; esac
	done
	rm -rf "${t:?}"; sync
	case $r in 0) return 0 ;; 3) return 1 ;; *) return 2 ;; esac
}
italiano_disco() {  # italiano_disco DISCO LINGUA TASTIERA: lingua, fuso e tastiera italiani nel volume M27 (HML_MACOS_LINGUA e HML_MACOS_TASTIERA: it o no)
	local dev=$1 am dove t r=0 come f
	volume_m27 "$dev" || return 1
	t=$(mktemp -d "$W/italiano.XXXXXX") || return 1
	python3 -I "$(cd "$(dirname "$0")" && pwd)/italiano-macos.py" "$am" "$dove" "$t" "$2" "$3" "$t/elenco" || r=1
	if [ $r = 0 ]; then
		for come in messo cambiato; do { grep "^$come	" "$t/elenco" || true; } | cut -f 2 | nel_volume italiano $come; done
	fi
	rm -rf "${t:?}"; sync
	return $r
}
# Il corredo della chiavetta completa: un caricatore già pronto per ogni variante di hwprobe/igpu.py tahoe_driver().
corredo_varianti() {  # modello|piattaforma|uscite HDMI|memoria (tests/test_hmlanathema.py controlla che ci siano tutte)
	printf '%s\n' 'cfl||no|' 'cfl|3e9b0007|no|' 'skl|59160000|no|' 'skl|59160000|no|19,9'
	local u; for u in no B C D BC BD CD BCD; do printf 'skl|59120000|%s|\n' "$u"; done
}
audio_nome() {  # HML_AUDIO come lo intende chiavetta-intel.sh: "", ioaudiohda, anathemahda (gfxhda solo prove)
	case ${HML_AUDIO:-} in ""|0|no) ;; 1|anathemahda) printf anathemahda ;; *) printf '%s' "$HML_AUDIO" ;; esac
}
portatile_auto() {  # i driver da portatile (M27_LAPTOP) come li accende chiavetta-intel.sh da solo: con la 59160000
	[ "${HML_IGPU:-}" = 59160000 ] && printf 1 || printf 0
}
portatile_valore() {  # HML_PORTATILE: vuoto = da solo, 0 o 1
	case ${HML_PORTATILE:-} in '') portatile_auto ;; *) printf '%s' "$HML_PORTATILE" ;; esac
}
corredo_nome() {  # senza audio il nome è quello di sempre; HML_PORTATILE solo se diverso da quello automatico
	local a p=; a=$(audio_nome)
	[ "$(portatile_valore)" = "$(portatile_auto)" ] || p=_portatile$(portatile_valore)
	printf '%s' "${HML_MODELLO:-cfl}_${HML_IGPU:-base}_${HML_HDMI:-no}_${HML_MEMORIA:-intera}_rete${HML_RETE:-0}${a:+_audio-$a}$p.img.zst"
}
patch_impronta() {  # quello che mettiamo noi in un caricatore: nomi e contenuto, stessi file e ordine di patch_mark() in hmlanathema.py
	local LC_ALL=C p b; b=$(cd "$(dirname "$0")" && pwd)
	for p in "$b"/patches/"${ANATHEMA_REV:0:7}"/*.patch "$b"/intel/chiavetta-intel.sh "$b"/intel/HMLGraficaIntel/* \
		"$b"/intel/memoria-kbl.py "$b"/intel/ioaudiohda-compila.sh "$b"/intel/ioaudiohda-*.patch "$b"/wifi-rete.py \
		"$b"/attesa_grafica.py; do
		[ -f "$p" ] || continue
		printf '%s\n' "${p##*/}"; cat "$p"
	done | sha256sum | cut -c1-16
}
# Il caricatore (BOOTX64.EFI) di una copia è compilato con le correzioni di quando è stata fatta. Se adesso ce n'è una che lo
# cambia lo si ricompila e lo si mette nella copia: da lì lo prendono tutti, con o senza grafica Intel.
patch_nomi() {  # le patch di questa versione, separate da virgole; con «caricatore» solo quelle che lo cambiano
	local LC_ALL=C p n=; for p in "$(cd "$(dirname "$0")" && pwd)/patches/${ANATHEMA_REV:0:7}"/*.patch; do
		[ -f "$p" ] || continue
		[ "${1:-}" != caricatore ] || grep -qs '^+++ b/crates/anathema-xboot/src/' "$p" || continue
		n=$n${n:+,}${p##*/}; done; printf '%s\n' "$n"
}
caricatore_correzioni() {  # l'impronta delle nostre correzioni al caricatore, vuota se non ce ne sono
	local LC_ALL=C p; for p in "$(cd "$(dirname "$0")" && pwd)/patches/${ANATHEMA_REV:0:7}"/*.patch; do
		! grep -qs '^+++ b/crates/anathema-xboot/src/' "$p" || cat "$p"; done | { grep . || true; } | sha256sum | grep -v '^e3b0c442' | cut -c1-16
}
caricatore_stato() {  # base = niente da correggere, corretto, copia = quello della copia, senza le correzioni di adesso
	local c; c=$(caricatore_correzioni) || true
	if [ -z "$c" ]; then echo base; elif [ "$(head -n 1 "$W/m27/caricatore" 2>/dev/null)" = "$c" ]; then echo corretto; else echo copia; fi
}
attrezzi_copia() {  # quello che usano caricatore_metti, caricatore_impronta, caricatori_uguali e attesa_base: va chiamata prima di loro
	local t; for t in mcopy zstd python3; do
		command -v $t >/dev/null || { passo attrezzi-copia apk add --no-cache mtools zstd python3; return; }
	done
}
caricatore_impronta() { MTOOLS_SKIP_CHECK=1 mcopy -n -i "$1" ::/EFI/BOOT/BOOTX64.EFI - | sha256sum | cut -c1-64; }      # IMMAGINE
caricatore_metti() {  # caricatore_metti IMMAGINE...: quello appena compilato, su una copia dell'immagine e poi cambio di nome
	local i vuole; vuole=$(sha256sum <"$T/bin/BOOTX64.EFI" | cut -c1-64)
	for i in "$@"; do
		cp "$i" "$i.tmp" && MTOOLS_SKIP_CHECK=1 mcopy -o -i "$i.tmp" "$T/bin/BOOTX64.EFI" ::/EFI/BOOT/BOOTX64.EFI &&
			[ "$(caricatore_impronta "$i.tmp")" = "$vuole" ] && mv "$i.tmp" "$i" || { rm -f "$i.tmp"; return 1; }
		echo "$(basename "$i"): caricatore con le nostre correzioni (${vuole:0:16})"
	done
	caricatore_segna
}
caricatore_segna() {  # con quali correzioni è compilato il caricatore della copia: impronta e nomi
	{ caricatore_correzioni || echo; patch_nomi caricatore; } >"$W/m27/caricatore"
}
patch_scritte() {  # le patch usate davvero per quello che si scrive sul disco, per la scheda; niente riga se non si sa
	local m=$W/m27
	if grep -qs '^patch=' "$m/intel.txt"; then :; elif [ -f "$m/patch" ]; then echo "patch=$(cat "$m/patch")"; fi
	[ ! -f "$m/caricatore" ] || echo "patch_caricatore=$(sed -n 2p "$m/caricatore")"
}
caricatore_aggiorna() {  # se serve: compila e mette
	[ "$(caricatore_stato)" = copia ] || return 0
	local s=$W/m27/stick; set -- "$s/stick.img"; [ ! -f "$s/stick.img.originale" ] || set -- "$@" "$s/stick.img.originale"
	tenta bash "$0" caricatore && caricatore_metti "$@"
}
attesa_base() {  # l'attesa della grafica anche nella collezione della copia (AMD e grafica non Intel): stesso driver, stesso posto
	local i=$W/m27/stick/stick.img ag r=0; ag=$(cd "$(dirname "$0")" && pwd)/attesa_grafica.py
	! python3 -I "$ag" immagine controlla "$i" || return 0
	cp "$i" "$i.tmp" && python3 -I "$ag" immagine metti "$i.tmp" && mv "$i.tmp" "$i" || { r=$?; rm -f "$i.tmp"; return $r; }
}
caricatori_uguali() {  # la copia e ogni caricatore pronto hanno lo stesso BOOTX64.EFI? Si leggono tutti
	local f n vuole; vuole=$(caricatore_impronta "$W/m27/stick/stick.img") || { echo "il caricatore della copia non si legge"; return 1; }
	[ "$(caricatore_stato)" != copia ] || { echo "il caricatore della copia non ha le nostre correzioni"; return 1; }
	for f in "$W/m27/corredo"/*.img.zst; do
		zstd -dqcf "$f" >"$W/uguali.tmp" && n=$(caricatore_impronta "$W/uguali.tmp") || n=illeggibile
		[ "$n" = "$vuole" ] || { echo "$(basename "$f"): caricatore $n, atteso $vuole"; rm -f "$W/uguali.tmp"; return 1; }
	done
	rm -f "$W/uguali.tmp"; echo "stesso caricatore nella copia e in tutti quelli pronti: $vuole"
}
corredo_voce() { printf '%s' "$HML_MODELLO|$HML_IGPU|$HML_HDMI|$HML_MEMORIA|$HML_RETE|${HML_AUDIO:-}"; }
corredo_fai() {  # un caricatore del corredo; se non riesce lo si segna in «mancanti» (nome e voce) e si va avanti con gli altri
	# dopo due non riusciti niente più attese: la rete non c'entra, e una costruzione sola deve mostrare tutti i problemi
	local prova=tenta n ko; n=$(corredo_nome); ko=$(grep -c . "$D/mancanti" 2>/dev/null) || ko=0
	[ "$ko" -lt 2 ] || prova=env
	if passo "corredo-$n" "$prova" env HML_RICERCA="$INTEL" bash "$INTEL/chiavetta-intel.sh" &&
		zstd -q -10 -T0 "$M/stick/stick.img" -o "$D/$n"; then return 0; fi
	rm -f "${D:?}/$n"; manca "corredo-$n" "$(corredo_voce)"
}
manca() { printf '%s %s\n' "$1" "${2:--}" >>"$D/mancanti"; log "NON RIUSCITO: $1 (si va avanti con il resto, ma il corredo è incompleto)"; }
corredo_segno() { printf '%s' "$ANATHEMA_REV correzioni=$(patch_impronta)"; }
corredo_vale() {  # c'è il caricatore per questa scheda, fatto per questa copia e questa versione?
	local d=$W/m27/corredo
	[ -f "$d/$(corredo_nome)" ] && [ "$(cat "$d/anathema" 2>/dev/null)" = "$(corredo_segno)" ] && cmp -s "$d/target_uuid" "$W/m27/target_uuid"
}
corredo_usa() {  # copia e poi cambio di nome, come chiavetta-intel.sh: mai un caricatore a metà
	local s=$W/m27/stick
	zstd -dqcf "$W/m27/corredo/$(corredo_nome)" >"$s/nuova.tmp" || { rm -f "$s/nuova.tmp"; return 1; }
	if [ ! -f "$s/stick.img.originale" ]; then cp "$s/stick.img" "$s/originale.tmp" && mv "$s/originale.tmp" "$s/stick.img.originale" || return 1; fi
	mv "$s/nuova.tmp" "$s/stick.img" && sync && echo "caricatore già pronto: $(corredo_nome)"
}
spazio() {  # spazio libero, e quanto occupa ogni cartella del lavoro (per tarare la dimensione dell'area)
	{ df -h "$W" | tail -1; du -sh "$W"/m27/* "$W"/m27/deb/* 2>/dev/null | sort -h | tail -12; } \
		| tee -a "$LOGS/spazio.txt" || true
}
# Processori di macOS 27: il passo 70 di Anathema mette cpus=1 negli argomenti di avvio (M27_CPUS=0 lo toglie).
cpu_valore() {  # HML_CPUS ripulito: "" (non impostato), 1, tutti oppure un numero da 2 in su; altro = errore
	case ${HML_CPUS:-} in
	"") ;;
	tutti|all|0) echo tutti ;;
	*[!0-9]*) echo "HML_CPUS sconosciuto: $HML_CPUS (1, tutti o un numero)" >&2; return 1 ;;
	*) local n=$((10#$HML_CPUS)); if [ "$n" = 0 ]; then echo tutti; else echo "$n"; fi ;;
	esac
}
xargs_cpu() {  # xargs_cpu RIGA VALORE: la stessa riga, con cpus= secondo VALORE (1/numero: cpus=N dopo dart=0; tutti: niente)
	printf '%s' "$1" | awk -v v="$2" '{
		put = (v ~ /^[0-9]+$/) ? "cpus=" v : ""; out = ""
		for (i = 1; i <= NF; i++) {
			if ($i ~ /^cpus=[0-9]+$/) continue
			out = out (out == "" ? "" : " ") $i
			if (put != "" && $i == "dart=0") { out = out " " put; put = "" }
		}
		if (put != "") out = out (out == "" ? "" : " ") put
		printf "%s", out
	}'
}
cpu_letto() {  # cpu_letto IMMAGINE[@@OFFSET]: quanti processori chiede \anathema\xargs.txt (il kernel prende il primo cpus=)
	MTOOLS_SKIP_CHECK=1 mcopy -n -i "$1" ::/anathema/xargs.txt - 2>/dev/null | tr -s ' \t\r\n' '\n' \
		| awk -F= '!f && /^cpus=[0-9]+$/ { n = $2 + 0; f = 1 } END { if (NR) print n ? n : "tutti" }'
}
cpu_caricatore() {  # cpu_caricatore IMMAGINE[@@OFFSET]: \anathema\xargs.txt secondo HML_CPUS (niente se non è impostato)
	local v cur new
	v=$(cpu_valore) || return 2
	[ -n "$v" ] || return 0
	cur=$(MTOOLS_SKIP_CHECK=1 mcopy -n -i "$1" ::/anathema/xargs.txt -) || { echo "xargs.txt non letto"; return 1; }
	new=$(xargs_cpu "$cur" "$v")
	if [ "$v" != 1 ]; then   # la riga a un processore resta accanto, per tornarci dalla chiavetta (hana.cpu_back) o a mano
		xargs_cpu "$cur" 1 >"$W/xargs-cpu.tmp"
		MTOOLS_SKIP_CHECK=1 mcopy -o -i "$1" "$W/xargs-cpu.tmp" ::/anathema/xargs-prima.txt || return 1
	fi
	if [ "$new" = "$cur" ]; then echo "processori: già $v"; return 0; fi
	printf '%s' "$new" >"$W/xargs-cpu.tmp"
	MTOOLS_SKIP_CHECK=1 mcopy -o -i "$1" "$W/xargs-cpu.tmp" ::/anathema/xargs.txt || return 1
	[ "$(MTOOLS_SKIP_CHECK=1 mcopy -n -i "$1" ::/anathema/xargs.txt -)" = "$new" ] || { echo "xargs.txt riletto diverso"; return 1; }
	rm -f "$W/xargs-cpu.tmp"
	echo "processori: $v"; echo "xargs.txt: $new"
}
tenta() {  # tenta comando...: per i passi che scaricano da Apple; un errore di rete passeggero non ferma tutto
	local n
	for n in 1 2 3; do
		"$@" && return 0
		[ $n = 3 ] && return 1
		echo "tentativo $n non riuscito: riprovo tra $((n * 60)) secondi"; sleep $((n * 60))
	done
}

# --------------------------------------------------------------------------- copia personale
if [ "$FASE" = importa ]; then
	TIPO=${2:?serve il tipo: risultato o programmi}; FILE=${3:?serve il file della copia}
	[ -n "${HML_CHIAVE:-}" ] || { echo "manca la password (HML_CHIAVE)"; exit 2; }
	for t in python3 openssl zstd curl; do
		command -v $t >/dev/null || { passo importa-pacchetti apk add --no-cache python3 openssl zstd tar curl efibootmgr; break; }
	done
	SCARICATA=""
	case $FILE in
	http://*|https://*)
		risolvi() {  # un link accorciato (tinyurl, is.gd...): segue i rimandi, fino a 5, senza scaricare nulla
			local u=$1 n r
			for n in 1 2 3 4 5; do
				case $u in https://drive.google.com/*|https://docs.google.com/*|https://drive.usercontent.google.com/*) break ;; esac
				r=$(curl -sS -o /dev/null -I --max-time 30 -w '%{redirect_url}' "$u" 2>/dev/null) || break
				[ -n "$r" ] || break
				u=$r
			done
			printf '%s' "$u"
		}
		URL=$(risolvi "$FILE"); [ "$URL" = "$FILE" ] || log "il link porta a: ${URL%%\?*}"
		nome=${URL%%[?#]*}; nome=${nome##*/}; [ -n "$nome" ] || nome=copia
		# Google Drive: il link di condivisione non porta al file; dall'identificativo si chiede il download
		DRIVE=$(printf '%s' "$URL" | python3 -I -c 'import re, sys
u = sys.stdin.read()
if re.match(r"https://(drive|docs)\.google\.com/|https://drive\.usercontent\.google\.com/", u):
    m = re.search(r"/file/d/([\w-]{10,})", u) or re.search(r"[?&]id=([\w-]{10,})", u)
    print(m.group(1) if m else "")')
		[ -n "$DRIVE" ] && nome=drive-$DRIVE
		mkdir -p "$W/scaricata"; FILE=$W/scaricata/$nome; SCARICATA=$FILE
		if [ -f "$FILE.completo" ]; then
			log "copia già scaricata: $nome"
		else
			drive_link() {  # l'indirizzo vero del file su Google Drive (anche oltre la pagina «controllo antivirus»)
				HML_DRIVE_ID=$DRIVE python3 -I - <<'PY'
import html, os, re, sys, urllib.parse, urllib.request
base = os.environ.get("HML_DRIVE_BASE", "https://drive.usercontent.google.com/download")
url = base + "?" + urllib.parse.urlencode({"id": os.environ["HML_DRIVE_ID"], "export": "download", "confirm": "t"})
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 HackMate-Live"})
with urllib.request.urlopen(req, timeout=60) as r:
    if "text/html" not in r.headers.get("Content-Type", ""):
        print(r.geturl())          # è già il file
        sys.exit(0)
    page = r.read(500000).decode("utf-8", "replace")
form = re.search(r'<form[^>]*id="download-form"[^>]*action="([^"]+)"', page)
if not form:
    sys.exit("Google Drive non dà il file: va condiviso con «Chiunque abbia il link»")
fields = {}
for tag in re.findall(r"<input[^>]*>", page):
    name, value = re.search(r'name="([^"]*)"', tag), re.search(r'value="([^"]*)"', tag)
    if name and 'type="hidden"' in tag:
        fields[name.group(1)] = html.unescape(value.group(1)) if value else ""
print(html.unescape(form.group(1)) + "?" + urllib.parse.urlencode(fields))
PY
			}
			scarica() {  # riprende da dove era arrivato; ogni 30 secondi dice quanto ha scaricato
				if [ -n "$DRIVE" ]; then URL=$(drive_link) || return 1; fi
				curl -fsSL --retry 5 --retry-delay 10 --connect-timeout 30 -C - -D "$FILE.testate" -o "$FILE" "$URL" & local pid=$! n=0
				while kill -0 $pid 2>/dev/null; do   # controlla spesso, scrive ogni 30 secondi
					sleep 2; n=$((n + 1))
					[ $((n % 15)) = 0 ] && echo "scaricati $(du -h "$FILE" 2>/dev/null | cut -f1)" >&3
				done
				wait $pid
			}
			# un file di Drive non condiviso non diventa condiviso riprovando: lo si dice subito
			if [ -n "$DRIVE" ] && ! drive_link >/dev/null; then
				printf '%-28s %s  %4d min\n' importa-download "ERRORE 8" 0 >>"$LOGS/riepilogo.txt"; exit 4
			fi
			passo importa-download tenta scarica || { echo "il download non è riuscito"; exit 4; }
			if head -c 1024 "$FILE" | grep -qi '<html\|<!doctype'; then
				rm -f "${FILE:?}" "${FILE:?}.testate"; echo "il link porta a una pagina web, non direttamente al file"
				printf '%-28s %s  %4d min\n' importa-download "ERRORE 9" 0 >>"$LOGS/riepilogo.txt"; exit 4
			fi
			: >"$FILE.completo"
		fi ;;
	*) [ -f "$FILE" ] || { echo "non trovo $FILE"; exit 2; } ;;
	esac
	leggi() {  # il file cifrato, anche dentro lo .zip che GitHub dà da scaricare (zip64, senza compressione)
		case $(head -c 2 "$FILE") in
		PK) python3 -I -c 'import sys, zipfile, shutil
z = zipfile.ZipFile(sys.argv[1]); n = [i for i in z.namelist() if i.endswith(".aes")]
if len(n) != 1: sys.exit("nello zip non trovo un solo file .aes: %s" % n)
shutil.copyfileobj(z.open(n[0]), sys.stdout.buffer, 1 << 20)' "$FILE" ;;
		*) cat "$FILE" ;;
		esac
	}
	nome_vero() {  # il nome che dà il sito (Google Drive non lo mette nell'indirizzo), altrimenti quello del file
		local n=
		[ -z "$SCARICATA" ] || n=$(tr -d '\r' 2>/dev/null <"$FILE.testate" \
			| sed -n 's/^[Cc]ontent-[Dd]isposition:.*filename="\{0,1\}\([^";]*\).*/\1/p' | tail -n 1) || n=
		printf '%s\n' "${n:-${FILE##*/}}"
	}
	copia_rev() {  # le 7 cifre nel nome anathema-risultato-XXXXXXX.tar.zst.aes, anche dentro lo .zip
		{ case $(head -c 2 "$FILE") in
		PK) python3 -I -c 'import sys, zipfile; print("\n".join(zipfile.ZipFile(sys.argv[1]).namelist()))' "$FILE" ;;
		*) nome_vero ;;
		esac; } | sed -n 's/^\(.*\/\)\{0,1\}anathema-risultato-\([0-9a-f]\{7\}\)\.tar\.zst\.aes$/\2/p' | head -n 1
	}
	# stessi parametri della prova su GitHub: AES-256-CBC, PBKDF2 con 200000 iterazioni
	apri() { leggi | openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:HML_CHIAVE | zstd -d -q; }
	M=$W/m27; N=$W/importa.tmp
	rm -rf "$N"; mkdir -p "$N" "$M"
	case $TIPO in
	risultato)
		importa() { apri | tar -x -C "$N" && [ -f "$N/deb/pipe273.target.qcow2" ] && [ -f "$N/stick/stick.img" ]; }
		passo importa-copia importa || { rm -rf "$N"; echo "la copia non si apre: password sbagliata o file incompleto"; exit 3; }
		# con quale versione di Anathema è fatta: la scrive anathema-prova nella copia, prima c'era solo nel nome del file.
		# Una copia sbagliata non prende il posto di quella che c'è già; se è stata scaricata va riscaricata.
		[ -s "$N/copia-rev" ] || copia_rev >"$N/copia-rev" || true
		passo copia-versione copia_giusta "$N" || {
			rm -rf "$N"; [ -z "$SCARICATA" ] || rm -f "$SCARICATA" "$SCARICATA.completo" "$SCARICATA.testate"; exit 8; }
		mkdir -p "$M/deb" "$M/stick" "$M/credentials"
		# un caricatore con i driver Intel fatto per la copia di prima non vale per questa
		rm -rf "$M/stick/stick.img.originale" "$M/intel.txt" "$M/gl"
		mv -f "$N/deb/pipe273.target.qcow2" "$M/deb/"; mv -f "$N/stick/stick.img" "$M/stick/"
		[ -f "$N/target_uuid" ] && mv -f "$N/target_uuid" "$M/"
		# la lista di fiducia (trust cache) del volume, dal main di Anathema d7a1104 in poi: senza, il passo 70 di quelle
		# versioni non rifà il caricatore (fase intel). Una lista rimasta da un'altra copia non vale per questa.
		rm -f "$M/trustcache.bin" "$M/trustcache.tsv"
		[ -f "$N/trustcache.bin" ] && mv -f "$N/trustcache.bin" "$M/"
		mv -f "$N/copia-rev" "$M/"
		# con quali nostre correzioni è stata fatta questa copia, se lo dice
		for f in caricatore patch; do rm -f "$M/$f"; [ ! -f "$N/$f" ] || mv -f "$N/$f" "$M/"; done
		for f in user password; do [ -f "$N/credentials/$f" ] && mv -f "$N/credentials/$f" "$M/credentials/"; done
		chmod 600 "$M/credentials/password" 2>/dev/null || true ;;
	programmi)
		importa() { apri | tar -x -C "$N" ./aot && [ -s "$N/aot/list.tsv" ]; }
		passo importa-copia importa || { rm -rf "$N"; echo "la copia non si apre: password sbagliata o file incompleto"; exit 3; }
		rm -rf "$W/copia"; mkdir -p "$W/copia"; mv "$N/aot" "$W/copia/aot"
		log "programmi ricompilati pronti: $(wc -l < "$W/copia/aot/list.tsv"); la costruzione salterà il passo 40" ;;
	*) echo "tipo sconosciuto: $TIPO"; exit 2 ;;
	esac
	rm -rf "$N"
	# il file scaricato non serve più (se la password era sbagliata resta, per riprovare senza riscaricarlo)
	[ -n "$SCARICATA" ] && rm -f "$SCARICATA" "$SCARICATA.completo" "$SCARICATA.testate"
	log "fatto: copia importata ($TIPO)"
	exit 0
fi

# --------------------------------------------------------------------------- scrittura del disco USB
# Il passo 82 ha fatto il disco completo (GPT: p1 EFI 200 MiB a LBA 40, p2 APFS con il sistema installato),
# il passo 70 l'immagine EFI con il caricatore e boot-uuid = volume di quel disco. Qui: disco -> USB, poi i
# file del caricatore nella sua partizione EFI (mtools all'offset di p1, senza montare nulla).
if [ "$FASE" = scrivi ]; then
	DEV=${2:?serve il disco di destinazione, es. /dev/sdb}
	M=$W/m27; DISK=$M/deb/pipe273.target.qcow2; STICK=$M/stick/stick.img
	# HML_ACCESSO=base o scelta: la password per entrare in macOS è la prima riga di stdin (mai negli argomenti, nelle
	# variabili dei programmi o nei registri). Vuoto: sul disco resta quella della copia.
	ACCESSO=; export -n ACCESSO
	case ${HML_ACCESSO:-} in '') ;; base|scelta) IFS= read -r ACCESSO || true ;; *) echo "HML_ACCESSO: base, scelta o vuoto"; exit 2 ;; esac
	[ ! -f "$DISK" ] || copia_ferma     # prima di toccare il disco scelto
	[ -b "$DEV" ] || { echo "$DEV non è un disco"; exit 2; }
	# dove: «intero» cancella tutto il disco (come sempre); «libero» e «partizione» lasciano le altre partizioni come sono
	DOVE=${HML_DOVE:-intero}
	case $DOVE in intero|libero|partizione) ;; *) echo "HML_DOVE: intero, libero o partizione"; exit 2 ;; esac
	# dopo una copia personale importata la costruzione non c'è stata: gli attrezzi vanno installati qui
	for t in qemu-img sgdisk mcopy python3 blockdev mkfs.vfat; do
		command -v $t >/dev/null || { passo usb-pacchetti apk add --no-cache qemu-img sgdisk mtools python3 util-linux efibootmgr dosfstools; break; }
	done
	[ -f "$DISK" ] && [ -f "$STICK" ] || { echo "manca il disco costruito ($DISK) o il caricatore ($STICK)"; exit 2; }
	need=$(qemu-img info --output=json "$DISK" | python3 -c 'import json,sys; print(json.load(sys.stdin)["virtual-size"])')
	have=$(blockdev --getsize64 "$DEV")
	[ "$DOVE" != intero ] || [ "$have" -ge "$need" ] || { echo "$DEV è troppo piccolo: servono $need byte, ne ha $have"; exit 2; }
	disco_giusto() {  # quello che l'utente ha visto e confermato: un nome (sdb) può passare a un altro disco
		local m s
		s=$(blockdev --getsize64 "$DEV") || return 1
		m=$(cat "/sys/block/${DEV##*/}/device/model" 2>/dev/null | tr -s ' \t\n' ' ' | sed 's/^ //; s/ $//')
		if [ "$s" = "$HML_DISCO_MISURA" ] && [ "$m" = "${HML_DISCO_MODELLO:-}" ]; then echo "$DEV: è il disco scelto"; return 0; fi
		echo "$DEV non è più il disco scelto: atteso «${HML_DISCO_MODELLO:-}» da $HML_DISCO_MISURA byte, trovato «$m» da $s."
		echo "Non è stato scritto niente: torna alla guida e scegli di nuovo il disco."; return 1
	}
	passo usb-attesa attesa_base || log "ATTENZIONE: attesa della grafica NON corretta: aprendo un programma lo schermo può fermarsi 10 secondi"
	if [ -n "${HML_DISCO_MISURA:-}" ]; then passo usb-controllo disco_giusto || exit 2; fi   # subito prima di scrivere
	gl_scritto=0; rm -f "$M/scritto.txt" "$M/nel-volume.txt" "$M/accanto.txt"
	# ESP_OFF: dove comincia la partizione EFI con il caricatore (byte, per mtools); M27_PARTE: il numero della partizione
	# con macOS 27 (vuoto = la cerca volume_m27 fra le prime); ESP_N e CARICATORE: per la voce di avvio
	ESP_OFF=20480 M27_PARTE= ESP_N=1 CARICATORE='\EFI\BOOT\BOOTX64.EFI'
	rm -rf "$W/esp" && mkdir -p "$W/esp"
	if [ "$DOVE" = intero ]; then
		passo usb-disco qemu-img convert -p -O raw "$DISK" "$DEV"
		passo usb-gpt bash -c "sgdisk -e '$DEV' && sync && blockdev --rereadpt '$DEV' || true"
		passo usb-caricatore bash -c "export MTOOLS_SKIP_CHECK=1; cd '$W/esp' && mcopy -s -n -i '$STICK' ::/EFI ::/anathema . && \
			mcopy -s -o -i '$DEV@@20480' EFI anathema ::/ && mdir -i '$DEV@@20480' ::/EFI/BOOT"
	else
		passo usb-accanto-file bash -c "export MTOOLS_SKIP_CHECK=1; cd '$W/esp' && mcopy -s -n -i '$STICK' ::/EFI ::/anathema ." || exit 2
		passo usb-accanto-piano accanto_prepara "$DEV" "$DISK" "$W/esp" || { echo "Non è stato scritto niente: il disco è come prima."; exit 2; }
		accanto_variabili "$W/esp" || exit 2
		TABELLA=$W/tabelle/prima-$(date -u +%Y%m%d-%H%M%S)-${DEV##*/}.gpt
		passo usb-accanto-tabella accanto_tabella "$DEV" "$TABELLA" || { echo "Non è stato scritto niente: il disco è come prima."; exit 2; }
		if ! passo usb-accanto-partizioni accanto_partizioni "$DEV"; then
			echo "Le partizioni non sono come dovevano. Per rimettere la tabella di prima: sgdisk --load-backup=$TABELLA $DEV"; exit 2
		fi
		{ echo "dove=$DOVE"; echo "tabella=$TABELLA"; echo "apfs=$ACC_APFS_N"; echo "esp=$ACC_ESP_N"; echo "esp_nuova=$ACC_ESP_NUOVA"
			echo "cancellata=$ACC_CANCELLA"; echo "caricatore=$CARICATORE"; } >"$M/accanto.txt"
		rimetti="Le altre partizioni non sono state toccate. Per togliere quelle nuove e rimettere la tabella di prima: sgdisk --load-backup=$TABELLA $DEV"
		passo usb-disco accanto_copia "$DEV" "$DISK" || { echo "$rimetti"; exit 2; }
		passo usb-caricatore accanto_esp "$DEV" "$W/esp" || { echo "$rimetti"; exit 2; }
		MTOOLS_SKIP_CHECK=1 mcopy -o -i "$DEV@@$ESP_OFF" "$TABELLA" ::/anathema/tabella-prima.gpt 2>/dev/null || true
	fi
	# processori (HML_CPUS, sperimentale): solo sul disco appena scritto, la copia resta com'è
	if [ -n "${HML_CPUS:-}" ]; then
		passo usb-processori cpu_caricatore "$DEV@@$ESP_OFF" || { echo "processori non cambiati: il disco parte con quelli di prima"; }
	fi
	cpu_scritto=$(cpu_letto "$DEV@@$ESP_OFF") || cpu_scritto=
	# porte USB (usbmap.txt): solo per le schede madri che usb-porte.py conosce, le altre restano alla scelta del caricatore
	if python3 -I "$(cd "$(dirname "$0")" && pwd)/usb-porte.py" >"$W/usbmap.txt"; then
		passo usb-porte bash -c "MTOOLS_SKIP_CHECK=1 mcopy -o -i '$DEV@@$ESP_OFF' '$W/usbmap.txt' ::/anathema/usbmap.txt" \
			|| echo "usbmap.txt non scritto: le porte USB le sceglie il caricatore"
	fi
	sync
	# il nome e la password del Wi-Fi vanno solo qui, nel disco appena scritto: l'area di lavoro può essere la chiavetta.
	# itlwm (rete=wifi) li legge dal suo Info.plist nella collezione, il driver di Anathema (rete=anawifi) dagli
	# argomenti di avvio (\anathema\xargs.txt)
	if [ -n "${HML_WIFI_SSID:-}" ]; then
		wifi_script=wifi-rete.py
		grep -qx 'rete=anawifi' "$M/intel.txt" 2>/dev/null && wifi_script=wifi-anathema.py
		passo usb-wifi python3 -I "$(cd "$(dirname "$0")" && pwd)/$wifi_script" disco "$DEV@@$ESP_OFF" \
			|| { echo "rete Wi-Fi non aggiunta: riscrivi il disco, anche senza rete"; exit 7; }
		sync
	fi
	# Metal (fase intel con HML_METAL=1): i pezzi vanno nel disco appena scritto, non nella copia, così senza Metal basta
	# riscriverlo. Prima si controlla che la cache di macOS sia quella attesa: se non lo è non si tocca niente.
	if grep -qx 'metal=1' "$M/intel.txt" 2>/dev/null; then
		passo usb-metal metal_disco "$DEV" "$(cd "$(dirname "$0")" && pwd)/intel" || { echo "Metal non aggiunto: riscrivi il disco, oppure togli Metal da «Driver Intel» e riscrivilo"; exit 6; }
	fi
	# OpenGL accelerato Intel (facoltativo, preparato dal passo «Driver Intel»): nel volume di macOS 27 appena scritto.
	# Se non riesce macOS 27 parte lo stesso, senza.
	if grep -qx 'opengl=1' "$M/intel.txt" 2>/dev/null && [ -f "$(dirname "$0")/intel/opengl-intel.sh" ]; then
		passo usb-opengl bash "$(dirname "$0")/intel/opengl-intel.sh" installa "$DEV" && gl_scritto=1 \
			|| log "OpenGL accelerato Intel non copiato: macOS 27 resta senza"
		[ "$gl_scritto" = 0 ] || (cd "$M/gl/radice" && find . -type f | sed 's|^\.||' | LC_ALL=C sort) | nel_volume opengl messo "$M/gl/radice"
		sync
	fi
	# disco intero: macOS si allarga da solo a tutto il disco al primo avvio (se non riesce, il disco parte lo stesso)
	rm -f "$M/disco-intero.txt"
	if [ "${HML_DISCO_INTERO:-1}" != 0 ]; then
		passo usb-disco-intero disco_intero "$DEV" || echo "disco intero non preparato: macOS parte con circa 36 GB"
	fi
	# la password per entrare in macOS (accesso-macos.py): se non si riesce a metterla vale quella della copia, e la guida lo dice.
	# Prima delle aggiunte: fra loro c'è chi scrive sul disco quale password vale (HML_ACCESSO=base, scelta o copia, mai la password)
	accesso=copia
	if [ -n "${HML_ACCESSO:-}" ]; then
		esito=0; passo usb-password accesso_disco "$DEV" || esito=$?
		ACCESSO=
		case $esito in 0) accesso=$HML_ACCESSO ;; 1) ;; *) accesso=incerta-$HML_ACCESSO ;; esac      # incerta: la guida le mostra tutte e due
		# rimasta (o forse rimasta) quella della copia: chi legge deve saperlo, perché non può provarla
		if [ $accesso != "$HML_ACCESSO" ]; then
			for nome in "$(dirname "$0")"/nel-disco/*/radice/usr/local/hackmate/*.conf; do
				[ ! -f "$nome" ] || sed -i "s/^HML_ACCESSO=.*/HML_ACCESSO='copia'/" "$nome"
			done
		fi
	fi
	# lingua, fuso e tastiera italiani, di base: solo la guida in inglese (o un'altra tastiera) dice «no». Se non riesce
	# macOS parte in inglese (italiano-macos.py)
	lingua=${HML_MACOS_LINGUA:-it} tastiera=${HML_MACOS_TASTIERA:-it}
	if [ "$lingua$tastiera" != nono ]; then
		if ! passo usb-italiano italiano_disco "$DEV" "$lingua" "$tastiera"; then lingua=no tastiera=no
			echo "impostazioni italiane non messe: macOS parte in inglese, con la tastiera americana"
		fi
	fi
	# le aggiunte della live al sistema installato (HML_NEL_DISCO, vedi nel_disco); il rimedio del Cestino c'è sempre
	aggiunte=
	for nome in cestino ${HML_NEL_DISCO:-}; do
		if passo "usb-aggiunta-$nome" nel_disco "$DEV" "$nome"; then aggiunte="$aggiunte${aggiunte:+,}$nome"
		else echo "«$nome» non messo nel disco: macOS parte lo stesso, senza"; fi
	done
	# su un disco interno (SSD, NVMe, SATA) anche una voce nel menu di avvio del PC; una chiavetta USB si avvia comunque
	# dalla voce UEFI del disco. Se non si riesce, il disco resta avviabile dal menu di avvio del firmware.
	# accanto agli altri sistemi la voce c'è anche su un disco USB (il caricatore non sta in \EFI\BOOT), ma in fondo all'ordine
	if { [ "$DOVE" != intero ] || [ "$(lsblk -dno TRAN "$DEV" 2>/dev/null | tr -d ' ')" != usb ]; } && [ -d /sys/firmware/efi ]; then
		command -v efibootmgr >/dev/null || apk add -q --no-cache efibootmgr >/dev/null 2>&1 || true
		if [ -d /sys/firmware/efi/efivars ] && ! mountpoint -q /sys/firmware/efi/efivars; then
			mount -t efivarfs efivarfs /sys/firmware/efi/efivars 2>/dev/null || true
		fi
		if [ "$DOVE" != intero ]; then
			passo usb-voce accanto_voce "$DEV" || log "voce di avvio non aggiunta: si sceglie dal menu di avvio del PC (il disco, poi \anathema\BOOTX64.EFI)"
		elif efibootmgr -c -d "$DEV" -p 1 -L "macOS 27 Golden Gate" -l '\EFI\BOOT\BOOTX64.EFI' >/dev/null 2>&1; then
			log "voce di avvio «macOS 27 Golden Gate» aggiunta"
		else
			log "voce di avvio non aggiunta: si sceglie il disco dal menu di avvio del PC"
		fi
	fi
	# che cosa c'è davvero su questo disco: la guida lo dice alla fine (hmlanathema.written_drivers)
	{ echo "disco=$DEV"; grep -vE '^(opengl|attesa)=' "$M/intel.txt" 2>/dev/null || true; echo "opengl=$gl_scritto"
		attesa=$(python3 -I "$(dirname "$0")/attesa_grafica.py" immagine stato "$DEV@@$ESP_OFF" 2>/dev/null) || true; echo "attesa=${attesa:-sconosciuta}"      # riletta dal disco
		echo "aggiunte=$aggiunte"; echo "processori=$cpu_scritto"; echo "accesso=$accesso"; echo "lingua=$lingua"; echo "tastiera=$tastiera"; echo "caricatore=$(caricatore_stato)"; patch_scritte; } >"$M/scritto.txt"
	# lo stesso, con le versioni e l'elenco dei file, resta anche sul disco: serve per aggiornarlo senza reinstallare
	if passo usb-installato env HML_ESP="$W/esp" HML_CORREZIONI="$(patch_impronta)" python3 -I "$(cd "$(dirname "$0")" && pwd)/installato.py" scrivi "$DEV@@$ESP_OFF" "$M"
	then echo "installato=1" >>"$M/scritto.txt"
	else echo "hackmate-installato.json non scritto: macOS parte lo stesso, ma quel disco non si potrà aggiornare senza reinstallare"
		echo "installato=0" >>"$M/scritto.txt"; fi
	sync
	log "fatto: disco scritto su $DEV"
	exit 0
fi

# --------------------------------------------------------------------------- i file dentro un macOS 27 già installato
volume_elenco() {  # l'elenco dei file di sistema della copia, in $E/volume.tsv.zst: lo si rifà solo se la copia è cambiata
	local segno; segno=$(stat -c '%s %Y' "$DISK") || return 1
	E=$M; if [ -s "$E/volume.tsv.zst" ] && [ "$(cat "$E/volume.di" 2>/dev/null)" = "$segno" ]; then echo "elenco già pronto"; return 0; fi
	[ -w "$M" ] || E=$(dirname "$NBD")      # la copia si può aprire in sola lettura
	echo "faccio l'elenco dei file di questa copia (qualche minuto)..."
	rm -f "$E/volume.di"
	"$am" fsmanifest "nbd:$NBD@$NBD_APFS" --snapshot live --full 1 --under "$(python3 -I "$QUI/aggiorna_volume.py" cartelle)" | zstd -q -T0 -5 -o "$E/volume.tsv.zst.tmp" -f \
		&& mv "$E/volume.tsv.zst.tmp" "$E/volume.tsv.zst" && printf '%s\n' "$segno" >"$E/volume.di"
}
volume_nbd() {  # il disco della copia (qcow2), in sola lettura, per anathema-media
	NBD=$(mktemp -d /tmp/hml-volume.XXXXXX)/s; local n
	qemu-nbd -r -t -e 4 -f qcow2 -k "$NBD" "$DISK" & NBD_PID=$!
	trap 'kill $NBD_PID 2>/dev/null || true; rm -rf "$(dirname "$NBD")"' EXIT
	for n in $(seq 100); do [ ! -S "$NBD" ] || return 0; kill -0 $NBD_PID 2>/dev/null || break; sleep 0.1; done
	echo "ERRORE: la copia non si apre"; return 1
}
if [ "$FASE" = volume ]; then
	AZIONE=${2:?serve che cosa fare} DEV=${3:-}
	M=$W/m27; DISK=$M/deb/pipe273.target.qcow2; QUI=$(cd "$(dirname "$0")" && pwd); NBD_APFS=209735680      # p2 del passo 82
	case $AZIONE in elenco) ;; stato|prepara|scambia|torna|pulisci) [ -b "$DEV" ] || [ "${HML_DISCO_FILE:-0}" = 1 ] || { echo "ERRORE: $DEV non è un disco"; exit 2; } ;; *) echo "volume: elenco, stato, prepara, scambia, torna o pulisci"; exit 2 ;; esac
	am=$W/metal/anathema-media
	[ -x "$am" ] && "$am" apfs-edit --help 2>&1 | grep -q ' exchange ' || { echo "NO: questa chiavetta non ha l'attrezzo per farlo: serve la chiavetta completa dell'ultima versione."; exit 3; }
	for t in qemu-nbd zstd python3; do
		command -v $t >/dev/null || { apk add -q --no-cache qemu-img zstd python3 || { echo "ERRORE: manca $t"; exit 1; }; break; }
	done
	export ANATHEMA_MEDIA=$am; esito=0; altro=()
	case $AZIONE in
	elenco) volume_nbd && volume_elenco || esito=1 ;;
	prepara)
		[ -f "$DISK" ] || { echo "NO: su questa chiavetta non c'è macOS 27: serve la chiavetta completa."; exit 3; }
		copia_ferma; volume_nbd && volume_elenco || { echo "ERRORE: l'elenco dei file non riesce"; exit 1; }
		# Metal: se quel macOS ce l'ha, ce l'hanno anche i file nuovi
		if dove=$(python3 -I "$QUI/aggiorna_volume.py" dove "$DEV") && "$am" apfs-edit "$dove" --volume M27 stat /usr/lib/HMLMetalAdattatore.dylib >/dev/null 2>&1; then
			[ -f "$W/metal/.pronto" ] || { echo "NO: quel macOS 27 ha la grafica Metal e questa chiavetta no."; exit 3; }
			altro=(--metal "$W/metal" --intel "$QUI/intel")
		fi
		python3 -I "$QUI/aggiorna_volume.py" prepara "$DEV" --elenco "$E/volume.tsv.zst" --sorgente "nbd:$NBD@$NBD_APFS" "${altro[@]}" || esito=$? ;;
	*) python3 -I "$QUI/aggiorna_volume.py" "$AZIONE" "$DEV" || esito=$? ;;
	esac
	sync; [ $esito != 0 ] || echo "FATTO: $AZIONE"
	exit $esito
fi

# --------------------------------------------------------------------------- driver grafici Intel
if [ "$FASE" = corredo ]; then
	[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "per i driver Intel vanno accettate le licenze Apple (LICENZE_APPLE=AGREE)"; exit 3; }
	M=$W/m27; INTEL=$(cd "$(dirname "$0")" && pwd)/intel; D=$M/corredo
	[ -f "$M/stick/stick.img" ] && [ -f "$M/target_uuid" ] || { echo "manca una copia pronta (stick.img e target_uuid)"; exit 2; }
	copia_ferma
	# HML_AUDIO: un driver audio solo (lo controlla chiavetta-intel.sh: qui ci si ferma prima di cominciare)
	case $(audio_nome) in ""|ioaudiohda|anathemahda) ;; *) echo "HML_AUDIO per il corredo: ioaudiohda, anathemahda o 1 (uno solo), oppure vuoto"; exit 3 ;; esac
	attrezzi_copia || exit 9
	rm -rf "$D"; mkdir -p "$D"
	mapfile -t varianti < <(corredo_varianti)
	passo corredo-caricatore caricatore_aggiorna || exit 9      # prima di tutti: ognuno prende quello della copia
	AUDIO_CORREDO=$(audio_nome); unset HML_IOAUDIOHDA_KEXT
	export HML_ATTESA_OBBLIGATORIA=1      # caricatori per tutti: senza la correzione dell'attesa della grafica ci si ferma
	for v in "${varianti[@]}"; do
		IFS='|' read -r HML_MODELLO HML_IGPU HML_HDMI HML_MEMORIA <<<"$v"
		reti="0 1"; [ "$HML_IGPU" != 59160000 ] || reti="0 1 wifi"      # il Wi-Fi Intel solo per i portatili
		for HML_RETE in $reti; do
			for HML_AUDIO in "" ${AUDIO_CORREDO}; do                     # senza audio sempre; con, se chiesto
				export HML_MODELLO HML_IGPU HML_HDMI HML_MEMORIA HML_RETE HML_AUDIO
				corredo_fai
				# IOAudioHDA si compila al primo giro; dopo si riusa (chiavetta-intel.sh lo lascia in /work/terzi)
				[ "$HML_AUDIO" != ioaudiohda ] || [ ! -f /work/terzi/IOAudioHDA.kext/Contents/MacOS/IOAudioHDA ] || export HML_IOAUDIOHDA_KEXT=/work/terzi/IOAudioHDA.kext
			done
		done
	done
	# HML_CORREDO_PIU: caricatori in più, uno per voce «modello|piattaforma|hdmi|memoria|rete|audio» separate da spazi
	# (per esempio «skl|59120000|CD||re|ioaudiohda»: un PC fisso con la rete Realtek e l'audio), per le combinazioni di
	# rete (re, alc) e audio che la guida sceglie da sola su un PC preciso e che le varianti di sopra non hanno.
	for v in ${HML_CORREDO_PIU:-}; do
		IFS='|' read -r HML_MODELLO HML_IGPU HML_HDMI HML_MEMORIA HML_RETE HML_AUDIO <<<"$v"
		HML_RETE=${HML_RETE:-0}
		export HML_MODELLO HML_IGPU HML_HDMI HML_MEMORIA HML_RETE HML_AUDIO
		[ -f "$D/$(corredo_nome)" ] && continue
		[ "$(audio_nome)" != ioaudiohda ] || [ ! -f /work/terzi/IOAudioHDA.kext/Contents/MacOS/IOAudioHDA ] \
			|| export HML_IOAUDIOHDA_KEXT=/work/terzi/IOAudioHDA.kext
		corredo_fai
	done
	[ ! -f "$M/stick/stick.img.originale" ] || mv -f "$M/stick/stick.img.originale" "$M/stick/stick.img"   # la copia resta com'era: il driver si sceglie sul PC
	passo corredo-attesa attesa_base || manca corredo-attesa      # la copia serve com'è a chi non ha la grafica Intel
	passo corredo-uguali caricatori_uguali || manca corredo-uguali
	passo metal-pezzi con_metal || manca metal-pezzi
	cp "$M/target_uuid" "$D/target_uuid"; corredo_segno >"$D/anathema"   # per ultimi: senza, il corredo non vale
	du -sh "$D"
	if [ -s "$D/mancanti" ]; then      # la chiavetta completa si ferma prima di fare l'immagine (chiavetta-completa.yml)
		log "corredo INCOMPLETO: $(ls "$D" | grep -c zst) caricatori, non riusciti:"; sed 's/^/corredo-mancante: /' "$D/mancanti"; exit 5
	fi
	log "fatto: corredo con $(ls "$D" | grep -c zst) caricatori e i pezzi Metal"
	exit 0
fi

if [ "$FASE" = intel ]; then
	M=$W/m27
	[ ! -f "$M/stick/stick.img" ] || copia_ferma     # prima di chiedere le licenze: con un'altra versione non servono
	[ "${LICENZE_APPLE:-}" = AGREE ] || corredo_vale || { echo "per i driver Intel vanno accettate le licenze Apple (LICENZE_APPLE=AGREE)"; exit 3; }
	INTEL=$(cd "$(dirname "$0")" && pwd)/intel
	[ -f "$INTEL/chiavetta-intel.sh" ] || { echo "in questa live mancano i driver Intel ($INTEL)"; exit 2; }
	case $(audio_nome) in ""|ioaudiohda|anathemahda|gfxhda) ;; *)
		echo "HML_AUDIO: ioaudiohda (IOAudioHDA, analogico e HDMI) oppure anathemahda o 1 (AnathemaHDA, solo analogico):"
		echo "uno solo, perché tutti e due vogliono lo stesso controller audio"; exit 3 ;; esac
	[ -f "$M/stick/stick.img" ] && [ -f "$M/target_uuid" ] || { echo "manca una copia pronta (stick.img e target_uuid)"; exit 2; }
	case ${HML_PORTATILE:-} in ''|0|1) ;; *) echo "HML_PORTATILE: vuoto (da solo), 0 o 1"; exit 3 ;; esac
	case ${HML_RETE:-0} in 0|1|re|alc|wifi|anawifi) ;; *) echo "HML_RETE: 0, 1 (Intel), re (Realtek), alc (Killer/Atheros), wifi (adattatori USB e Wi-Fi Intel con itlwm) o anawifi (Wi-Fi Intel con il driver di Anathema)"; exit 3 ;; esac
	con_titoli() {  # il registro completo va in logs/PASSO.log; i titoli dei pezzi anche in quello principale
		HML_RICERCA=$INTEL bash "$@" 2>&1 | while IFS= read -r riga; do
			printf '%s\n' "$riga"
			case $riga in "=== ["*) printf '  %s\n' "${riga#*] }" >&3 ;; esac
		done
	}
	con_driver() {  # dal corredo della chiavetta completa se c'è, altrimenti costruito qui
		if corredo_vale; then corredo_usa; return; fi
		caricatore_aggiorna || { rm -f "$W/m27/stick"/*.tmp; log "ATTENZIONE: caricatore non rifatto, resta quello della copia" >&3; }
		con_titoli "$INTEL/chiavetta-intel.sh"
	}
	attrezzi_copia || log "ATTENZIONE: mancano mtools, zstd o python3 e non si riesce a installarli"
	passo intel-driver con_driver || { echo "driver Intel non aggiunti: il caricatore resta quello di prima"; exit 5; }
	# Metal: i pezzi si preparano qui e restano in $W/metal finché non si scrive un disco. Se non riesce, i driver dello
	# schermo appena aggiunti valgono lo stesso (come senza Metal).
	metal=0; esito=0
	if [ "${HML_METAL:-0}" = 1 ]; then
		if passo metal-pezzi con_metal; then metal=1; else esito=6; fi
	fi
	# OpenGL accelerato (facoltativo): se non riesce, i driver nel caricatore restano
	gl=0
	rm -rf "$M/gl"
	if [ "${HML_GL:-0}" = 1 ]; then
		con_gl() { con_titoli "$INTEL/opengl-intel.sh" prepara; }
		if [ -f "$INTEL/opengl-intel.sh" ] && passo intel-opengl con_gl; then
			gl=1
		else
			log "OpenGL accelerato Intel non preparato: i driver Intel nel caricatore restano"
		fi
	fi
	# l'attesa della grafica (attesa_grafica.py), letta dal caricatore com'è adesso. Uno già pronto può
	# averla: se l'interruttore è spento si rimettono i byte di Apple.
	AG=$(cd "$(dirname "$0")" && pwd)/attesa_grafica.py
	[ "$(python3 -I "$AG" voluta 2>/dev/null)" != originale ] || python3 -I "$AG" immagine metti "$M/stick/stick.img" || true
	attesa=$(python3 -I "$AG" immagine stato "$M/stick/stick.img" 2>/dev/null) || true
	# la guida legge da qui che cosa c'è nel caricatore (e, con metal=1 e opengl=1, che cosa va nel disco)
	printf 'modello=%s\npiattaforma=%s\nhdmi=%s\nrete=%s\nmemoria=%s\nmetal=%s\naudio=%s\nopengl=%s\nportatile=%s\nsenza_intel=%s\nattesa=%s\npatch=%s\n' \
		"${HML_MODELLO:-cfl}" "${HML_IGPU:-}" "${HML_HDMI:-}" "${HML_RETE:-0}" "${HML_MEMORIA:-}" "$metal" "$(audio_nome)" "$gl" \
		"$(portatile_valore)" "${HML_SENZA_INTEL:-0}" "${attesa:-sconosciuta}" "$(patch_nomi)" >"$M/intel.txt"      # il corredo vale solo con le stesse patch
	[ $esito = 0 ] || { echo "driver Intel nel caricatore, ma Metal non è pronto"; exit $esito; }
	log "fatto: driver Intel nel caricatore"
	exit 0
fi

fatto() { [ -f "$M/.fatto-$1" ]; }
segna() { : >"$M/.fatto-$1"; }
# I passi già fatti valgono solo per la versione di Anathema che li ha fatti (m27/lavoro-rev, scritto qui sotto)
lavoro_giusto() {
	fatto 50 || fatto 81 || fatto 82 || [ -d "$M/root27" ] || [ -d "$M/aot" ] || return 0
	[ "$(cat "$M/lavoro-rev" 2>/dev/null)" != "$ANATHEMA_REV" ] || return 0
	echo "La costruzione lasciata a metà in quest'area è di un'altra versione di Anathema: qui serve ${ANATHEMA_REV:0:7}."
	echo "Elimina l'area di lavoro e ricomincia."
	echo "The unfinished build in this work area was made with another version of Anathema: this live needs ${ANATHEMA_REV:0:7}."
	echo "Delete the work area and start again."
	return 1
}
if [ "$FASE" = completa ]; then     # subito, prima di compilare gli strumenti
	M=$W/m27; mkdir -p "$M"
	passo copia-versione lavoro_giusto || exit 8
	printf '%s\n' "$ANATHEMA_REV" >"$M/lavoro-rev"
fi

if [ "$FASE" = caricatore ]; then
	passo caricatore-pacchetti apk add --no-cache bash coreutils grep sed python3 gcc clang lld musl-dev git curl rustup file
	sorgenti() { rm -rf "${SRC:?}"; git init -q "$SRC" && git -C "$SRC" fetch -q --depth 1 https://github.com/summythq/anathema "$ANATHEMA_REV" &&
		git -C "$SRC" -c advice.detachedHead=false checkout -q FETCH_HEAD && [ "$(git -C "$SRC" rev-parse HEAD)" = "$ANATHEMA_REV" ]; }
	passo caricatore-sorgenti tenta sorgenti
fi

# --------------------------------------------------------------------------- 1. pacchetti
log "Alpine $(cat /etc/alpine-release), $(nproc) processori, $(free -g | awk '/Mem:/{print $2}') GB di RAM"
[ "$FASE" = caricatore ] || passo pacchetti apk add --no-cache bash coreutils util-linux findutils grep sed gawk procps-ng \
	python3 gcc clang lld llvm git make zstd xz tar mtools dosfstools curl musl-dev openssl-dev pkgconf \
	e2fsprogs rustup file sgdisk qemu-system-x86_64 qemu-img ovmf socat netpbm imagemagick efibootmgr
# la versione di Rust e il bersaglio UEFI li fissa il file rust-toolchain.toml del progetto
passo rust bash -c 'rustup-init -y --profile minimal --default-toolchain none && . "$HOME/.cargo/env" && cd '"$SRC"' && rustup toolchain install'
. "$HOME/.cargo/env"
log "$(cd "$SRC" && rustc --version) / $(clang --version | head -1)"

# --------------------------------------------------------------------------- 2. strumenti
cd "$SRC"
# i driver: da installer-v0.1.3 sono un sottomodulo al commit fissato dal codice principale (già scaricati = niente rete)
passo driver-sorgenti sh "$(cd "$(dirname "$0")" && pwd)/sottomodulo.sh" "$SRC"
# Correzioni al codice ufficiale che non sono ancora lì (patches/*.patch, ciascuna spiega perché).
# Una patch già applicata (ripresa dopo un'interruzione) si riconosce e si salta.
# Le patch sono per versione: patches/<prime 7 cifre di ANATHEMA_REV>/.
for pt in "$(cd "$(dirname "$0")" && pwd)"/patches/"${ANATHEMA_REV:0:7}"/*.patch; do
	[ -f "$pt" ] || continue
	if git apply --check "$pt" 2>/dev/null; then git apply "$pt" && log "patch applicata: $(basename "$pt")"
	elif git apply --reverse --check "$pt" 2>/dev/null; then log "patch già presente: $(basename "$pt")"
	else echo "la patch $(basename "$pt") non si applica a $ANATHEMA_REV"; exit 4; fi
done
[ "$FASE" = caricatore ] || passo media-kextld cargo build --release --locked -p anathema-media -p anathema-kc
# /Brepro: niente data di creazione nell'intestazione PE, così il caricatore è identico a ogni costruzione.
# Dal main di Anathema (d7a1104, fdb99913) lo fa tools/build-loader.sh, con in più niente percorsi di questo computer.
if [ -f tools/build-loader.sh ]; then
	passo loader-uefi sh tools/build-loader.sh --locked
else
	passo loader-uefi env RUSTFLAGS="-Clink-arg=/Brepro" cargo build --release --locked -p anathema-xboot --target x86_64-unknown-uefi
fi
if [ "$FASE" = caricatore ]; then
	cp target/x86_64-unknown-uefi/release/anathema-xboot.efi "$T/bin/BOOTX64.EFI"; cd "$W"; rm -rf "${SRC:?}"
	log "fatto: caricatore $(sha256sum <"$T/bin/BOOTX64.EFI" | cut -c1-64)"; exit 0
fi
passo m27aot cargo build --release --locked --manifest-path tools/m27/aot/Cargo.toml
# Il Cargo.lock di m27src nel codice ufficiale è rimasto indietro rispetto alle dipendenze di anathema-media
# (aggiornamento automatico #80): con --locked la compilazione si ferma. Usiamo il nostro, che aggiunge solo
# le versioni già fissate nel Cargo.lock principale del progetto (vedi tools/anathema/README.md).
LOCK="$(cd "$(dirname "$0")" && pwd)/m27src-${ANATHEMA_REV:0:7}.Cargo.lock"
[ -f "$LOCK" ] && cp "$LOCK" tools/m27/r273/pipeline/portable/m27src/Cargo.lock
LZ_REV=$(sed -n 's/^LZ_REV=//p' tools/m27/r273/pipeline/05-src-portable.sh)
LZ_URL=$(sed -n 's/^LZ_URL=//p' tools/m27/r273/pipeline/05-src-portable.sh)
passo liblzraven bash -c "rm -rf $W/liblzraven && git clone -q $LZ_URL $W/liblzraven && \
	git -C $W/liblzraven -c advice.detachedHead=false checkout -q $LZ_REV && make -C $W/liblzraven CC=clang lib"
passo m27src bash -c "cd tools/m27/r273/pipeline/portable/m27src && \
	LZRAVEN_LIB_DIR=$W/liblzraven/build cargo build --release --locked"
passo libcxx bash -c "rm -rf $W/libcxx && bash tools/m27/aot/rt/sdkfree/fetch-libcxx.sh $W/libcxx"
passo runtime env M27AOT_LIBCXX_INC=$W/libcxx/v1 tools/m27/aot/target/release/m27aot --build-rt "$T/rt" --sdkfree

cp target/release/anathema-media target/release/anathema-kextld "$T/bin/"
cp tools/m27/aot/target/release/m27aot tools/m27/r273/pipeline/portable/m27src/target/release/m27src "$T/bin/"
cp target/x86_64-unknown-uefi/release/anathema-xboot.efi "$T/bin/BOOTX64.EFI"
cp "$W/liblzraven/build/liblzraven.a" "$T/lib/"
{
	echo "anathema $ANATHEMA_REV"
	echo "liblzraven $LZ_REV"
	echo "alpine $(cat /etc/alpine-release)"
	echo "$(rustc --version)"
	echo "$(clang --version | head -1)"
	(cd "$T" && find bin lib rt -type f | sort | xargs sha256sum)
} >"$T/VERSIONI.txt"
cat "$T/VERSIONI.txt"
spazio
[ "$FASE" = strumenti ] && { log "fatto: strumenti in $T"; exit 0; }

# --------------------------------------------------------------------------- 3. costruzione completa
[ "$FASE" = completa ] || { echo "fase sconosciuta: $FASE"; exit 2; }
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "per la prova completa chi la avvia deve accettare le licenze Apple (LICENZE_APPLE=AGREE)"; exit 3; }

M=$W/m27
mkdir -p "$M/tahoe" "$M/tahoe_x86" "$M/tahoe_x86b" "$M/deb"   # cartelle Tahoe vuote
: >"$M/tahoe/.done"     # strada senza Tahoe (macOS 26): niente sostituti presi da Tahoe
OVMF_C=$(ls /usr/share/OVMF/OVMF_CODE*.fd /usr/share/ovmf/OVMF_CODE*.fd 2>/dev/null | head -1 || true)
OVMF_V=$(ls /usr/share/OVMF/OVMF_VARS*.fd /usr/share/ovmf/OVMF_VARS*.fd 2>/dev/null | head -1 || true)
cat >"$M/config.local.sh" <<EOF
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$M/kdk
export M27_DMG=apple ACCEPT_APPLE_LICENSE=1 MIN_FREE_GB=60
export ANATHEMA_MEDIA=$T/bin/anathema-media M27AOT=$T/bin/m27aot AOT_RT_OBJS=$T/rt
export LZRAVEN_LIB_DIR=$T/lib LOADER_EFI=$T/bin/BOOTX64.EFI
export M27_KEXT_LINUX=1 SDK=$M/sdk/MacOSX.sdk
export OVMF_CODE=$OVMF_C OVMF_VARS=$OVMF_V
# l'OVMF di Alpine è compilato con SMM obbligatorio: senza, il firmware si ferma prima di accendere lo schermo
export M27_QEMU_EXTRA="-machine smm=on -global driver=cfi.pflash01,property=secure,value=on"
EOF
# su un processore AMD la prova di avvio usa il modello che indica vm.sh di Anathema
if grep -q AuthenticAMD /proc/cpuinfo; then echo 'export CPU="EPYC-Rome,kvm=on"' >>"$M/config.local.sh"; fi
log "processore: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2-)"
# quanti pezzi ricompilare insieme, secondo la memoria (AOT_JOBS già impostato a mano resta com'è)
if [ -z "${AOT_JOBS:-}" ]; then
	AOT_JOBS=$(lavori_aot "$(awk '/^MemTotal:/{print $2}' /proc/meminfo)" "$(nproc)")
	echo "export AOT_JOBS=$AOT_JOBS" >>"$M/config.local.sh"
fi
log "ricompilatore: $AOT_JOBS lavori insieme ($(free -g | awk '/Mem:/{print $2}') GB di memoria, $(nproc) processori)"
cat "$M/config.local.sh"
export WORK=$M
. "$M/config.local.sh"
P=$SRC/tools/m27/r273/pipeline

# Punti di ripresa: dopo i passi 50, 81 e 82 si cancella quello che non serve più (lo spazio dell'area di lavoro
# non basta per tenere tutto), quindi una ripresa dopo un'interruzione deve saltare i passi già fatti.

passo sdk-intestazioni tenta python3 -I "$SRC/tools/m27/kext/fetch_kernel_headers.py" --accept-license --dest "$M/sdk"
# il KDK si estrae una volta sola: «kdk extract» rifiuta una cartella non vuota, quindi a una ripresa lo si salta,
# e un'estrazione interrotta a metà (cartella piena ma senza il segno) si rifà da zero
# il KDK (kernel e driver) che vuole questa versione: tools/m27/r273/pipeline/builds.conf (M27_KDK_BUILD, da
# Anathema v0.1.0-beta1: 26C60 per macOS 27.3 26C62); le versioni prima di quel file usavano la beta 26C5056a
KDKB=$(sed -n 's/^M27_KDK_BUILD=//p' "$SRC/tools/m27/r273/pipeline/builds.conf" 2>/dev/null)
export KDKB=${KDKB:-26C5056a}
log "KDK $KDKB, sistema $(sed -n 's/^M27_BUILD=//p' "$SRC/tools/m27/r273/pipeline/builds.conf" 2>/dev/null || echo 26C5056a)"
if fatto kdk; then
	log "kdk già pronto"
else
	passo kdk tenta bash -c 'rm -rf "$KDK_DIR/k_$KDKB/kdk_files" && dmg=$("$ANATHEMA_MEDIA" kdk fetch "$KDKB" --out "$KDK_DIR") && \
		"$ANATHEMA_MEDIA" kdk extract "$dmg" "$KDK_DIR/k_$KDKB/kdk_files" && rm -f "$dmg"'
	segna kdk
fi
spazio
cd "$P"
if fatto 50; then
	log "passi 05-50 già fatti: riprendo dal passo 81"
else
	passo 00-preflight ./00-preflight.sh || true          # solo informativo: segnala cosa manca
	passo 05-src tenta ./05-src-portable.sh;          rm -f "$M"/dl27/*.dmg "$M"/dl27/*.pkg; spazio
	passo 20-exports ./20-exports-portable.sh;  spazio
	passo 30-root ./30-root-portable.sh;        spazio
	if [ -s "$W/copia/aot/list.tsv" ]; then
		# programmi ricompilati dalla copia personale: più recenti dello strumento e dei file 27.3, il passo 40
		# li trova «up to date» e li salta (resta da rifare solo quello che manca)
		mkdir -p "$M/aot"; cp "$W"/copia/aot/*.x86 "$M/aot/"; touch "$M"/aot/*.x86
		log "programmi ricompilati presi dalla copia personale: $(ls "$M"/aot/*.x86 | wc -l)"
	fi
	passo 40-aot ./40-aot-portable.sh;          spazio
	passo 50-payload ./50-payload-portable.sh
	segna 50
fi
# Dopo il passo 50 servono solo payload/ e i tre archivi in deb/: via l'albero 27.3 e i programmi ricompilati
# (copiati in payload/aot). payload.tar serviva solo all'installazione con la macchina virtuale di aiuto;
# FERMA_DOPO=50 si ferma qui e lo lascia, per chi vuole conservarne una copia sua prima di proseguire.
# Dal main di Anathema (d7a1104) il passo 81 fa anche la lista di fiducia (trust cache) e per questo legge l'albero
# 27.3 (SRC_ROOT): allora resta fino a quel punto e lo cancella il passo 81 stesso (DELETE_SRC_ROOT=1, nostra patch 03).
TIENI_ROOT=0
if grep -q m27-trust-cache "$P/81-install-host.sh" && [ "${M27_TRUST_CACHE:-1}" = 1 ] && ! fatto 81; then TIENI_ROOT=1; fi
[ "$TIENI_ROOT" = 1 ] || rm -rf "$M/root27"
rm -rf "$M/aot" "$M/exports.tmp" "$W/copia"
if [ "${FERMA_DOPO:-}" = 50 ]; then
	spazio; log "fermo dopo il passo 50 (FERMA_DOPO=50): $M/payload.tar resta"; exit 0
fi
rm -f "$M/payload.tar"; spazio
if ! fatto 81; then
	passo 81-install env FORCE=1 DELETE_TARS=1 DELETE_SRC_ROOT=1 ./81-install-host.sh
	rm -f "$M"/deb/*.inst.img "$M"/deb/*.overlay.tar "$M"/deb/*.signed.tar; rm -rf "$M/payload" "$M/root27"; segna 81; spazio
fi
if ! fatto 82; then
	passo 82-disk env FORCE=1 DELETE_CONTAINER=1 ./82-disk-host.sh; segna 82; spazio
	printf '%s\n' "$ANATHEMA_REV" >"$M/copia-rev"
fi
rm -rf "$M/stick/stick.img.originale" "$M/intel.txt" "$M/gl"   # il caricatore si rifà senza driver Intel
# HML_CPUS=tutti o un numero: il passo 70 lascia fuori cpus=1 (M27_CPUS=0); un numero si aggiunge subito dopo
CPUS=$(cpu_valore) || exit 2
case $CPUS in ""|1) ;; *) export M27_CPUS=0; log "processori: $CPUS (M27_CPUS=0 al passo 70)" ;; esac
passo 70-stick ./70-stick-portable.sh
caricatore_segna; patch_nomi >"$M/patch"      # tutto quello che è compilato qui le ha
case $CPUS in ""|1|tutti) ;; *) passo 70-processori cpu_caricatore "$M/stick/stick.img" || exit 7 ;; esac
[ "${SKIP_BOOT:-0}" = 1 ] || passo 90-boot env SECS="${BOOT_SECS:-900}" ./90-boot.sh || true
# Risultato dell'avvio: quante schermate e il testo che il caricatore lascia sulla chiavetta (niente immagini).
{
	echo "schermate: $(ls "$M/shots/"*/ 2>/dev/null | wc -l)"
	# di ogni schermata solo dimensioni, numero di colori e luminosità media: si capisce se lo schermo è nero,
	# fermo o cambia, senza pubblicare immagini
	for f in "$M"/shots/*/*.png; do
		[ -f "$f" ] && magick "$f" -format "$(basename "$f"): %wx%h, %k colori, luminosità %[fx:mean]\n" info: 2>/dev/null
	done
	for f in "$M"/deb/*-boot.err "$M"/deb/*.serial*.log "$M"/deb/*-boot.log; do
		[ -f "$f" ] && { echo "--- $f ($(wc -l < "$f") righe)"; tail -n 80 "$f"; }
	done
} >"$LOGS/avvio-esito.txt" 2>&1 || true
cat "$LOGS/avvio-esito.txt"
log "fine"
cat "$LOGS/riepilogo.txt"
