#!/bin/sh
# HackMate-Live 1.13 già accesa: aggiunge l'installazione di macOS 27 al posto di UNA SOLA partizione, indicata prima con
# «blocca», lasciando le altre come sono: tutto il disco e lo spazio libero non si possono scegliere. Non serve rifare la
# chiavetta: cambia solo file della live, che sta in memoria. Al riavvio del PC torna tutto come prima. Non installa niente da solo, e sui dischi interni scrive solo «rimetti-tabella».
#
#   sh carica-accanto.sh controlla [DISCO]   sola lettura: partizioni, EFI, BitLocker, che cosa proporrebbe la guida
#   sh carica-accanto.sh applica             controlla la live, scarica i file cambiati (impronte fisse), salva quelli di
#                                            prima e li sostituisce. Se qualcosa non torna non cambia niente
#   sh carica-accanto.sh blocca /dev/sdaN [ETICHETTA]   l'unica partizione che si potrà cancellare: la mostra e, se è adatta
#                                            e se ne riscrive l'etichetta, la guida e lo script accettano solo quella
#   sh carica-accanto.sh salva-prima CARTELLA|chiavetta   tabella delle partizioni ed EFI, copiate su un altro disco
#   sh carica-accanto.sh confronta           le altre partizioni sono come al momento del blocco? (sola lettura)
#   sh carica-accanto.sh rimetti-tabella     dopo un'installazione interrotta, la tabella di prima (scrive la sola tabella)
#   sh carica-accanto.sh riavvia-guida       riapre la guida con i file nuovi (l'assistenza resta collegata)
#   sh carica-accanto.sh stato               quali file ci sono adesso
#   sh carica-accanto.sh torna-indietro      rimette i file della 1.13
set -u
VERSIONE=1.13
COMMIT=fdd6812192ce8ffdd40f17fcae3744a8058c5850
BASE=https://raw.githubusercontent.com/secur-hub/HackMate-Live/$COMMIT
R=${HML_RADICE:-}                                  # solo per le prove automatiche: una radice finta
LIB=$R/usr/local/lib/hackmate-live
RUN=$R/run/hml
CASA=$R/root/hml-accanto
HML=$RUN/anathema/alpine/hml                       # la copia di anathema/ nella partizione HML-MACOS27, se è aperta

# file nella live | file nel repository | sha256 nella 1.13 (- = non c'è) | sha256 nuova | permessi
elenco() {
	cat <<'FILE'
anathema/accanto.py|rootfs-overlay/usr/local/lib/hackmate-live/anathema/accanto.py|-|be53908884a69cb084628ae6833724459f486c91acef976657a5886bef307fdd|644
anathema/blocca.py|tools/accanto/blocca.py|-|84a2d6a11dfd886bda6e83322812db0e27de9d3fab2d57d38afc921babd77f82|644
anathema/costruisci-in-alpine.sh|rootfs-overlay/usr/local/lib/hackmate-live/anathema/costruisci-in-alpine.sh|563f56fa8f4e55c4829e7186dcbed698eebd550e3e08c0f3d90a7a8c59b5720e|5466a63334dbfdc251276fd007ed12f9f2cd8fdf57e6b101b21ba651259793c5|755
anathema/intel/metal-installa.py|tools/ricerca-igpu/metal-installa.py|dabbc6545bbb8f795b8bd5b97d31b00f43ab7bb1aeaf4deb43c0119e9f0dfbbe|4bbf5e5512ba414edc981231fe804883805eb5803ad278b63e005cb2f439affe|644
anathema/intel/metal-iop.py|tools/ricerca-igpu/metal-iop.py|227c207b6fdbc29c2cfee21f2b08a3ad1ff83d1c517fd78ef6297a91d95d8ef9|14d5b6f512bab878aabedcea75c556e900b492894bffad7464088de25bd29821|644
anathema/intel/opengl-intel.sh|tools/ricerca-igpu/opengl-intel.sh|513088e9447afab206e8fa363b4a359c52c99e5b13f38bcad37172a27037e7ea|333bc775a1cf5c74253d7278613cca35d248cd89e8568df833afdf76f3f553e1|755
hmlsys.py|rootfs-overlay/usr/local/lib/hackmate-live/hmlsys.py|8dc5a88909fceb21398ed7f593164eedef53aacd57653ab707ff16ca6688e326|b3fe0feff4f7b50e77cf16c16961fd1a36b81fa4245c82fbee08be9848a5022a|644
hmlanathema.py|rootfs-overlay/usr/local/lib/hackmate-live/hmlanathema.py|0eb2f3df9339ec9b49f3349511bc2215186d8ce46c8eed3bf12988563348f060|20da99c9618317b4dd7e1c5ab990a81a794006bea76b5a858e5d12b4a2d8e67e|644
guide.py|rootfs-overlay/usr/local/lib/hackmate-live/guide.py|ba95a161f5800ff78106995b75516268abb23df0d52d41cdf244991f13da1db5|b3bd22df2202cb01cc597e296e6b205d3617dcf17e52728ee72f7b3fb064fc6a|644
FILE
}

ferma() { echo "FERMO: $*"; exit 1; }
impronta() { if [ -f "$1" ]; then sha256sum <"$1" | cut -d' ' -f1; else echo -; fi; }
occupata() {  # una costruzione o una scrittura in corso?
	pid=$(cat "$RUN/anathema.pid" 2>/dev/null) || return 1
	case $pid in ''|*[!0-9]*) return 1 ;; esac
	[ -d "/proc/$pid" ] && ! grep -q '^State:[[:space:]]*[ZX]' "/proc/$pid/status" 2>/dev/null
}
la_live() {  # è la live giusta?
	[ -n "$R" ] || [ "$(id -u)" = 0 ] || ferma "servono i permessi di root"
	v=$(sed -n "s/^HML_VERSION='\{0,1\}\([0-9A-Za-z._-]*\).*/\1/p" "$R/etc/hackmate-live/release" 2>/dev/null)
	[ "$v" = "$VERSIONE" ] || ferma "questa live è la «${v:-sconosciuta}», lo script vale solo per la $VERSIONE. Non ho cambiato niente."
}
conta() {  # conta CARTELLA [anathema]: quanti file sono quelli della 1.13, quanti i nuovi, quanti altro -> VECCHI NUOVI ALTRI
	VECCHI=0 NUOVI=0 ALTRI=0
	while IFS='|' read -r f _ prima dopo _; do
		if [ "${2:-}" = anathema ]; then case $f in anathema/*) f=${f#anathema/} ;; *) continue ;; esac; fi
		h=$(impronta "$1/$f")
		if [ "$h" = "$dopo" ]; then NUOVI=$((NUOVI + 1))
		elif [ "$h" = "$prima" ]; then VECCHI=$((VECCHI + 1))
		else ALTRI=$((ALTRI + 1)); echo "   $1/$f non è quello atteso ($h)"; fi
	done <<EOF
$(elenco)
EOF
}
scarica() {  # i file nuovi in $CASA/nuovi, con l'impronta controllata uno per uno; niente viene sostituito qui
	mkdir -p "$CASA/nuovi/anathema/intel" || ferma "non riesco a scrivere in $CASA"
	while IFS='|' read -r f da _ dopo modo; do
		[ "$(impronta "$CASA/nuovi/$f")" = "$dopo" ] && continue
		curl -fsSL --proto '=https' --retry 3 --connect-timeout 20 --max-time 180 -o "$CASA/nuovi/$f.parte" "$BASE/$da" </dev/null \
			|| ferma "non riesco a scaricare $f: controlla Internet e l'ora del PC ($(date)). Non ho cambiato niente."
		h=$(impronta "$CASA/nuovi/$f.parte")
		[ "$h" = "$dopo" ] || { rm -f "$CASA/nuovi/$f.parte"; ferma "$f scaricato non è quello atteso ($h). Non ho cambiato niente."; }
		chmod "$modo" "$CASA/nuovi/$f.parte" && mv -f "$CASA/nuovi/$f.parte" "$CASA/nuovi/$f" || ferma "non riesco a scrivere $CASA/nuovi/$f"
	done <<EOF
$(elenco)
EOF
}
metti() {  # metti DA A MODO: copia accanto e scambia in un colpo solo, poi rilegge
	cp "$1" "$2.hml-nuovo" && chmod "$3" "$2.hml-nuovo" && mv -f "$2.hml-nuovo" "$2" && [ "$(impronta "$1")" = "$(impronta "$2")" ]
}
togli_pyc() { rm -f "$LIB"/__pycache__/guide.*.pyc "$LIB"/__pycache__/hmlanathema.*.pyc "$LIB"/__pycache__/hmlsys.*.pyc "$LIB"/anathema/__pycache__/accanto.*.pyc; }
cambia() {  # cambia CARTELLA ORIGINE nuovi|prima [anathema]: mette i file nuovi, o quelli della 1.13
	rc=0
	while IFS='|' read -r f _ prima dopo modo; do
		g=$f
		if [ "${4:-}" = anathema ]; then case $f in anathema/*) g=${f#anathema/} ;; *) continue ;; esac; fi
		if [ "$3" = nuovi ]; then vuole=$dopo; else vuole=$prima; fi
		[ "$(impronta "$1/$g")" = "$vuole" ] && continue
		if [ "$vuole" = - ]; then rm -f "$1/$g"; [ ! -e "$1/$g" ] || rc=1
		else metti "$2/$f" "$1/$g" "$modo" || { echo "   $1/$g non sostituito"; rc=1; }; fi
	done <<EOF
$(elenco)
EOF
	return $rc
}
copia_chiavetta() {  # copia_chiavetta nuovi|prima: anche hml/ nella partizione HML-MACOS27, se è aperta
	if [ ! -d "$HML" ]; then
		echo "HML-MACOS27 non è aperta: la guida ci ricopia da sola i file della live quando la apre e prima di ogni scrittura."
		return 0
	fi
	if cambia "$HML" "$CASA/$1" "$1" anathema; then echo "copia nella partizione HML-MACOS27: a posto"
	else echo "copia nella partizione HML-MACOS27 non completa: la guida la rifà da sola prima di ogni scrittura"; fi
	sync
}
quanti() { elenco | wc -l | tr -d ' '; }

applica() {
	la_live
	occupata && ferma "è in corso una costruzione o una scrittura di macOS: aspetta che finisca. Non ho cambiato niente."
	conta "$LIB"
	[ "$ALTRI" = 0 ] || ferma "la live non è la $VERSIONE originale ($ALTRI file diversi). Non ho cambiato niente."
	scarica
	# i file di prima, salvati una volta sola e controllati
	mkdir -p "$CASA/prima/anathema/intel" || ferma "non riesco a scrivere in $CASA"
	while IFS='|' read -r f _ prima _ modo; do
		[ "$prima" != - ] || continue
		[ "$(impronta "$CASA/prima/$f")" != "$prima" ] || continue
		metti "$LIB/$f" "$CASA/prima/$f" "$modo" && [ "$(impronta "$CASA/prima/$f")" = "$prima" ] \
			|| ferma "non riesco a salvare $f. Non ho cambiato niente."
	done <<EOF
$(elenco)
EOF
	if [ "$VECCHI" = 0 ]; then echo "I file nuovi ci sono già."; copia_chiavetta nuovi; return 0; fi
	[ "$NUOVI" = 0 ] || echo "un caricamento di prima è rimasto a metà ($NUOVI nuovi, $VECCHI della $VERSIONE): lo completo"
	if ! cambia "$LIB" "$CASA/nuovi" nuovi; then
		cambia "$LIB" "$CASA/prima" prima; togli_pyc
		ferma "un file non si è lasciato sostituire: ho rimesso quelli della $VERSIONE."
	fi
	togli_pyc
	conta "$LIB"; [ "$NUOVI" = "$(quanti)" ] || { cambia "$LIB" "$CASA/prima" prima; togli_pyc; ferma "riletti male: ho rimesso quelli della $VERSIONE."; }
	echo "FATTO: $NUOVI file nuovi nella live (commit $(echo $COMMIT | cut -c1-7)); quelli di prima sono in $CASA/prima."
	copia_chiavetta nuovi
	echo "I dischi del PC non sono stati toccati."
	echo "Finché non si indica la partizione con «blocca», non si installa da nessuna parte."
	echo "La guida aperta usa ancora i file vecchi: va riavviata, con «sh $0 riavvia-guida»."
}

torna_indietro() {
	la_live
	occupata && ferma "è in corso una costruzione o una scrittura di macOS: aspetta che finisca."
	conta "$LIB"
	if [ "$NUOVI" = 0 ] && [ "$ALTRI" = 0 ]; then echo "I file sono già quelli della $VERSIONE."; return 0; fi
	while IFS='|' read -r f _ prima _ _; do
		[ "$prima" = - ] || [ "$(impronta "$CASA/prima/$f")" = "$prima" ] || ferma "manca la copia di prima di $f: riavvia il PC dalla chiavetta e la live torna quella di partenza."
	done <<EOF
$(elenco)
EOF
	rm -f "$LIB/anathema/blocco.json" "$HML/blocco.json"
	cambia "$LIB" "$CASA/prima" prima || ferma "non tutti i file sono tornati: riavvia il PC dalla chiavetta e la live torna quella di partenza."
	togli_pyc
	conta "$LIB"; [ "$VECCHI" = "$(quanti)" ] || ferma "riletti male: riavvia il PC dalla chiavetta."
	echo "FATTO: rimessi i file della $VERSIONE. La guida va riavviata, con «sh $0 riavvia-guida»."
	copia_chiavetta prima
	echo "ATTENZIONE: la guida della $VERSIONE sa solo cancellare TUTTO il disco, e il blocco non c'è più."
}

guida() {  # il numero del processo della guida
	for p in /proc/[0-9]*; do
		[ "$({ tr '\0' ' ' <"$p/cmdline"; } 2>/dev/null)" = "python3 /usr/local/lib/hackmate-live/guide.py " ] && { echo "${p#/proc/}"; return 0; }
	done
	return 1
}
riavvia_guida() {
	la_live
	occupata && ferma "è in corso una costruzione o una scrittura di macOS: aspetta che finisca, poi riavvia la guida."
	g=$(guida) || ferma "la guida non è aperta (forse c'è HackMate o una shell): esci da lì, e quando la guida torna usa già i file nuovi."
	s=$(sed -n 's/^PPid:[[:space:]]*//p' "/proc/$g/status")
	# prima hml-session, che altrimenti mostrerebbe «la guida si è chiusa in modo inatteso»; il servizio riapre tutto da solo
	case "$({ tr '\0' ' ' <"/proc/$s/cmdline"; } 2>/dev/null)" in *hml-session*) kill -9 "$s" ;; esac
	kill "$g" 2>/dev/null
	echo "Riavvio la guida: lo schermo si spegne un momento e torna allo stesso passo."
	echo "Il controllo completo dell'assistenza si spegne: va richiesto di nuovo, e accettato sul PC."
	i=0; while [ $i -lt 4 ]; do sleep 1; i=$((i + 1)); n=$(guida) && [ "$n" != "$g" ] && { echo "guida riaperta"; return 0; }; done
	echo "La guida non si è ancora riaperta: guarda lo schermo del PC tra qualche secondo."
}

stato() {
	la_live
	conta "$LIB"; echo "live $VERSIONE: $VECCHI file della $VERSIONE, $NUOVI nuovi, $ALTRI diversi"
	if [ -d "$HML" ]; then conta "$HML" anathema; echo "HML-MACOS27: $VECCHI file della $VERSIONE, $NUOVI nuovi, $ALTRI diversi"
	else echo "HML-MACOS27: non aperta"; fi
	if [ -f "$LIB/anathema/blocco.json" ]; then echo "blocco: $(sed -n 's/^ "\(dev\|n\|etichetta\|partuuid\)": *//p' "$LIB/anathema/blocco.json" | tr -d '",' | tr '\n' ' ')"
	else echo "blocco: nessuna partizione indicata"; fi
	if occupata; then echo "scrittura o costruzione in corso"; fi
}

blocco() {  # blocca.py, che c'è solo dopo «applica»
	la_live
	conta "$LIB" >/dev/null
	[ "$NUOVI" = "$(quanti)" ] || ferma "prima serve «applica»."
	if [ "$1" != confronta ]; then occupata && ferma "è in corso una costruzione o una scrittura di macOS: aspetta che finisca."; fi
	HML_CASA=$CASA PYTHONPATH=$LIB python3 -B "$LIB/anathema/blocca.py" "$@"
}

controlla() {  # sola lettura: usa una copia della live con i file nuovi, in memoria, senza cambiare quella vera
	la_live
	scarica
	rm -rf "${CASA:?}/lib" && cp -R "$LIB" "$CASA/lib" && cp -R "$CASA/nuovi/." "$CASA/lib/" || ferma "non riesco a preparare $CASA/lib"
	PYTHONPATH=$CASA/lib python3 -B - "${1:-}" <<'PY'
import os, struct, sys
import hmlanathema as hana
import hmlsys as hs
acc = hana._accanto()
acc.BLOCCO = False                         # qui si guarda tutto; che cosa si può davvero scegliere lo decide «blocca»
MISURA = 51                                # MiB che servono davvero nella EFI: caricatore 43 MB (misurato) e 8 di margine
GB, MIB = 1 << 30, 1 << 20


def dentro(dev, tipo):
    """Uno sguardo in sola lettura: (nomi in radice, cartelle di EFI, byte usati, byte liberi) o None."""
    m = hs.RUN / "accanto-guarda"
    m.mkdir(parents=True, exist_ok=True)
    if hs.run(["mount", "-t", tipo, "-o", "ro", dev, str(m)], timeout=30)[0] != 0:
        return None
    try:
        nomi = [p.name for p in m.iterdir()]
        efi = next((p for p in m.iterdir() if p.name.lower() == "efi" and p.is_dir()), None)
        st = os.statvfs(m)
        return nomi, sorted(p.name for p in efi.iterdir()) if efi else [], (st.f_blocks - st.f_bfree) * st.f_frsize, st.f_bavail * st.f_frsize
    except OSError:
        return None
    finally:
        hs.run(["umount", str(m)], timeout=30)


firma = acc.firma


vuole = sys.argv[1] if len(sys.argv) > 1 else ""
dischi = hana.install_targets()
scelti = [d for d in dischi if (d["dev"] == vuole or d["name"] == vuole) or (not vuole and not d["usb"])]
print("chiavetta della live:", hs.boot_disk() or "?")
if not scelti:
    print("nessun disco interno" if not vuole else f"{vuole} non c'è", "|", "; ".join(f"{d['dev']} {d['model']}" for d in dischi))
    sys.exit(1)
for d in scelti:
    print(f"\n=== {d['dev']}  {d['model']}  {d['size']} byte ({d['size'] / GB:.1f} GiB)  {'si può usare' if d['ok'] else 'NO: ' + d['why']}")
    if d["boots"]:
        print("    da qui si avvia:", ", ".join(d["boots"]))
    if d["open"]:
        print("    ATTENZIONE, partizioni aperte:", ", ".join(d["open"]))
    s = hana._sector(d)
    tab = acc.leggi_tabella(d["dev"], s)
    if tab["tipo"] != "gpt":
        print("    tabella:", tab["tipo"], "- accanto non si può")
        continue
    with open(d["dev"], "rb") as f:
        f.seek(s)
        h = f.read(s)
        voci, copia = struct.unpack_from("<Q", h, 72)[0], struct.unpack_from("<Q", h, 32)[0]
        f.seek(copia * s)
        buona = f.read(8) == b"EFI PART"
    print(f"    GPT, settori da {s}, voci dal settore {voci}, usabili {tab['primo']}-{tab['ultimo']}, "
          f"copia in fondo {'presente' if buona else 'MANCA'}, impronta {acc.impronta(tab)}")
    if s != 512:
        print("    ATTENZIONE: settori da", s, "byte: qui non si installa accanto")
    posti = hana.install_places(d)
    parti, bit = {p["n"]: p for p in posti["parts"]}, False
    for i, p in enumerate(tab["parti"]):
        dopo = tab["parti"][i + 1]["inizio"] if i + 1 < len(tab["parti"]) else tab["ultimo"] + 1
        q, fs = parti.get(p["n"], {}), firma(d["dev"], p["inizio"], s)
        bit = bit or fs == "BitLocker"
        print(f"  {p['n']:>2}  {p['inizio']:>10}-{p['fine']:<10} {(p['fine'] - p['inizio'] + 1) * s / GB:8.2f} GiB  tipo {acc.TIPI.get(p['tipo'], p['tipo'])}"
              f"  dentro: {fs or 'non riconosciuto'}  «{q.get('label') or p['nome']}»  libero subito dopo: {(dopo - p['fine'] - 1) * s / MIB:.0f} MiB")
        no = acc.divieto(d["dev"], tab, p) or ("" if q.get("ok") else q.get("why", "?"))
        print("      si può indicare con «blocca»:", "no, " + no if no else "SI, se non contiene file di Windows")
        if q.get("dev", "").startswith("/dev/") and fs in ("FAT32", "exFAT"):
            v = dentro(q["dev"], "vfat" if fs == "FAT32" else "exfat")
            if v is None:
                print("      non si apre in sola lettura")
            elif p["tipo"] == acc.GPT_EFI:
                gia = any(n.lower() == "anathema" for n in v[0])
                print(f"      EFI: liberi {v[3] / MIB:.0f} MiB (ne servono circa {MISURA}); cartelle in EFI: {', '.join(v[1])}; "
                      f"cartella anathema: {'GIA PRESENTE' if gia else 'no'}")
            else:
                print(f"      contiene {len(v[0])} voci in radice, {v[2] / MIB:.0f} MiB usati")
    print("  BitLocker:", "SI: serve la chiave di ripristino a portata di mano" if bit or posti["bitlocker"] else "no")
    print("  EFI:", posti["esp_why"])
    for f in posti["free"]:
        print(f"  spazio libero {f['start']}-{f['end']} ({f['size'] / GB:.1f} GiB): non si può scegliere, con il blocco")
    esp = next((p for p in tab["parti"] if posti["esp"] and p["n"] == posti["esp"]["n"]), None)
    for p in tab["parti"]:
        if not parti.get(p["n"], {}).get("ok") or acc.divieto(d["dev"], tab, p):
            continue
        print(f"  -- se si usa la {p['n']} (solo un conto, non è stato scritto niente):")
        for nome in ("«una partizione che c'è già»",):
            try:
                x = acc.piano(tab, "partizione", hana.CONTAINER_BYTES, esp, parte=p["n"])
                print(f"     {nome}: macOS nella {x['apfs_n']}, settori {x['apfs_inizio']}-{x['apfs_fine']}, poi cresce fino a "
                      f"{x['fine_spazio']}; sgdisk {' '.join(acc.sgdisk_argomenti(x))}")
            except acc.Errore as exc:
                print(f"     {nome}: no, {exc}")
print("\nSola lettura: sui dischi non è stato scritto niente.")
PY
	rc=$?; rm -rf "${CASA:?}/lib"; return $rc
}

case ${1:-} in
applica) applica ;;
controlla) controlla "${2:-}" ;;
riavvia-guida) riavvia_guida ;;
stato) stato ;;
torna-indietro) torna_indietro ;;
blocca|salva-prima|confronta|rimetti-tabella) blocco "$@" ;;
*) sed -n '2,17p' "$0"; exit 2 ;;
esac
