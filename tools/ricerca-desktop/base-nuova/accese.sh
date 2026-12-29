# Parte di prova.sh, letta da lì dopo dischi.sh: quante volte una FAT32 già inserita all'accensione non si apre da sola (run 52554812438).
# Un'accensione per volta: l'host ne fa molte, sempre dallo stesso disco appena scritto (accese-dopo: sempre lo stesso disco).
# Se non si apre: che cosa fanno diskarbitrationd e FSKit, poi i rimedi uno alla volta, dal più leggero. Mai formattare.
V=HMLFATG; A=http://10.0.2.2:8097
CHI='process IN {"diskarbitrationd", "fskitd", "fskit_agent", "fskit_helper", "com.apple.fskit.msdos", "com.apple.fskit.exfat"}
 OR (process == "kernel" AND (eventMessage BEGINSWITH "ALUC:" OR eventMessage BEGINSWITH "lifs_" OR eventMessage BEGINSWITH "methodOpenKernelFD" OR eventMessage BEGINSWITH "methodConfigureUserClient"))
 OR (process IN {"runningboardd", "launchd", "lsd", "pkd", "extensionkitservice"} AND eventMessage CONTAINS "fskit")
 OR (process == "loginwindow" AND (eventMessage CONTAINS[c] "DiskArb" OR eventMessage CONTAINS[c] "DADisk"))'
senza_nomi() { sed -E 's/[0-9A-Fa-f]{8}-[0-9A-Fa-f-]{27}/ID/g; s/([Ss]erial[^:=]*[:=]).*/\1 tolto/'; }
# Nella 52568255777 dalla rete non è arrivato niente: allora passa dalla console, a righe numerate con la loro somma, COPIE volte (il kernel ne rompe qualcuna).
COPIE=1
a_voce() { /usr/bin/bzip2 -9c </tmp/hml-$1.txt | /usr/bin/perl -MMIME::Base64 -e 'my ($n, $c) = @ARGV; binmode STDIN; local $/; my $b = encode_base64(<STDIN>, ""); my @r = $b =~ /.{1,96}/g; $| = 1;
  for (1 .. $c) { my $i = 0; for my $r (@r) { printf "\nHMLB64 %s %d %d %d %s\n", $n, $i++, scalar @r, unpack("%32C*", $r) % 65536, $r } }' "$1" $COPIE; echo "HMLBN $1: passato dalla console, $COPIE volte"; }
manda() { senza_nomi </tmp/hml-$1 >/tmp/hml-$1.txt; /usr/bin/gzip -c </tmp/hml-$1.txt >/tmp/hml-$1.gz; /usr/bin/curl -sS -f -m 20 -o /dev/null -T /tmp/hml-$1.gz "$A/$1.gz" 2>/tmp/hml-curl; r=$?
  [ $r = 0 ] || { echo "HMLBN $1: rete NO, curl $r, $(tr -d '\n' </tmp/hml-curl | cut -c1-120); indirizzo 10.0.2.x: $(/sbin/ifconfig | grep -c 'inet 10\.0\.2\.')"; a_voce $1; }; }
tutto() { # tutto NOME: il registro dall'accensione, intero all'host
  fermo 240 /usr/bin/log show --last boot --info --debug --style compact --predicate "$CHI" >/tmp/hml-$1 2>/dev/null; riapri; echo "HMLBN $1: $(wc -l </tmp/hml-$1 | tr -d ' ') righe"; manda $1; }
moduli() { /bin/ps -axo pid=,comm= | awk '/com\.apple\.fskit\.msdos$/ {print $1}'; }
quale_parte() { for x in $(nomi_dev | grep 's1$'); do /bin/dd if="/dev/r$x" bs=512 count=1 2>/dev/null | grep -aq $V && { echo "$x"; return; }; done; }
esito() { # esito RIMEDIO: SI se adesso è aperta e il file si legge
  aspetta "$2" montato $V; if montato $V && buono /Volumes/$V $V; then echo "HMLBN ESITO rimedio $1 SI"; return 0; fi; echo "HMLBN ESITO rimedio $1 NO"; return 1; }

aspetta 150 montato $V; riapri
dico 'aperta da sola' montato $V; montato $V && dico 'lettura' buono /Volumes/$V $V || COPIE=3
[ ! -e /Volumes/HMLISO ] || echo "HMLBN ESITO ISO aperta SI"
echo "HMLBN $(come_sta), a $(dall) s dall'accensione"
grep -E 'tentativo|esito' /Library/Logs/HackMate/allarga-disco.log 2>/dev/null | tail -8 | p allarga
if montato $V; then tutto registro
else
  /bin/ps -axo pid,stat,etime,time,command | grep -E '[f]skit|[d]iskarb|[d]iskutil' | cut -c1-150 | p processi
  tutto registro      # prima di toccare qualcosa
  prima=$(moduli)
  for m in $prima; do fermo 30 /usr/sbin/lsof -nP -p "$m" 2>/dev/null | awk '{print $2, $4, $5, $NF}' | grep -E '/dev/|IOUserClient' | p "aperti da $m"; done
  for x in diskarbitrationd fskitd fskit_agent com.apple.fskit.msdos; do
    for m in $(/bin/ps -axo pid=,comm= | awk -v x="$x" '{n = split($2, a, "/"); if (a[n] == x) print $1}'); do
      fermo 60 /usr/bin/sample "$m" 2 -mayDie -file /tmp/hml-campione-$x-$m >/dev/null 2>&1; manda campione-$x-$m; done; done; riapri
  d=$(quale_parte); echo "HMLBN ESITO vista dal kernel ${d:-NO}"
  t=$(dall); fermo 60 /usr/sbin/diskutil list external 2>&1 | grep -v -i uuid | p lista; echo "HMLBN diskutil list: $(($(dall) - t)) s"
  t=$(dall); fermo 60 /usr/sbin/diskutil info "$d" 2>&1 | grep -iE 'mounted|file system|name|FERMATO|uscita' | p info; echo "HMLBN diskutil info: $(($(dall) - t)) s"
  # il comando che farebbe un servizio nostro, tre volte senza toccare altro; poi chiudere un modulo FAT alla volta, dal più giovane, e ripeterlo; in fondo toglierla e rimetterla
  rimedi() {
    esito aspettare 60 && return
    for k in 1 2 3; do fermo 90 /usr/sbin/diskutil mount "$d" 2>&1 | p monta; riapri; esito "diskutil mount, volta $k" 10 && return; done
    for m in $(echo "$prima" | sort -rn); do
      kill -9 "$m" 2>/dev/null || continue; echo "HMLBN chiudo il modulo FAT $m"; esito "chiuso il modulo $m" 20 && return
      fermo 90 /usr/sbin/diskutil mount "$d" 2>&1 | p monta; riapri; esito "chiuso il modulo $m e diskutil mount" 10 && return; done
    due_volte 'TOGLI 0'; sleep 15; due_volte "METTI $V 1"; esito 'tolta e rimessa' 90; }
  rimedi
  tutto registro-dopo
fi
