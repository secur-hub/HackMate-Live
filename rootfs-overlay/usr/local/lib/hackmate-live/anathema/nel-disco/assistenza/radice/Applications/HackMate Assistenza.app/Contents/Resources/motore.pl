#!/usr/bin/perl
# HackMate Assistenza, il motore: l'assistenza a distanza dal macOS 27 già installato. La finestra è finestra.js.
#
# Parla con lo stesso portalino e la stessa console della live (tools/assistenza/portalino); il formato dei messaggi è
# quello di hmlassist_rete.py e le regole di pulizia sono quelle di hmlassist.py: vanno cambiati insieme
# (tests/test_assistenza_macos.py li confronta).
#
# È in perl perché macOS 27 non ha Python; perl, curl, ioreg e gli altri programmi usati sono quelli di Apple.
#
#   motore.pl --stato CARTELLA   lo avvia la finestra: una riga JSON per volta da stdin, lo stato su stdout; CARTELLA è per i file
#                                temporanei
#   motore.pl --terminale        senza finestra, con la tastiera
#   motore.pl --rapporto [FILE]  solo il rapporto, senza collegarsi
#
# Sicurezza:
#   - spento finché chi è davanti non preme «Collega»; nessuna porta in ascolto, nessun servizio;
#   - se si chiude la finestra, o cade, si chiude anche stdin: il motore ferma tutto quello che ha avviato ed esce;
#   - prima solo i CONTROLLI, che leggono; i comandi liberi solo dopo la parola scritta da chi è davanti, e solo finché la
#     finestra è visibile, lo schermo non è bloccato e qualcuno usa il computer;
#   - parte senza chiedere solo quello che legge e basta; il sì vale per il testo che la finestra mostrava, che torna indietro
#     col sì. Non è una barriera: chi accetta il controllo completo dà le chiavi del Mac a chi lo aiuta;
#   - la password di amministratore la chiede macOS con la sua finestra: qui non passa mai.
use strict;
use warnings;
use utf8;
use Compress::Raw::Zlib;
use Digest::SHA qw(hmac_sha256 hmac_sha512 sha256_hex);
use Encode ();
use Cwd ();
use Errno qw(EINTR);
use Fcntl qw(:DEFAULT :mode);
use File::Basename qw(basename dirname);
use File::Spec ();
use IO::Handle;
use JSON::PP ();
use MIME::Base64 qw(encode_base64 decode_base64);
use POSIX qw(:sys_wait_h setsid strftime);
use Time::HiRes qw(time sleep);

our $VERSIONE = '1.0';
my $MAC = $^O eq 'darwin';
my $MOTORE = File::Spec->rel2abs(__FILE__);

# --------------------------------------------------------------------------
# Lingua, file, programmi
# --------------------------------------------------------------------------

my $ITALIANO = 1;
sub L { return $ITALIANO ? $_[0] : $_[1] }

sub testo { my $v = shift; return defined $v && !ref $v ? "$v" : '' }
sub caratteri { my $v = shift // ''; return Encode::decode('UTF-8', $v, Encode::FB_DEFAULT) }
sub byte { my $v = shift // ''; return Encode::encode('UTF-8', $v) }
sub righe { return grep { /\S/ } split /\n/, $_[0] // '' }
sub prime { my $n = shift; return @_ > $n ? @_[0 .. $n - 1] : @_ }
sub fine { my $n = shift; return @_ > $n ? @_[-$n .. -1] : @_ }

sub leggi_byte {    # la fine di un file normale, al massimo $massimo byte (0: tutto). Mai attraverso un collegamento
    my ($file, $massimo, $di_tutti) = @_;                  # $di_tutti: sta dove scrivono tutti, quindi neanche un secondo nome
    sysopen my $fh, $file, O_RDONLY | O_NOFOLLOW | O_NONBLOCK or return '';
    my @s = stat $fh;
    return '' if !@s || !S_ISREG($s[2]) || $di_tutti && $s[3] != 1;
    binmode $fh;
    seek $fh, $s[7] - $massimo, 0 if $massimo && $s[7] > $massimo;
    local $/;
    my $dati = <$fh>;
    return $dati // '';
}

# Come è finito l'ultimo prog() resta in $main::USCITA: come $?, o -1 se non è partito o ci ha messo troppo.
sub prog {    # prog(SECONDI, PROGRAMMA, ARGOMENTI...): quello che scrive, al massimo 2 MB. Mai attraverso una shell.
    my ($secondi, @comando) = @_;
    $main::USCITA = -1;
    return '' unless -x $comando[0];
    pipe my $leggo, my $scrivo or return '';
    my $pid = fork;
    return '' unless defined $pid;
    if (!$pid) {
        open STDIN, '<', '/dev/null';
        open STDOUT, '>&', $scrivo;
        open STDERR, '>&', $scrivo;
        $ENV{LC_ALL} = 'C';
        { no warnings; exec { $comando[0] } @comando; }
        POSIX::_exit(127);
    }
    close $scrivo;
    my ($dati, $scade, $scaduto) = ('', time + $secondi, 0);
    while (1) {
        my $resta = $scade - time;
        if ($resta <= 0) { $scaduto = 1; last }
        my $vec = '';
        vec($vec, fileno $leggo, 1) = 1;
        next unless select($vec, undef, undef, $resta < 1 ? $resta : 1) > 0;
        my $n = sysread $leggo, $dati, 65536, length $dati;
        next if !defined $n && $! == EINTR;
        last if !$n || length $dati > 2_000_000;
    }
    kill 'KILL', $pid if $scaduto || length $dati > 2_000_000;
    $main::USCITA = $? if waitpid($pid, 0) == $pid && !$scaduto;
    $dati = caratteri($dati);
    $dati .= "\n" . L("[fermato dopo $secondi secondi]", "[stopped after $secondi seconds]") . "\n" if $scaduto;
    return $dati;
}

sub scegli_lingua {
    my $v = $ENV{HML_LINGUA} || ($MAC ? prog(5, '/usr/bin/defaults', 'read', '-g', 'AppleLanguages') : '');
    $ITALIANO = $v =~ /([a-z]{2})/ && $1 eq 'it' ? 1 : 0;
}

# --------------------------------------------------------------------------
# Codice, cifratura, indirizzo: come hmlassist_rete.py
# --------------------------------------------------------------------------

my $ALFABETO = '23456789ABCDEFGHJKMNPQRSTVWXYZ';
my $SALE = 'hackmate-live/assistenza/1';
my $GIRI = 200_000;
my $MAX_CHIARO = 4_000_000;
my $MAX_MESSAGGIO = 280_000;

sub casuali {
    my $n = shift;
    open my $fh, '<:raw', '/dev/urandom' or die "/dev/urandom\n";
    my $dati = '';
    while (length $dati < $n) { sysread($fh, $dati, $n - length $dati, length $dati) or die "/dev/urandom\n" }
    return $dati;
}

sub nuovo_codice {
    my $c = '';
    while (length $c < 16) {
        my $b = ord casuali(1);
        $c .= substr $ALFABETO, $b % 30, 1 if $b < 240;    # 240 = 8 * 30: tutti i simboli con la stessa probabilità
    }
    return join '-', $c =~ /(.{4})/g;
}

sub normalizza_codice {
    my $c = uc shift;
    $c =~ s/[ \-\t\r\n]//g;
    return $c =~ /\A[$ALFABETO]{16}\z/ ? $c : '';
}

sub normalizza_indirizzo {    # solo HTTPS, tranne che verso questo stesso computer
    my $t = shift // '';
    $t =~ s/^\s+|\s+$//g;
    $t = "https://$t" if length $t && $t !~ m{://};
    return '' unless $t =~ m{\A(https?)://([A-Za-z0-9.-]+)(:[0-9]{1,5})?(/[^\s?#\@"'\\]*)?\z}i;
    my ($schema, $host, $porta, $via) = (lc $1, $2, $3 // '', $4 // '');
    return '' if $schema ne 'https' && $host !~ /\A(?:127\.0\.0\.1|localhost)\z/;
    $via =~ s{/(?:api\.php|index\.html)\z}{};
    $via =~ s{/+\z}{};
    return "$schema://$host$porta$via/";
}

sub cifra {    # le chiavi di una sessione, tutte dal codice. Verso 'a': da qui alla console; 'c': il contrario
    my $codice = normalizza_codice(shift) or die "codice non valido\n";
    my $u = hmac_sha256($SALE . pack('N', 1), $codice);
    my $radice = $u;
    for (2 .. $GIRI) { $u = hmac_sha256($u, $codice); $radice ^= $u }
    my %c = (sessione => substr unpack('H*', hmac_sha256('casella', $radice)), 0, 32);
    for my $v ('a', 'c') {
        $c{"cifra-$v"} = hmac_sha256("cifra-$v", $radice);
        $c{"firma-$v"} = hmac_sha256("firma-$v", $radice);
    }
    return \%c;
}

sub flusso {
    my ($c, $verso, $nonce, $dati) = @_;
    my $flusso = '';
    for (my $i = 0; $i * 64 < length $dati; $i++) { $flusso .= hmac_sha512($nonce . pack('N', $i), $c->{"cifra-$verso"}) }
    return $dati ^ substr $flusso, 0, length $dati;
}

my $JSON = JSON::PP->new->utf8->canonical;

sub chiudi {
    my ($c, $verso, $numero, $oggetto) = @_;
    my $z = Compress::Raw::Zlib::Deflate->new(-AppendOutput => 1);
    my $chiaro = '';
    $z->deflate($JSON->encode($oggetto), $chiaro);
    $z->flush($chiaro);
    my $nonce = casuali(16);
    my $corpo = pack('CQ>', 1, $numero) . $nonce . flusso($c, $verso, $nonce, $chiaro);
    return encode_base64($corpo . hmac_sha256($corpo, $c->{"firma-$verso"}), '');
}

sub apri {    # (numero, oggetto), o niente se il messaggio non è nostro, è stato toccato o non si legge
    my ($c, $verso, $testo) = @_;
    return if $testo !~ m{\A[A-Za-z0-9+/]+={0,2}\z} || length($testo) % 4;
    my $tutto = decode_base64($testo);
    return if length $tutto < 57;
    my ($corpo, $firma) = (substr($tutto, 0, -32), substr $tutto, -32);
    my $diverso = hmac_sha256($corpo, $c->{"firma-$verso"}) ^ $firma;
    return if $diverso =~ /[^\0]/;
    my ($versione, $numero) = unpack 'CQ>', $corpo;
    return if $versione != 1;
    my $chiuso = flusso($c, $verso, substr($corpo, 9, 16), substr $corpo, 25);
    my $z = Compress::Raw::Zlib::Inflate->new(-AppendOutput => 1, -LimitOutput => 1, -Bufsize => 65536);
    my ($chiaro, $stato) = ('', Z_OK);
    while ($stato == Z_OK || $stato == Z_BUF_ERROR) {
        my ($prima, $resto) = (length $chiaro, length $chiuso);
        $stato = $z->inflate($chiuso, $chiaro);
        return if length $chiaro > $MAX_CHIARO;
        last if $stato != Z_STREAM_END && length $chiaro == $prima && length $chiuso == $resto;
    }
    return if $stato != Z_STREAM_END;
    my $oggetto = eval { $JSON->decode($chiaro) };
    return ref $oggetto eq 'HASH' ? ($numero, $oggetto) : ();
}

# --------------------------------------------------------------------------
# Quello che non deve uscire da questo computer: le regole di hmlassist.py, più quelle del Mac
# --------------------------------------------------------------------------

my $ANSI = qr/\x1b(?:\[[0-?]*[ -\/]*[\@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[PX^_][^\x1b]*\x1b\\|[ -\/]*[0-~])/;
my $IPV4 = qr/(?<![\w.-])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\w-]|\.\d)/;
my $PUBBLICA = 'Hackmate2026!';    # la password proposta dalla guida: come LOGIN_BASE in hmlanathema.py
my @PRIVATI;    # numeri di serie, nome di chi usa il Mac, nome del computer, reti Wi-Fi...

sub senza_controlli {
    my $t = shift // '';
    $t =~ s/\r\n/\n/g;
    $t =~ s/$ANSI//g;
    $t =~ s/[\x00-\x08\x0b-\x1f\x7f]//g;
    return $t;
}

my $APPARECCHIO = qr/(?:iPhone|iPad|iPod|iMac|MacBook(?: Air| Pro)?|Mac(?: mini| Studio| Pro)?|AirPods(?: Pro| Max)?|Apple Watch)/;
sub ip_o_versione {    # quattro numeri in una riga che parla di versioni: restano solo se sono loro la versione
    my ($prima, $ip, $dopo) = @_;
    return $ip if $prima =~ /(?<![A-Za-z])v(?:er(?:s\w*)?)?\.?["']?\s*[:=(]*\s*["']?\z/i || $prima =~ /\bcom\.[\w.-]+\s*\(?\z/ || $dopo =~ /\A["')]*\s*ver/i;
    return '[ip]';
}

sub pulisci_mac {    # scritture che nella live non ci sono
    my $t = shift;
    $t =~ s/("?\b\w*Serial(?:Number)?\w*"?\s*=\s*)("[^"\n]*"|<[^>\n]*>|[^\s,}]+)/${1}[...]/gi;
    $t =~ s/(\bserial number \([^)\n]*\)\s*:\s*)\S+/${1}[...]/gi;
    $t =~ s/(\b(?:SSID\w*|(?:Wi-?Fi |AirPort )?Network(?: Name)?)"?\s*[:=]\s*)(?!["<\s]|\[\.\.\.\])[^\n]+/${1}[...]/gi;    # fino in fondo: può avere spazi
    $t =~ s/("?\b\w*(?:MACAddress|BSSID|SSID\w*|UDID|ECID|ChipID)"?\s*[:=]\s*)("[^"\n]*"|<[^>\n]*>|[^\s,}]+)/${1}[...]/gi;
    $t =~ s/(\bAuthorization"?\s*[:=]\s*)[^\n]+/${1}[...]/gi;
    $t =~ s/(\bBearer\s+)[\w.~+\/=-]{6,}/${1}[...]/gi;
    $t =~ s/(\b\w*(?:token|secret|api[_-]?key|access[_-]?key|cookie)"?\s*[:=]\s*)("[^"\n]*"|[^\s,;&}]+)/${1}[...]/gi;
    $t =~ s/(\bS\/?N"?\s*[:=]\s*)("[^"\n]*"|[^\s,;}]+)/${1}[...]/gi;
    $t =~ s/(?<![\w:])[0-9a-f]{1,2}(?::[0-9a-f]{1,2}){5}(?![\w:])/[mac]/gi;
    $t =~ s/(?<![\w.])(?=[0-9.]*[a-f])[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}(?![\w.])/[mac]/gi;
    $t =~ s/(?<![0-9A-Za-z-])(?=\d*[a-f])(?=[a-f]*\d)[0-9a-f]{12}(?![0-9A-Za-z-])/[mac]/gi;    # col trattino è un UUID, con 0x un indirizzo di memoria
    $t =~ s/(\b(?:mac|ether|address|indirizzo)\b\W{1,4})\d{12}\b/${1}[mac]/gi;
    $t =~ s/(\b(?:S\/N|Serial(?: No\.?| Number)?)\s+)(?=[A-Z0-9]*\d)[A-Z0-9]{8,}\b/${1}[...]/gi;
    $t =~ s/(?<![0-9A-Za-z])[0-9a-f]{32}(?![0-9A-Za-z])/[uuid]/gi;
    $t =~ s/(\b(?:join(?:ed|ing)?|left|leaving|(?:dis)?connected (?:to|from)|associated (?:to|with)) (?:the )?(?:Wi-?Fi |wireless )?network:? )[^\n]+/${1}[...]/gi;
    $t =~ s/\b($APPARECCHIO) \((?!\d|[^)\n]*(?:inch|pollici|Retina|Late |Early |Mid |gen))[^)\n]+\)/$1 [...]/g;
    $t =~ s/\b($APPARECCHIO) (?:di|de|von|of) [^\n"',;()]+/$1 [...]/g;
    $t =~ s/[^\s"'(]+['\x{2019}]s (?=$APPARECCHIO\b)/[...] /g;
    return join "\n", map { my $r = $_; $r =~ s/($IPV4)/ip_o_versione($`, $1, $')/ge if $r =~ /\bver(?:s\w*)?\b/i; $r } split /\n/, $t, -1;
}

sub pulisci_live {    # le stesse regole, nello stesso ordine, di hmlassist._pulisci
    my ($t, @privati) = @_;
    for my $v (@privati) { $t =~ s/(?<!\w)\Q$v\E(?!\w)/[privato]/gi }
    $t =~ s{https?://[^\s"'<>]*(?:/p/|[?])[^\s"'<>]*}{[url]}g;
    $t =~ s{(https?://)[^\s/\@"']+\@}{${1}[...]\@}g;
    $t =~ s/\b(?:gh[pousr]_|github_pat_)\w{20,}/[token]/g;
    $t =~ s/\b[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}\b/[uuid]/g;
    $t =~ s/\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b/[mac]/g;
    $t =~ s/(?<![\w:.])(?=[0-9A-Fa-f:]*[0-9])(?:[0-9A-Fa-f]{1,4}:){3,7}(?::?[0-9A-Fa-f]{1,4})(?![\w:])/[ip]/g;
    $t =~ s/(?<![\w:.])[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4})*::(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4})*)?(?![\w:])/[ip]/g;
    $t =~ s/\b[\w.+-]+\@[\w-]+(?:\.[\w-]+)+\b/[email]/g;
    $t =~ s/\b((?:system|board|disk|chassis)?[ _-]?serial(?:[ _-]?(?:number|no|num))?|s\/n|mlb|smuuid|systemuuid|ssid|psk|passphrase|password|passwd)("?\s*[:=]\s*)("[^"\n]*"|\S+)/${1}${2}[...]/gi;
    $t =~ s{(/(?:Users|home)/)(?!Shared\b)[^/\s"':,;)\]]+}{${1}[utente]}g;
    return join "\n", map { /\bver(?:s\w*)?\b/i ? $_ : s/$IPV4/[ip]/gr } split /\n/, $t, -1;
}

sub pulisci { return pulisci_live(pulisci_mac(senza_controlli($_[0])), @PRIVATI) }

sub pulisci_tutto {
    my $v = shift;
    return { map { $_ => pulisci_tutto($v->{$_}) } keys %$v } if ref $v eq 'HASH';
    return [map { pulisci_tutto($_) } @$v] if ref $v eq 'ARRAY';
    return $v if !defined $v || ref $v || $v =~ /\A-?[0-9]+\z/;
    return pulisci($v);
}

# Nomi che non dicono niente di una persona: l'utente creato da Anathema si chiama «anathema», e toglierlo toglierebbe
# proprio i nomi dei driver da guardare.
my %COMUNI = map { $_ => 1 } qw(anathema hackmate admin administrator user utente root apple mac macos m27 shared system data
    preboot recovery update vm localhost unknown none keyboard mouse trackpad bluetooth), 'macintosh hd', 'macos base system', 'macintosh hd - data', 'm27 - data';

sub valori_privati {
    my @utente = getpwuid $<;
    my @v = ($PUBBLICA, $utente[0], (split /,/, caratteri($utente[6]))[0]);
    if ($MAC) {
        push @v, prog(8, '/usr/sbin/ioreg', '-rd1', '-c', 'IOPlatformExpertDevice') =~ /"IOPlatform(?:SerialNumber|UUID)" = "([^"]+)"/g;
        for my $n ('ComputerName', 'LocalHostName', 'HostName') {
            my $t = prog(5, '/usr/sbin/scutil', '--get', $n);
            push @v, righe($t) if $t !~ /not set|error/i;
        }
        for my $porta (prog(8, '/usr/sbin/networksetup', '-listallhardwareports') =~ /Hardware Port: Wi-Fi\s*\nDevice: (\S+)/g) {
            my @reti = righe(prog(8, '/usr/sbin/networksetup', '-listpreferredwirelessnetworks', $porta));
            push @v, @reti[1 .. $#reti] if @reti > 1;
            push @v, prog(8, '/usr/sbin/networksetup', '-getairportnetwork', $porta) =~ /Network: (.+)/;
            push @v, prog(8, '/usr/sbin/ipconfig', 'getsummary', $porta) =~ /^\s*SSID : (.+)/m;
        }
        push @v, prog(25, '/usr/sbin/system_profiler', 'SPSerialATADataType', 'SPNVMeDataType') =~ /Serial Number: (.+)/g;
        push @v, prog(20, '/usr/sbin/system_profiler', 'SPBluetoothDataType') =~ /^\s+(\S.*):\n\s+Address:/mg;      # «iPhone di...», cuffie
        if (opendir my $d, '/Volumes') { push @v, map { caratteri($_) } grep { !/^\./ } readdir $d }
    }
    my %visto;
    for (@v) {
        next unless defined;
        s/^\s+|\s+$//g;
        next if length($_) < 3 || $COMUNI{lc $_} || /\A(.)\1*\z/;
        $visto{$_} = 1;
    }
    return sort { length $b <=> length $a || $a cmp $b } keys %visto;
}

# --------------------------------------------------------------------------
# I controlli: leggono e basta. Ognuno dà (livello, testo, dettagli). Livelli: ok, avviso, errore.
# --------------------------------------------------------------------------

my $LAUNCHD = $ENV{HML_LAUNCHD_LOG} || '/private/var/log/com.apple.xpc.launchd/launchd.log';
my $METAL = $ENV{HML_METAL_LOG} || '/private/var/tmp/HMLMetal.log';
my $MAX_REGISTRO = 15_000_000;   # byte letti dalla fine di un registro: launchd.log cresce di circa 3 MB l'ora
my $MAX_SEZIONE = 120_000;       # caratteri di un controllo

sub sezione { my ($nome, $t) = @_; $t =~ s/\s+\z//; return "== $nome\n" . ($t =~ /\S/ ? $t : L('(niente)', '(nothing)')) . "\n\n" }
sub sysctl { my $t = prog(5, '/usr/sbin/sysctl', '-n', $_[0]); $t =~ s/\s+\z//; return $t =~ /unknown oid/ ? '' : $t }

sub controllo_sistema {
    my ($attivi, $tutti, $argomenti) = (sysctl('hw.activecpu'), sysctl('hw.ncpu'), sysctl('kern.bootargs'));
    my $uno = $argomenti =~ /\bcpus=1\b/;
    my ($prodotto) = prog(5, '/usr/bin/sw_vers') =~ /ProductVersion:\s*(\S+)/;
    my $d = sezione(L('Versione', 'Version'), prog(5, '/usr/bin/sw_vers') . prog(5, '/usr/bin/uname', '-mrs'));
    $d .= sezione(L('Processori', 'Processors'), L('attivi', 'active') . " $attivi, " . L('visti', 'seen') . " $tutti\n" . sysctl('machdep.cpu.brand_string') . "\n"
        . L('memoria', 'memory') . ' ' . int((sysctl('hw.memsize') || 0) / 1048576) . ' MB');
    $d .= sezione(L('Argomenti di avvio', 'Boot arguments'), "kern.bootargs: $argomenti\nnvram: " . prog(5, '/usr/sbin/nvram', 'boot-args'));
    $d .= sezione(L('Acceso da', 'Up since'), prog(5, '/usr/bin/uptime') . 'kern.boottime: ' . sysctl('kern.boottime') . "\n" . prog(5, '/bin/date'));
    $d .= sezione(L('Programmi che lavorano di più', 'Busiest programs'), join "\n", prime(13, righe(prog(10, '/bin/ps', '-Aro', 'pcpu,pmem,etime,ucomm'))));
    return ($uno ? 'avviso' : 'ok', 'macOS ' . ($prodotto // '?') . ', ' . L('processori attivi: ', 'active processors: ') . $attivi
        . ($uno ? L(' (gli argomenti di avvio ne lasciano uno)', ' (the boot arguments leave one)') : ''), $d);
}

sub controllo_driver {
    my @nomi = map { my @c = split; @c > 6 && $c[0] =~ /^\d+$/ ? "$c[5] $c[6]" : () } righe(prog(30, '/usr/sbin/kextstat', '-l'));
    my @nostri = grep { !/^com\.apple\./ } @nomi;
    my @apple = grep { /^com\.apple\..*(?:Intel|Graphics|AMD|HDA|Audio|Ethernet|Network|80211|WLAN|Bluetooth|USB|NVMe|AHCI|Framebuffer|IOAccel)/i } @nomi;
    return (@nostri ? 'ok' : 'avviso', L('Caricati: ', 'Loaded: ') . @nomi . L(', non di Apple: ', ', not from Apple: ') . @nostri,
        sezione(L('Non di Apple', 'Not from Apple'), join "\n", @nostri)
        . sezione(L('Di Apple: grafica, audio, rete, USB, dischi', 'From Apple: graphics, audio, network, USB, disks'), join "\n", @apple));
}

sub conta_classi {
    my @r;
    for my $c (@_) { my $n = () = prog(15, '/usr/sbin/ioreg', '-w0', '-r', '-d', '1', '-c', $c) =~ /\+-o/g; push @r, "$c: $n" }
    return join "\n", @r;
}

sub controllo_grafica {
    my $schermo = prog(60, '/usr/sbin/system_profiler', 'SPDisplaysDataType');
    my $metal = $schermo =~ /Metal[^:\n]*:\s*(?!Not|No\b|Unsupported)\S/i;
    my $d = sezione('system_profiler', $schermo);
    $d .= sezione(L('Pezzi avviati (quanti)', 'Started pieces (how many)'),
        conta_classi(qw(HMLGraficaIntel AppleIntelFramebuffer IntelAccelerator IOAccelerator IOFramebuffer IODisplayConnect)));
    for my $c ('HMLGraficaIntel', 'AppleIntelFramebuffer', 'IOAccelerator') {
        my @r = grep { /\+-o|"(?:AAPL,ig-platform-id|IOClass|HML\w*|model|device-id|MetalPluginName|VRAM,totalMB|IOGLBundleName|IOFB\w*Mode\w*)"/ }
            righe(prog(20, '/usr/sbin/ioreg', '-w0', '-r', '-d', '1', '-c', $c));
        $d .= sezione("ioreg $c", join "\n", map { substr $_, 0, 300 } prime(40, @r)) if @r;
    }
    my @m = controllo_metal();
    $d .= sezione('HMLMetal.log', "$m[1]\n" . join "\n", fine(60, righe($m[2])));
    return ($metal ? 'ok' : 'avviso', $metal ? L('Metal risulta presente', 'Metal is present') : L('macOS non vede Metal', 'macOS does not see Metal'), $d);
}

sub controllo_metal {
    return ('avviso', L('HMLMetal.log non c\'è: i driver Metal di HackMate non hanno scritto niente', 'No HMLMetal.log: HackMate\'s Metal drivers wrote nothing'), '') unless -e $METAL;
    return ('errore', L('HMLMetal.log c\'è ma non si può leggere', 'HMLMetal.log exists but cannot be read'), '') unless -r $METAL;
    my @r = righe(caratteri(leggi_byte($METAL, $MAX_REGISTRO, 1)));
    my @male = grep { /errore|error|fallit|fail|crash|rifiutat|panic/i && !/\b0 (?:errori|errors|fallit\w*|failed)\b|(?:errori|fallit\w*)[ :=]+0\b/i } @r;
    my $quando = strftime('%Y-%m-%d %H:%M:%S', localtime((stat $METAL)[9]));
    return (@male ? 'avviso' : 'ok', L('Ultima scrittura ', 'Last written ') . "$quando, " . L('righe: ', 'lines: ') . @r . L(', da guardare: ', ', to look at: ') . @male,
        sezione(L('Righe da guardare', 'Lines to look at'), join "\n", fine(60, @male)) . sezione(L('Inizio', 'Start'), join "\n", prime(40, @r))
        . sezione(L('Fine', 'End'), join "\n", fine(300, @r)));
}

sub usciti_male {    # dalle righe di launchd.log: (riassunto, righe, avvii). Uguale a hmlassist.usciti_male
    my (%conta, %ultimo, @righe, @avvii);
    for my $r (@_) {
        my $ora = $r =~ /^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)/ ? $1 : '?';
        push @avvii, $ora if $r =~ /BOOT_TIME/;
        next unless $r =~ /^(.*?)\bexited (?:due to|with|abnormally:?)\s+([^|,]+)/;
        my ($prima, $motivo) = ($1, $2);
        $motivo =~ s/\s+\z//;
        next if $motivo =~ /\ASIG(?:TERM|KILL)\b|\bexit\(0\)|\bcode:? ?0\z/;
        my @nomi = $prima =~ m{([A-Za-z][\w.-]*\w) ?\[\d+\]}g;
        @nomi = $prima =~ m{\((?:[^()]*/)?([\w.-]+)\)} unless @nomi;
        my $chi = (@nomi ? $nomi[-1] : '?') . ": $motivo";
        $conta{$chi}++;
        $ultimo{$chi} = $ora;
        push @righe, $r;
    }
    my @riassunto = map { "$conta{$_}x  $_  (" . L('ultima', 'last') . " $ultimo{$_})" } sort { $conta{$b} <=> $conta{$a} || $a cmp $b } keys %conta;
    return (\@riassunto, \@righe, \@avvii);
}

sub controllo_uscite {
    my @tutte = righe(caratteri(leggi_byte($LAUNCHD, $MAX_REGISTRO)));
    my ($riassunto, $righe, $avvii) = usciti_male(@tutte);
    my $d = -r $LAUNCHD ? '' : L('launchd.log non si può leggere', 'launchd.log cannot be read') . "\n\n";
    $d .= sezione(L('Avvii nel registro', 'Boots in the log'), join "\n", @$avvii);
    $d .= sezione(L('Processi di sistema usciti male', 'System processes that exited badly'), join "\n", prime(80, @$riassunto));
    $d .= sezione(L('Le righe, con l\'ora', 'The lines, with the time'), join "\n", map { substr $_, 0, 400 } fine(150, @$righe));
    $d .= sezione('WindowServer, loginwindow', join "\n", map { substr $_, 0, 300 } fine(60, grep { /com\.apple\.(?:WindowServer|loginwindow)\b/ } @tutte));
    $d .= sezione(L('launchctl: ultima uscita diversa da zero (di questo utente)', 'launchctl: last exit other than zero (this user)'),
        join "\n", prime(40, grep { !/^\S+\s+(?:0|-9|-15|Status)\s/ } righe(prog(15, '/bin/launchctl', 'list'))));
    my $grave = grep { /WindowServer|loginwindow|coreaudiod|configd/ } @$riassunto;
    return ($grave ? 'errore' : @$riassunto || !@tutte ? 'avviso' : 'ok', L('Uscite anomale: ', 'Bad exits: ') . @$righe
        . ($grave ? L(', anche di processi principali', ', main processes included') : ''), $d);
}

sub controllo_launchd {
    my @r = righe(caratteri(leggi_byte($LAUNCHD, 200_000)));
    return ('errore', L('launchd.log non si può leggere', 'launchd.log cannot be read'), '') unless @r;
    return ('ok', L('La fine di launchd.log', 'The end of launchd.log'), join "\n", fine(700, @r));
}

sub controllo_audio {
    my $t = prog(60, '/usr/sbin/system_profiler', 'SPAudioDataType');
    my $uscita = $t =~ /Output Channels|Default Output Device: Yes/;
    my $d = sezione('system_profiler', $t) . sezione(L('Pezzi avviati (quanti)', 'Started pieces (how many)'),
        conta_classi(qw(IOAudioHDAController IOAudioHDACodec IOHDACodecDevice AppleHDAController IOAudioEngine IOAudioDevice)));
    $d .= sezione('coreaudiod', join "\n", grep { /coreaudiod/ } righe(prog(10, '/bin/ps', '-Ao', 'pid,etime,ucomm')));
    return ($uscita ? 'ok' : 'avviso', $uscita ? L('C\'è almeno un\'uscita audio', 'There is at least one audio output') : L('Nessuna uscita audio', 'No audio output'), $d);
}

sub controllo_rete {
    my ($schede, $con) = ('', 0);
    my %porta = reverse prog(8, '/usr/sbin/networksetup', '-listallhardwareports') =~ /Hardware Port: (.+)\nDevice: (\S+)/g;
    for my $i (split ' ', prog(5, '/sbin/ifconfig', '-l')) {
        next if $i !~ /^(?:en|bridge|awdl|utun)\d/;
        my $c = prog(5, '/sbin/ifconfig', $i);
        my $ip = $c =~ /^\s*inet \d/m;
        $con++ if $ip && $i =~ /^en/;
        $schede .= "$i (" . ($porta{$i} // '?') . '): ' . join(', ', $c =~ /^\s*(status: .+|media: .+)$/mg, $ip ? L('con indirizzo', 'has address') : L('senza indirizzo', 'no address')) . "\n";
    }
    my $d = sezione(L('Schede', 'Adapters'), $schede);
    $d .= sezione(L('Uscita verso Internet', 'Route to the Internet'), join "\n", prog(8, '/sbin/route', '-n', 'get', 'default') =~ /^\s*((?:interface|flags): .+)$/mg);
    $d .= sezione('Wi-Fi', join "\n", grep { /^\s*(?:Card Type|Firmware Version|Status|Supported PHY Modes|Software Versions|CoreWLAN|IO80211 Family):/ }
        righe(prog(40, '/usr/sbin/system_profiler', 'SPAirPortDataType')));    # solo queste: le altre hanno i nomi delle reti
    my @prove = map { "$_ " . prog(20, '/usr/bin/curl', '-q', '-sS', '-o', '/dev/null', '--max-time', 15, '-w', '%{http_code} %{time_total}s', $_) }
        'https://www.apple.com/', 'https://github.com/';
    $d .= sezione(L('Prove', 'Tests'), join "\n", @prove);
    my $web = grep { m{/ [23]\d\d } } @prove;
    return ($web ? 'ok' : 'errore', $web ? L('Internet funziona', 'The Internet works') : $con ? L('C\'è un indirizzo ma Internet non risponde', 'There is an address but the Internet does not answer')
        : L('Nessuna scheda con un indirizzo', 'No adapter has an address'), $d);
}

sub plist {    # un elenco di proprietà XML, come quello di diskutil
    my @t = $_[0] =~ m{<(/?\w+)(?:\s[^>]*?)?(/?)>([^<]*)}g;
    my $valore;
    $valore = sub {
        my ($nome, $vuoto, $testo) = splice @t, 0, 3;
        return undef unless defined $nome;
        if ($nome eq 'dict' || $nome eq 'array') {
            my @dentro;
            while (!$vuoto && @t && $t[0] !~ m{^/}) { push @dentro, $valore->() }
            splice @t, 0, 3 unless $vuoto;
            return \@dentro if $nome eq 'array';
            push @dentro, undef if @dentro % 2;
            return {@dentro};
        }
        splice @t, 0, 3 unless $vuoto;                     # la chiusura
        return $nome eq 'true' ? 1 : $nome eq 'false' ? 0 : $testo;
    };
    splice @t, 0, 3 while @t && $t[0] ne 'dict';
    return @t ? $valore->() : {};
}

sub formato {    # il tipo scritto nella tabella delle partizioni, detto in chiaro. Mai il nome del volume
    my $t = shift // '';
    return L('Mac OS esteso cifrato (CoreStorage)', 'encrypted Mac OS Extended (CoreStorage)') if $t eq 'Apple_CoreStorage';
    return L('Mac OS esteso (HFS+)', 'Mac OS Extended (HFS+)') if $t =~ /^(?:Apple_HFS|48465300-)/;
    return L('APFS, forse cifrato', 'APFS, maybe encrypted') if $t =~ /^(?:Apple_APFS|7C3457EF-)/;
    return L('FAT, exFAT o NTFS', 'FAT, exFAT or NTFS') if $t =~ /^(?:Microsoft Basic Data|EBD0A0A2-B9E5-4433-87C0-68B6B72699C7)$/i;      # nella GPT è lo stesso tipo
    return L('NTFS o exFAT', 'NTFS or exFAT') if $t eq 'Windows_NTFS';
    return 'FAT' if $t =~ /FAT/;
    return L('Linux, per esempio ext4', 'Linux, for example ext4') if $t =~ /^(?:Linux|0FC63DAF-)/;
    return $t =~ /\A[\w ]{1,30}\z/ ? $t : L('sconosciuto', 'unknown');
}

# Le memorie attaccate all'USB: (uscita di ioreg, uscita di diskutil list -plist) -> { presa, veloce, id, dischi, monta, formati }.
# Dai due testi si prendono solo questi campi: seriali e nomi restano fuori.
sub memorie_usb {
    my ($io, $elenco) = @_;
    my (@pila, @voci, %usb, %disco, %parte);
    for (split /\n/, $io) {
        if (/^([ |]*)\+-o .*?<class (\w+)/) {
            my ($dove, $classe) = (length $1, $2);
            pop @pila while @pila && $pila[-1]{dove} >= $dove;
            push @voci, { dove => $dove, classe => $classe, p => {}, su => $pila[-1] };
            push @pila, $voci[-1];
        }
        elsif (@voci && /^[ |]*"([^"]+)" = "?(.*?)"?\s*$/) { $voci[-1]{p}{$1} = $2 }
    }
    for my $v (@voci) {
        my $d = $v;
        $d = $d->{su} while $d && $d->{classe} !~ /^IOUSB(?:Host)?Device$/;
        next if !$d || ($d->{p}{locationID} // '') !~ /^\d+$/;
        my $u = $usb{ $d->{p}{locationID} } ||= { p => $d->{p}, dischi => {} };       # dietro un hub esce più volte
        $u->{memoria} = 1 if ($v->{p}{bInterfaceClass} // '') eq '8';
        $u->{dischi}{ $v->{p}{'BSD Name'} } = 1 if $v->{classe} eq 'IOMedia' && ($v->{p}{Whole} // '') eq 'Yes' && ($v->{p}{'BSD Name'} // '') =~ /^disk\d+$/;
    }
    for my $v (@voci) {                                    # le partizioni come le vede il kernel: servono se diskutil non sa niente del disco
        next if $v->{classe} ne 'IOMedia' || ($v->{p}{Whole} // '') ne 'No' || ($v->{p}{'BSD Name'} // '') !~ /^(disk\d+)s\d+$/;
        $parte{$1}{ $v->{p}{'BSD Name'} } = $v->{p}{Content} // '';
    }
    my $tutti = plist($elenco)->{AllDisksAndPartitions};
    $tutti = [] unless ref $tutti eq 'ARRAY';
    my %montato;                                           # le partizioni con dentro un contenitore APFS che ha un volume montato
    for my $c (@$tutti) {
        next unless grep { defined $_->{MountPoint} } @{ $c->{APFSVolumes} || [] };
        $montato{ $_->{DeviceIdentifier} } = 1 for @{ $c->{APFSPhysicalStores} || [] };
    }
    $disco{ $_->{DeviceIdentifier} // '' } = $_ for @$tutti;
    my @esito;
    for my $dove (sort { $a <=> $b } keys %usb) {
        my ($u, $p) = ($usb{$dove}, $usb{$dove}{p});
        next unless $u->{memoria} || %{ $u->{dischi} };
        my $presa = join '.', map { hex } split //, sprintf('%08x', $dove) =~ s/\A..//r =~ s/0+\z//r;
        my $veloce = ($p->{UsbLinkSpeed} // '') =~ /^(\d+)$/ && $1 ? $1 / 1e6
            : ($p->{'Device Speed'} // '') =~ /^([0-5])$/ ? (1.5, 12, 480, 5000, 10000, 20000)[$1]
            : ($p->{USBSpeed} // '') =~ /^([1-6])$/ ? (0, 12, 1.5, 480, 5000, 10000, 20000)[$1] : 0;
        my %m = (presa => $presa || '?', veloce => $veloce ? ($veloce >= 1000 ? $veloce / 1000 . ' Gb/s' : "$veloce Mb/s") : L('velocità ignota', 'unknown speed'),
            id => sprintf('%04x:%04x', map { /^\d+$/ ? $_ : 0 } map { $_ // 0 } @$p{qw(idVendor idProduct)}), dischi => [sort keys %{ $u->{dischi} }], monta => 0, ignota => 0, formati => []);
        for my $n (@{ $m{dischi} }) {
            my $d = $disco{$n};
            if (!$d) {                                     # c'è in /dev, ma il servizio che monta i dischi non l'ha mai annunciato
                $m{ignota} = @$tutti ? 1 : 2;              # 2: diskutil non ha detto proprio niente
                push @{ $m{formati} }, map { formato($_) } grep { !/^(?:EFI$|C12A7328-)/i } map { $parte{$n}{$_} } sort keys %{ $parte{$n} || {} };
                next;
            }
            my @parti = @{ $d->{Partitions} || [] };
            for my $x (@parti ? @parti : $d) {
                $m{monta}++ if defined $x->{MountPoint} || $montato{ $x->{DeviceIdentifier} // '' };
                push @{ $m{formati} }, formato($x->{Content}) unless ($x->{Content} // '') eq 'EFI' && @parti > 1 || !@parti && ($x->{Content} // '') =~ /_scheme$|\A\z/;
            }
        }
        my %gia;
        $m{formati} = [grep { !$gia{$_}++ } @{ $m{formati} }];
        push @esito, \%m;
    }
    return @esito;
}

sub verdetto_usb {    # macOS con Anathema non avvisa quando una chiavetta non si legge: lo si dice qui
    my @m = @_;
    return ('avviso', L('Nessuna chiavetta vista, nemmeno in ioreg. Se ce n\'è una inserita, il guasto è prima del formato: presa, cavo o chiavetta. Provala in un\'altra presa, senza hub',
        'No stick seen, not even in ioreg. If one is plugged in, the fault comes before the format: port, cable or stick. Try another port, without a hub')) unless @m;
    my ($male, @r) = (0);
    for my $m (@m) {
        my $t = L('Presa ', 'Port ') . "$m->{presa}, $m->{veloce}: ";
        if ($m->{monta}) { push @r, $t . L('si legge', 'readable'); next }
        $male++;
        push @r, $t . (!@{ $m->{dischi} } ? L('vista, ma non dà nessun disco', 'seen, but it gives no disk')
            : $m->{ignota} ? ($m->{ignota} == 2 ? L('vista, ma diskutil non risponde e non si sa se è aperta', 'seen, but diskutil does not answer and it is not known if it is open')
                    : (grep { /^FAT$|HFS\+|^APFS/ } @{ $m->{formati} }) ? L('vista e leggibile, ma non aperta da macOS (manca in diskutil list)', 'seen and readable, but not opened by macOS (missing from diskutil list)')
                    : L('vista, ma non aperta da macOS (manca in diskutil list)', 'seen, but not opened by macOS (missing from diskutil list)')) . L('. Formato: ', '. Format: ')
                . (join(' + ', @{ $m->{formati} }) || L('non si ricava da qui', 'cannot be told from here'))
            : L('vista ma non leggibile, formato: ', 'seen but not readable, format: ') . (join(' + ', @{ $m->{formati} }) || L('nessuno riconosciuto', 'none recognized')));
    }
    return ($male ? 'avviso' : 'ok', join '; ', @r);
}

sub controllo_usb {
    my @m = memorie_usb(prog(30, '/usr/sbin/ioreg', '-w0', '-l', '-r', '-c', 'IOUSBHostDevice'), prog(25, '/usr/sbin/diskutil', 'list', '-plist'));
    my @r = map { s/\s*<class.*//r } grep { /\+-o|"(?:PortNum|Device Speed|USBSpeed|idVendor|idProduct)"/ } righe(prog(20, '/usr/sbin/ioreg', '-w0', '-l', '-p', 'IOUSB'));
    my ($livello, $t) = verdetto_usb(@m);
    return ($livello, $t, sezione(L('Memorie USB', 'USB storage'), join "\n", map { "$_->{id}  " . (verdetto_usb($_))[1] . "  (@{ $_->{dischi} })" } @m)
        . sezione(L('Tutto l\'USB', 'All of USB'), join "\n", map { substr $_, 0, 200 } prime(400, @r)));
}

sub riassunto_arresto {    # le righe utili di un .ips o .panic
    my $t = caratteri(leggi_byte($_[0], 1_500_000));
    if ($t =~ /"panicString"\s*:\s*"((?:[^"\\]|\\.)*)"/) { $t = $1; $t =~ s/\\n/\n/g; $t =~ s/\\(.)/$1/g; $t = "panic\n$t" }
    return join "\n", map { substr $_, 0, 220 } prime(46, righe($t)) if $t =~ /^panic\b|Kernel Extensions in backtrace/m;
    my @r;
    for my $k (qw(procName timestamp captureTime uptime faultingThread)) { push @r, "$k: $1" if $t =~ /"$k"\s*:\s*"?([^",\n]+)/ }
    for my $k (qw(exception termination asi)) { push @r, "$k: $1" if $t =~ /"$k"\s*:\s*\{([^}]*)\}/ }
    my @f = $t =~ /"symbol"\s*:\s*"([^"]+)"/g;
    push @r, 'symbols: ' . join ' < ', prime(15, @f) if @f;
    return join "\n", map { substr $_, 0, 600 } @r;
}

sub controllo_arresti {
    my @file;
    for my $dir ('/Library/Logs/DiagnosticReports', "$ENV{HOME}/Library/Logs/DiagnosticReports", '/Library/Logs/DiagnosticReports/Retired') {
        opendir my $d, $dir or next;
        push @file, map { [caratteri($_), (stat "$dir/$_")[9] || 0, "$dir/$_"] } grep { /\.(?:ips|panic|crash)$/ } readdir $d;
    }
    @file = sort { $b->[1] <=> $a->[1] } @file;
    my @panic = grep { $_->[0] =~ /panic/i } @file;
    my %conta;
    $conta{ $_->[0] =~ s/[-_]\d{4}-\d\d-\d\d.*//r }++ for @file;
    my $d = sezione(L('Quanti, per programma', 'How many, by program'), join "\n", map { "$conta{$_}x  $_" } sort { $conta{$b} <=> $conta{$a} || $a cmp $b } keys %conta);
    for my $f (prime(2, @panic), prime(10, grep { $_->[0] !~ /panic/i } @file)) {
        $d .= sezione("$f->[0], " . strftime('%Y-%m-%d %H:%M:%S', localtime $f->[1]), -r $f->[2] ? riassunto_arresto($f->[2]) : L('non si può leggere', 'cannot be read'));
    }
    return (@panic ? 'errore' : @file ? 'avviso' : 'ok', L('Arresti: ', 'Crashes: ') . @file . L(', blocchi del kernel: ', ', kernel panics: ') . @panic, $d);
}

sub controllo_kernel {
    my @r = righe(prog(90, '/usr/bin/log', 'show', '--last', '15m', '--style', 'compact', '--predicate',
        'processID == 0 AND (messageType == error OR messageType == fault OR eventMessage CONTAINS[c] "fail" OR eventMessage CONTAINS "Anathema" OR eventMessage CONTAINS "HML")'));
    return (@r > 1 ? 'avviso' : 'ok', L('Righe del kernel negli ultimi 15 minuti: ', 'Kernel lines in the last 15 minutes: ') . @r, join "\n", map { substr $_, 0, 400 } fine(300, @r));
}

sub controllo_anathema {
    my $d = sezione(L('Interruttori (sysctl)', 'Switches (sysctl)'), join "\n", prime(60, grep { /anx|anathema/i } righe(prog(15, '/usr/sbin/sysctl', '-a'))));
    my @tracce;
    for my $f (glob '/private/var/db/anathema* /private/var/db/.anathema* /private/var/log/anathema* /private/var/tmp/anathema*') {
        my @s = stat $f or next;
        push @tracce, "$f, $s[7] byte, " . strftime('%Y-%m-%d %H:%M', localtime $s[9]);
    }
    $d .= sezione(L('Tracce', 'Traces'), join "\n", @tracce);
    for my $f (glob '/Library/Logs/HackMate/*.log /Library/Logs/Anathema/* /private/var/log/anathema*') {
        $d .= sezione($f, join "\n", fine(80, righe(caratteri(leggi_byte($f, 200_000))))) if -f $f && -r $f;
    }
    for my $c ('AnathemaRE', 'AnathemaEM', 'AnathemaWiFi', 'AnathemaRGE') {
        my @r = grep { /Anathema\w* state|"(?:Link|State|Error)\w*"/i } righe(prog(10, '/usr/sbin/ioreg', '-w0', '-r', '-d', '1', '-c', $c));
        $d .= sezione($c, join "\n", map { substr $_, 0, 400 } prime(30, @r)) if @r;
    }
    my @kext = map { my @c = split; @c > 6 ? "$c[5] $c[6]" : () } grep { /anathema|hackmate|HML/i } righe(prog(30, '/usr/sbin/kextstat', '-l'));
    return (@kext ? 'ok' : 'avviso', L('Kext di Anathema e HackMate: ', 'Anathema and HackMate kexts: ') . @kext, $d . sezione('kext', join "\n", @kext));
}

sub controllo_spazio {
    my $df = prog(10, '/bin/df', '-h', '/');
    my ($uso) = $df =~ /(\d+)%/;
    # i nomi dei volumi possono dire qualcosa di chi usa il Mac: restano tipo, misura e identificativo
    my @dischi = map { /^\s*(\d+:)\s+(\S+).*?([*+]?[\d.]+ [KMGT]?B)\s+(\S+)\s*$/ ? sprintf('  %-4s%-28s%12s  %s', $1, $2, $3, $4) : /^\/dev\// ? $_ : () }
        righe(prog(25, '/usr/sbin/diskutil', 'list'));
    return (defined $uso && $uso > 92 ? 'avviso' : 'ok', L('Disco di macOS usato al ', 'macOS disk used: ') . ($uso // '?') . '%', sezione('df', $df) . sezione('diskutil list', join "\n", @dischi));
}

my @CONTROLLI = (
    ['sistema', 'Versione, processori, argomenti di avvio', 'Version, processors, boot arguments', \&controllo_sistema],
    ['uscite', 'Processi usciti male (launchd)', 'Processes that exited badly (launchd)', \&controllo_uscite],
    ['grafica', 'Grafica e Metal', 'Graphics and Metal', \&controllo_grafica],
    ['metal', 'Registro HMLMetal', 'HMLMetal log', \&controllo_metal],
    ['driver', 'Driver caricati (kext)', 'Loaded drivers (kexts)', \&controllo_driver],
    ['audio', 'Audio', 'Audio', \&controllo_audio],
    ['rete', 'Rete', 'Network', \&controllo_rete],
    ['usb', 'USB: chiavette viste e leggibili', 'USB: sticks seen and readable', \&controllo_usb],
    ['arresti', 'Arresti e blocchi recenti', 'Recent crashes and panics', \&controllo_arresti],
    ['anathema', 'Registri di Anathema e HackMate', 'Anathema and HackMate logs', \&controllo_anathema],
    ['spazio', 'Dischi e spazio', 'Disks and space', \&controllo_spazio],
    ['kernel', 'Errori del kernel', 'Kernel errors', \&controllo_kernel],
    ['launchd', 'Fine di launchd.log', 'End of launchd.log', \&controllo_launchd],
);
my $RAPPORTO = 'rapporto-mac';    # li fa tutti, salva il file sul Mac e lo manda
sub controlli { return ([$RAPPORTO, L('Rapporto completo del Mac', 'Full Mac report')], map { [$_->[0], L(@$_[1, 2])] } @CONTROLLI) }
sub passi {    # aspettano il sì di chi è davanti
    return (['efi', L('Leggi il registro di avvio di Anathema (chiede la password)', 'Read Anathema\'s boot log (asks for the password)')],
        ['comandi', L('Chiedi il controllo completo', 'Ask for full control')]);
}

sub fai_controllo {
    my $id = shift;
    my ($c) = grep { $_->[0] eq $id } @CONTROLLI;
    my @r = eval { $c->[3]->() };
    @r = ('errore', L('Il controllo non è riuscito', 'The check failed'), caratteri("$@")) if $@ || @r < 2;
    my $d = pulisci($r[2]);
    $d = "[...]\n" . substr $d, -$MAX_SEZIONE if length $d > $MAX_SEZIONE;
    return ($r[0], pulisci($r[1]), $d);
}

# --------------------------------------------------------------------------
# Il rapporto senza rete. Si scrive un pezzo alla volta: se il computer o la grafica cadono, quello già scritto resta.
# --------------------------------------------------------------------------

sub cartella_rapporti {    # non la Scrivania: lì macOS chiederebbe un permesso, e la live non saprebbe dove cercare
    my $d = $ENV{HML_RAPPORTI} || ($MAC ? '/Users/Shared/HackMate' : "$ENV{HOME}/HackMate");
    mkdir $d, 0755;
    my @s = lstat $d;
    return $d if @s && S_ISDIR($s[2]) && $s[4] == $<;
    $d = "$ENV{HOME}/Library/Logs/HackMate";
    mkdir "$ENV{HOME}/Library/Logs";
    mkdir $d, 0755;
    return $d;
}

sub scrivi_rapporto {    # scrivi_rapporto(FILE o '', chiamata a ogni pezzo): il percorso
    my ($file, $avanti) = @_;
    if (!$file) {
        my $dir = cartella_rapporti();
        opendir my $d, $dir or die "$dir: $!\n";
        my @vecchi = sort grep { /^rapporto-mac-[\d-]+\.txt\z/ } readdir $d;
        unlink "$dir/" . shift @vecchi while @vecchi > 4;
        $file = strftime("$dir/rapporto-mac-%Y%m%d-%H%M%S.txt", localtime);
    }
    sysopen my $fh, $file, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW, 0644 or die "$file: $!\n";
    my $metti = sub { my $b = byte($_[0]); (syswrite($fh, $b) // -1) == length $b or die "$file: $!\n"; $fh->sync };
    $metti->(L('RAPPORTO DEL MAC', 'MAC REPORT') . ", HackMate Assistenza $VERSIONE\n" . strftime('%Y-%m-%d %H:%M:%S', localtime) . "\n"
        . L("Numeri di serie, nomi e indirizzi sono stati tolti. Si può copiare su una chiavetta e mandare a chi ti aiuta.\n",
            "Serial numbers, names and addresses were removed. It can be copied to a USB stick and sent to whoever helps you.\n"));
    my $n = 0;
    for my $c (@CONTROLLI) {
        my $nome = L(@$c[1, 2]);
        $avanti->(++$n, scalar @CONTROLLI, $nome);
        my ($livello, $testo, $dettagli) = fai_controllo($c->[0]);
        $metti->("\n" . '#' x 20 . " $nome\n[$livello] $testo\n\n$dettagli\n");
    }
    $metti->("\n" . L('FINE DEL RAPPORTO', 'END OF THE REPORT') . "\n");
    close $fh;
    return $file;
}

# --------------------------------------------------------------------------
# I comandi del controllo completo: testo, pericoli, amministratore (vedi hmlcomandi.py)
# --------------------------------------------------------------------------

my $MARCA = 'HML_COMANDO_ASSISTENZA';
my $MAX_TESTO = 4000;
my $MAX_RIGHE = 40;
my $MAX_USCITA = 300_000;
my $MAX_DURATA = 1800;
my $MAX_FILE = 3_000_000;
my $MAX_TOTALE = 15_000_000;
my $PEZZO = 150_000;

# Quello che si legge sullo schermo deve essere quello che parte. Solo segni che si vedono di sicuro (un elenco chiuso, così ogni
# carattere invisibile resta fuori senza doverlo conoscere), niente vuoti che spingono un pezzo fuori dal riquadro.
my $SEGNI = qr/[\n\t\x20-\x7e\p{Latin}\x{300}-\x{304}\x{306}-\x{308}\x{30a}-\x{30c}\x{327}\x{328}\x{ab}\x{bb}\x{20ac}\x{a3}\x{b0}\x{a7}\x{2013}\x{2014}\x{2018}\x{2019}\x{201c}\x{201d}\x{2026}]/;
sub testo_valido {
    my $t = testo(shift);
    $t =~ s/\r\n/\n/g;
    $t =~ s/\A\s+|\s+\z//g;
    return '' if $t eq '' || length $t > $MAX_TESTO || $t !~ /\A$SEGNI+\z/ || $t =~ /\p{Default_Ignorable_Code_Point}|\p{M}{3}/;
    return '' if $t =~ /\n[ \t]*\n[ \t]*\n| {13}|\t[ ]*\t[ ]*\t[ ]*\t|[ \t]\n/ || ($t =~ tr/\n//) >= $MAX_RIGHE;
    return $t;
}
sub si_vede_intero { my $t = shift; return length $t <= 300 && ($t =~ tr/\n//) < 6 }    # a colpo d'occhio, anche nella richiesta della password

# Un comando parte senza chiedere solo se usa programmi di questo elenco, che leggono e basta, senza espansioni né scritture. Le
# parole di $PERICOLO chiedono anche lì. Aiuta contro gli sbagli: NON è una barriera contro chi vuole fare danni.
my %LEGGE = map { $_ => 1 } qw(ls cat head tail grep egrep fgrep ps uname sw_vers uptime date df du wc echo sleep true false exit cd pwd whoami id stat cut tr
    kextstat ioreg system_profiler vm_stat ifconfig netstat lsof pgrep md5 shasum dmesg log sysctl);
sub legge_e_basta {
    my $t = shift;
    $t =~ s{(?:[12]?>\s*/dev/null|2>&1)(?![\w./-])}{ }g;
    return 0 if $t =~ m{[\$`\\{}>~*?\[]|/Users\b};             # con ~, /Users e * si arriva ai documenti: si chiede
    for my $p (split /[;&|\n()]/, $t) {
        next if $p !~ /\S/;
        my ($quale, $resto) = $p =~ m{\A\s*(?:/(?:usr/)?s?bin/)?(\w+)(?=\s|\z)(.*)}s or return 0;
        return 0 if !$LEGGE{$quale} || $quale eq 'log' && $resto !~ /\A\s+(?:show|stats)\b/ || $quale eq 'sysctl' && $resto =~ /=|\s-\w*w/
            || $quale eq 'ls' && $resto =~ /\s-\w*R/ || $quale =~ /grep\z/ && $resto =~ /\s-(?:\w*[rR]|-\w*recurs|d\b)/;
    }
    return 1;
}

my $PERICOLO = qr{(?<![\w.-])(?:rm|rmdir|unlink|srm|dd|diskutil|gpt|fdisk|pdisk|newfs\w*|fsck\w*|asr|hdiutil|mount\w*|umount|nvram|bless|csrutil|spctl
    |kextload|kextunload|kextutil|kmutil|shutdown|reboot|halt|pmset|launchctl|tccutil|dscl|sysadminctl|passwd|chown|chmod|chflags|mv|truncate|tmutil|security
    |profiles|networksetup|scutil|softwareupdate|screencapture|osascript|open|pbpaste|killall|pkill|kill|defaults\s+(?:write|delete|import|rename)
    |crontab|curl|wget|scp|sftp|ssh|ftp|telnet|nc|ncat|socat|rsync|base64|eval|source|xargs|tee|perl|python[\d.]*|ruby
    |find\b[^\n;|&]*\s-(?:delete|exec))(?![\w-])
    |\|\s*(?:\S*/)?(?:ba|z|da|k|c|tc)?sh\b|\$[\{(']|`|Launch(?:Agents|Daemons)|LoginItems|StartupItems|(?<![\w.*])\.[A-Za-z]\w
    |/dev/r?disk|/(?:Documents|Desktop|Downloads|Pictures|Movies|Music|Volumes)\b|Library/(?:Mail|Messages|Safari|Keychains|Mobile|Cookies|Containers|CloudStorage)}xi;
# Mai un comando che chiede, legge o dà una password. Quella di accesso può essere ancora la proposta della guida, che è pubblica: chi
# assiste la conosce, quindi darla da sé a sudo, su, osascript, dscl o security vorrebbe dire diventare amministratore senza nessuno.
# Un aiuto contro gli sbagli, non una barriera. sudo solo come prima parola: lì la password la chiede macOS.
my $COMANDO = qr{(?:\A|[;&|(\n`\{!]|(?<![\w./-])(?:sudo|exec|command|env|nohup|time|xargs|then|do|else)\s)\s*(?:\w+=\S*\s+)*(?:/[\w/.]*/)?};
my $VIETATO = qr{hidden\s+answer|administrator\s*privileges|osascript\b.*password|SUDO_ASKPASS|kcpassword|shadowhash
    |(?<!\A)(?<![\w.-])sudo(?![\w.-])|\Asudo\s+(?!-v\s*\z|-u\s+\w[\w.]*\s+[\w/.])["']*[-\$`]
    |\bdscl\b.*(?:passwd|authonly|\s-[pu]\b)|\bdseditgroup\b.*\s-[pu]\b|\bsysadminctl\b.*password
    |\bsecurity\b.*(?:password|keychain|authoriz|execute-with-privileges|\s-[pw]\b)
    |$COMANDO(?:su|passwd|expect|kinit|dsenableroot|fdesetup|login)(?![\w./=-])}xis;

sub semplice { my $t = shift; $t =~ s/\\\n|['"\\]//g; return $t }    # r''m, "dd" e simili
sub pericoloso {    # si chiede a chi è davanti
    my $t = shift =~ s/\A\s*sudo\s+(?!-)//r;               # con sudo c'è già la richiesta di macOS
    return !si_vede_intero($t) || !legge_e_basta($t) || $t =~ $PERICOLO || semplice($t) =~ $PERICOLO ? 1 : 0;
}
sub vietato {
    my $t = shift =~ s/\A\s+//r;
    return 1 if $t =~ /\\\n/ && semplice($t) =~ /sudo/;     # spezzato su due righe con una barra: sudo si deve leggere intero
    return $t =~ $VIETATO || semplice($t) =~ $VIETATO ? 1 : 0
}

# pid => inizio di quello che è vivo e nato dai pid dati, compresi: i figli, e chi è rimasto nel loro gruppo anche se il padre
# è già finito. Un pid con un altro inizio è un altro processo; un inizio non dato vuol dire «appena avviato da noi».
sub discendenti {
    my %radici = @_;
    my (%figli_di, %inizio, %trovati);
    for (split /\n/, prog(5, '/bin/ps', '-axo', 'pid=,ppid=,pgid=,lstart=')) {
        next unless /^\s*(\d+)\s+(\d+)\s+(\d+)\s+(.+?)\s*$/;
        push @{ $figli_di{$_} }, $1 for $2, $3;
        $inizio{$1} = $4;
    }
    my @coda = grep { !defined $radici{$_} || ($inizio{$_} // '') eq $radici{$_} } keys %radici;
    my %passati;
    while (defined(my $p = shift @coda)) {
        next if $passati{$p}++;
        $trovati{$p} = $inizio{$p} if $inizio{$p};
        push @coda, @{ $figli_di{$p} || [] };
    }
    return %trovati;
}

sub ferma_tutti {    # ferma_tutti(GRUPPO, pid => inizio...)
    my ($gruppo, %visti) = @_;
    kill 'KILL', -$gruppo if $gruppo;
    return unless %visti;
    for (1 .. 4) {
        my %vivi = discendenti(%visti);
        delete $vivi{$$};
        last unless %vivi;
        kill 'KILL', keys %vivi;
        %visti = (%visti, %vivi);
        sleep 0.05;
    }
}

# La guardia gira da amministratore. Il suo testo si prende dal motore quando si apre, prima di qualunque comando, e resta in
# memoria: un comando accettato potrebbe cambiare motore.pl sul disco, e allora partirebbe altro da quello che si è letto.
my $GUARDIA = '';
sub testo_guardia {
    my $fonte = leggi_byte($MOTORE, 0);
    my $t = "use strict; use POSIX qw(:sys_wait_h setsid); use Time::HiRes qw(time sleep); use Errno qw(EINTR); use Encode (); use MIME::Base64 qw(decode_base64);\n"
        . "my (\$MAC, \$MARCA, \$MAX_DURATA) = (" . ($MAC ? 1 : 0) . ", '$MARCA', $MAX_DURATA); sub L { return \$_[1] }\n";
    for my $n (qw(caratteri prog discendenti ferma_tutti guardia)) {
        $fonte =~ /^(sub $n \{[^\n]*\}|sub $n \{.*?^\})$/ms or return '';
        $t .= "$1\n";
    }
    return $t . 'exit guardia(@ARGV);';
}

sub guardia {
    # Con la password data a macOS da chi è davanti: perl -e TESTO_DELLA_GUARDIA PID_DEL_MOTORE FILE BASE64.
    # Il motore non può fermare un processo di root, quindi ci pensa lei: se FILE sparisce o il motore non c'è più uccide il
    # comando. Il codice d'uscita va in fondo, perché con un errore «do shell script» butterebbe via il testo.
    my ($motore, $file, $b64) = @_;
    my $comando = decode_base64($b64);
    my $pid = fork;
    die "fork\n" unless defined $pid;
    if (!$pid) {
        setsid();
        open STDIN, '<', '/dev/null';
        open STDERR, '>&', \*STDOUT;
        chdir '/';
        %ENV = (PATH => '/usr/bin:/bin:/usr/sbin:/sbin', HOME => $MAC ? '/var/root' : '/', TERM => 'dumb', PAGER => 'cat', $MARCA => 1);
        { no warnings 'exec'; exec '/bin/sh', '-c', $comando }
        POSIX::_exit(127);
    }
    my ($codice, %visti) = ('fermato', $pid => undef);
    my ($scade, $giro) = (time + $MAX_DURATA, 0);
    while (1) {
        %visti = (%visti, discendenti(%visti)) if $giro++ % 4 == 0;
        if (waitpid($pid, WNOHANG) == $pid) { $codice = $? & 127 ? 128 + ($? & 127) : $? >> 8; last }
        last if !-e $file || !kill(0, $motore) || time > $scade;
        sleep 0.25;
    }
    ferma_tutti($pid, %visti);
    syswrite STDOUT, "\nHMLCODICE $codice\n";
    return 0;
}

# --------------------------------------------------------------------------
# Lo stato della sessione
# --------------------------------------------------------------------------

my $PAUSA = 3;
my $PAUSA_ATTESA = 6;
my $SCADENZA_PASSO = 600;
my $VISTA_VALE = 8;                                       # secondi senza vedere la finestra: il controllo completo si spegne
my $NESSUNO = 1200;                                       # secondi senza mouse né tastiera: idem
my $ATTESA_MASSIMA = 7200;                                # due ore senza che nessuno entri: il collegamento si chiude
my %STRUTTURA = map { $_ => 1 } qw(t stato cid id passo b64 sha256 controlli passi);

my ($dir_stato, $terminale) = ('', 0);
my ($vivo, $fase, $codice, $chiavi, $url, $chi, $cid) = (1, 'spento', '', undef, '', '', '');
my ($errore, $avviso) = ('', '');                         # della rete; di chi è davanti (parola o indirizzo sbagliati)
my ($ospite, $richiesta, @elenco, $n_riga);
my ($numero, $letto, $punto, $aperta, @uscita) = (int(time * 1000), 0, 0, 0);
my ($prossimo_giro, $pausa, $rete_occupata, $collegato_da) = (0, 1, 0, 0);
my (%figli, @coda_lavori, $lavoro);
my ($privati_pronti, $privati_scade, $privati_in_corso) = (0, 0, 0);
my ($PAUSA_COMANDI, $chiesto_il) = (30, 0);               # secondi fra due richieste del controllo completo
my $blocco = 0;                                           # chiesto il controllo completo, ma la password risulta quella pubblica
my ($comandi, $comando, %rimasti) = (0);                  # controllo completo acceso; comando in corso; lasciati in sottofondo
my ($vista, $guardata, $guarda_in_corso, $inviati, $acceso) = (0, 0, 0, 0, 0);
my ($rapporto_stato, $rapporto_file, $scritto, $registro) = ('', '', '');
my ($tubo, $da_scrivere, $mostrata) = (undef, '', 0);        # verso la finestra; $mostrata: l'ultima riga dell'elenco mandata
my $JSON_TUBO = JSON::PP->new->ascii->canonical;

sub registra {    # su disco, subito: deve restare anche se il computer si blocca
    my $t = shift;
    if (!$registro) {
        my $d = "$ENV{HOME}/Library/Logs/HackMate";
        mkdir $_, 0700 for "$ENV{HOME}/Library", "$ENV{HOME}/Library/Logs", $d;
        rename "$d/assistenza.log", "$d/assistenza-prima.log" if (-s "$d/assistenza.log" || 0) > 2_000_000;
        sysopen $registro, "$d/assistenza.log", O_WRONLY | O_CREAT | O_APPEND | O_NOFOLLOW, 0600 or return undef $registro;
    }
    syswrite $registro, byte(strftime('%Y-%m-%d %H:%M:%S ', localtime) . $t . "\n");
    $registro->sync;
}

sub riga {    # una riga dell'elenco sullo schermo. tipo: '', 'comando', 'uscita', 'messaggio', 'male'
    my ($t, $tipo) = @_;
    $t = senza_controlli($t);
    push @elenco, { n => ++$n_riga, ora => strftime('%H:%M:%S', localtime), testo => $t, tipo => $tipo // '' };
    shift @elenco while @elenco > 200 && $elenco[0]{n} <= $mostrata;       # mai prima di averle mostrate
    registra(($chi ne '' ? "[$chi] " : '') . $t) unless ($tipo // '') eq 'uscita';
}

my $indirizzo_scritto = '';
sub indirizzo {
    return $indirizzo_scritto if $indirizzo_scritto ne '';
    for my $f (grep { $_ } $ENV{HML_ASSIST_CONF}, '/usr/local/hackmate/assistenza.conf', dirname($MOTORE) . '/assistenza.conf') {
        return normalizza_indirizzo($1) if leggi_byte($f, 10_000) =~ /^HML_ASSIST_URL=["']?([^"'\n]+)/m && normalizza_indirizzo($1) ne '';
    }
    return '';
}

sub scrivi_stato {
    my %doc = (
        fase => $ospite ? 'chiede' : $fase, codice => $codice, portalino => $url, chi => $chi, errore => $avviso || $errore, italiano => $ITALIANO,
        ospite => $ospite ? $ospite->{nome} : '', ospite_cid => $ospite ? $ospite->{chiave} : '', righe => \@elenco,
        richiesta => $richiesta ? { id => $richiesta->{chiave}, map { $_ => $richiesta->{$_} } grep { defined $richiesta->{$_} } qw(passo nome testo parola) } : undef,
        comandi => $comandi, blocco => $blocco, in_corso => $comando ? 1 : 0, rapporto => $rapporto_stato, file => $rapporto_file,
        manca_indirizzo => indirizzo() eq '' ? 1 : 0, versione => $VERSIONE);
    return terminale_mostra(\%doc) if $terminale;
    spingi_stato();
    return if $da_scrivere ne '';                          # la finestra non ha ancora letto tutto: ci si ripensa al prossimo giro
    delete $doc{righe};
    my @nuove = grep { $_->{n} > $mostrata } @elenco;
    my $t = $JSON_TUBO->encode(\%doc);
    return if $t eq $scritto && !@nuove;
    ($scritto, $mostrata) = ($t, $n_riga // 0);
    $da_scrivere = $JSON_TUBO->encode({ %doc, righe => \@nuove }) . "\n";
    spingi_stato();
}

# Il tubo verso la finestra. Un file lo potrebbe riscrivere un comando, che gira con lo stesso utente, e far leggere altro a chi è
# davanti. Non si aspetta mai chi legge: con la finestra bloccata il motore deve poter spegnere tutto.
sub spingi_stato {
    while ($da_scrivere ne '') {
        my $n = syswrite $tubo, $da_scrivere, 65536;
        return unless $n;
        substr $da_scrivere, 0, $n, '';
    }
}

sub apri_tubo {
    open $tubo, '>&', \*STDOUT or return 0;
    open STDOUT, '>', '/dev/null' or return 0;
    fcntl $tubo, F_SETFD, FD_CLOEXEC or return 0;          # i comandi non lo ereditano
    return fcntl $tubo, F_SETFL, (fcntl($tubo, F_GETFL, 0) || 0) | O_NONBLOCK;
}

# --------------------------------------------------------------------------
# Processi figli: rete, controlli, comandi. Il ciclo principale non si ferma mai ad aspettarli.
# --------------------------------------------------------------------------

# lancia(tipo, comando => [...] o codice => sub, ambiente => {}, su_dati => sub(dati, figlio), su_fine => sub(dati, uscita, figlio))
sub lancia {
    my ($tipo, %o) = @_;
    pipe my $leggo, my $scrivo or return;
    my $pid = fork;
    return unless defined $pid;
    if (!$pid) {
        $SIG{$_} = 'DEFAULT' for qw(TERM INT HUP PIPE);
        setsid();
        close $leggo;
        open STDIN, '<', '/dev/null';
        open STDOUT, '>&', $scrivo;
        open STDERR, '>&', $scrivo;
        if ($o{comando}) {
            $ENV{$_} = $o{ambiente}{$_} for keys %{ $o{ambiente} || {} };
            chdir $ENV{HOME};
            { no warnings; exec { $o{comando}[0] } @{ $o{comando} }; }
            syswrite STDOUT, "$!\n";
            POSIX::_exit(127);
        }
        open STDERR, '>', '/dev/null';
        my $r = eval { $o{codice}->($scrivo) };
        my $t = $JSON->encode({ r => $r, errore => $@ ? caratteri("$@") : '' });
        for (my $da = 0; $da < length $t;) { $da += syswrite($scrivo, $t, 65536, $da) || last }
        POSIX::_exit(0);
    }
    close $scrivo;
    $figli{$pid} = { %o, tipo => $tipo, fh => $leggo, dati => '', tagliati => 0 };
    return $pid;
}

sub guarda_figli {    # chi è finito. Un nipote in sottofondo può tenere aperta l'uscita: non si aspetta oltre un secondo
    for my $pid (keys %figli) {
        my $f = $figli{$pid} or next;
        if (!defined $f->{uscita} && waitpid($pid, WNOHANG) == $pid) { ($f->{uscita}, $f->{finito}) = ($?, time) }
        next unless defined $f->{uscita} && ($f->{chiuso} || time > $f->{finito} + 1);
        delete $figli{$pid};
        $f->{su_fine}->($f->{dati}, $f->{uscita}, $f);
    }
}

sub ferma_figli {
    my $tipo = shift;
    for my $pid (keys %figli) {
        next if $tipo && $figli{$pid}{tipo} ne $tipo;
        kill 'KILL', -$pid, $pid unless defined $figli{$pid}{uscita};
        waitpid $pid, 0 unless defined $figli{$pid}{uscita};
        delete $figli{$pid};
    }
}

sub risultato { my $d = eval { $JSON->decode($_[0]) }; return ref $d eq 'HASH' ? $d : { errore => '?' } }

# --------------------------------------------------------------------------
# Verso la console
# --------------------------------------------------------------------------

sub manda {    # in coda, ripulito. Prima che la console sia accettata passa solo lo stato
    my %m = @_;
    return if !$chiavi || $fase ne 'collegato' && $m{t} ne 'stato';
    for (keys %m) { $m{$_} = pulisci_tutto($m{$_}) unless $STRUTTURA{$_} }
    $m{ora} = strftime('%H:%M:%S', localtime);
    my $t = '';
    for my $massimo (400_000, 150_000, 50_000) {           # troppo lungo: resta la fine, che di solito conta di più
        $m{dettagli} = "[...]\n" . substr $m{dettagli}, -$massimo if defined $m{dettagli} && length $m{dettagli} > $massimo;
        $t = chiudi($chiavi, 'a', ++$numero, \%m);
        last if length $t <= $MAX_MESSAGGIO;
    }
    return if length $t > $MAX_MESSAGGIO;
    push @uscita, $t;
    shift @uscita while @uscita > 300;
    $prossimo_giro = 0 if $errore eq '';
}

sub esito {
    my ($r, $livello, $t, $dettagli) = @_;
    manda(t => 'esito', id => $r->{id}, passo => $r->{passo}, nome => $r->{nome}, livello => $livello, testo => $t, dettagli => $dettagli // '');
}

sub stato_comandi { manda(t => 'stato', stato => 'comandi', cid => $cid, attivo => $comandi ? JSON::PP::true : JSON::PP::false, motivo => $_[0]) }

sub presentati {
    manda(t => 'stato', stato => 'collegato', cid => $cid, versione => "macOS $VERSIONE", controlli => [controlli()], passi => [passi()]);
    stato_comandi('') if $comandi;
}

sub manda_file {
    my ($id, $nome, $dati) = @_;
    my $parti = int((length($dati) + $PEZZO - 1) / $PEZZO) || 1;
    my $impronta = sha256_hex($dati);
    $inviati += length $dati;
    for my $i (0 .. $parti - 1) {
        manda(t => 'file', id => $id, nome => $nome, parte => $i, parti => $parti, sha256 => $impronta, b64 => encode_base64(substr($dati, $i * $PEZZO, $PEZZO), ''));
    }
}

# --------------------------------------------------------------------------
# Dalla console: si accetta solo quello che è previsto qui
# --------------------------------------------------------------------------

sub ricevi {
    my $m = shift;
    my ($tipo, $da) = (testo($m->{t}), substr testo($m->{cid}), 0, 40);
    return if $da eq '';
    if ($tipo eq 'ciao') {
        if ($fase eq 'collegato' && $da eq $cid) { presentati() }
        elsif (!$ospite) {
            my $nome = join ' ', split ' ', senza_controlli(testo($m->{nome}));
            $ospite = { chiave => unpack('H*', casuali(8)), cid => $da, nome => $nome =~ /\S/ ? substr $nome, 0, 40 : '?' };
            manda(t => 'stato', stato => 'chiede', cid => $da);
            riga(L('Chiede di entrare: ', 'Asks to enter: ') . $ospite->{nome});
        }
        return;
    }
    return if $fase ne 'collegato' || $da ne $cid;
    my $id = substr testo($m->{id}), 0, 40;
    if ($tipo eq 'scrivi') { my $t = senza_controlli(testo($m->{testo})); riga("$chi: " . substr($t, 0, 500), 'messaggio') if $t =~ /\S/ }
    elsif ($tipo eq 'esegui') { esegui($id, substr testo($m->{passo}), 0, 40) }
    elsif ($tipo eq 'comando') { chiede_comando($id, $m->{testo}) }
    elsif ($tipo eq 'prendi') { chiede_file($id, testo($m->{percorso})) }
    elsif ($tipo eq 'ferma-comando') { ferma_comando(L('Fermato da chi assiste', 'Stopped by the helper')) }
    elsif ($tipo eq 'fine-comandi') { spegni_comandi(L('Lasciato da chi assiste', 'Given up by the helper')) }
    elsif ($tipo eq 'fine') {
        spegni_comandi(L('La persona si è scollegata', 'The person disconnected'));
        riga(L('Si è scollegato: ', 'Disconnected: ') . $chi);
        ($fase, $cid, $chi, $richiesta, $collegato_da, @coda_lavori) = ('attesa', '', '', undef, time);
    }
}

# La password proposta dalla guida è pubblica: se apre ancora questo Mac chi assiste la conosce, e il controllo completo non si accende.
# Si prova quella e nessun'altra, solo quando serve saperlo, per chi usa il Mac e per ogni amministratore. Le date di macOS non
# bastano: possono essere scritte senza un cambio. Conta come cambiata solo se macOS dice proprio «password sbagliata».
my $ACCESSO = '/usr/local/hackmate/accesso.conf';         # che cosa ha messo la guida (base, scelta o copia), mai la password
sub si_apre {    # dall'uscita e dalle parole di dscl -authonly: 0 solo se la password è sbagliata, nel dubbio 1
    my ($uscita, $testo) = @_;
    my %codici = map { $_ => 1 } $testo =~ /(-14\d{3}|eDS\w+)/g;
    return $uscita > 0 && $codici{-14090} && $codici{eDSAuthFailed} && keys %codici == 2 ? 0 : 1;
}
sub password_pubblica {    # 0 no; 1 sì, o non si sa; 2 è rimasta quella della copia, che qui non si può provare
    return 2 if leggi_byte($ACCESSO, 200) =~ /^HML_ACCESSO='copia'$/m;
    my ($gruppo) = prog(8, '/usr/bin/dscl', '.', '-read', '/Groups/admin', 'GroupMembership') =~ /^GroupMembership:\s*(.*\S)/ms;
    return 1 if $main::USCITA != 0 || !defined $gruppo;
    my %conti = map { $_ => 1 } grep { $_ ne 'root' && defined getpwnam $_ } split(' ', $gruppo), (getpwuid $<)[0] // return 1;
    return 1 if !%conti || keys %conti > 12;
    for my $conto (sort keys %conti) {
        my $testo = prog(8, '/usr/bin/dscl', '.', '-authonly', $conto, $PUBBLICA);
        return 1 if si_apre($main::USCITA, $testo);
    }
    return 0;
}
sub controllo_negato {    # l'esito per chi assiste, se il controllo completo non si può accendere; alla finestra la spiegazione
    my $r = shift;
    $blocco = password_pubblica();
    return 0 unless $blocco;
    riga(L('Controllo completo rifiutato: la password del Mac non è sicura', 'Full control refused: the Mac password is not safe'), 'male');
    esito($r, 'errore', $blocco == 2 ? L('Controlli e rapporto funzionano. Il controllo completo non si accende: su questo Mac è rimasta la password della copia, perché quella della guida non è stata scritta. Solo per averlo, macOS va installato di nuovo',
            'Checks and report work. Full control cannot be turned on: this Mac still has the password of the copy, because the one from the guide was not written. Only to have it, macOS must be installed again')
        : L('Non si accende: la password pubblica proposta dalla guida apre ancora questo Mac, o non si riesce a escluderlo. La cambia chi è davanti, in Impostazioni di Sistema, Utenti e gruppi. Controlli e rapporto funzionano',
            'It cannot be turned on: the public password suggested by the guide still opens this Mac, or this cannot be ruled out. Who is at the Mac changes it in System Settings, Users & Groups. Checks and report work'));
    return 1;
}

sub esegui {
    my ($id, $passo) = @_;
    my %passi = map { @$_ } passi();
    my %nomi = (%passi, map { @$_ } controlli());
    my $r = { id => $id, passo => $passo, nome => $nomi{$passo} // '?' };
    return esito($r, 'errore', L('Richiesta sconosciuta', 'Unknown request')) unless $nomi{$passo};
    if (!$passi{$passo}) {
        return esito($r, 'errore', L('Troppe richieste in coda', 'Too many queued requests')) if @coda_lavori >= 20;
        riga(L('Controllo: ', 'Check: ') . $r->{nome});
        push @coda_lavori, $r;
        return esito($r, 'corso', L('In corso...', 'Working...'));
    }
    return esito($r, 'ok', L('È già acceso', 'It is already on')) if $passo eq 'comandi' && $comandi;
    return esito($r, 'errore', L('C\'è già una richiesta che aspetta risposta', 'Another request is still waiting')) if $richiesta;
    if ($passo eq 'comandi') {                             # ogni richiesta prova una password per ogni conto: mai a raffica
        my $resta = int($chiesto_il + $PAUSA_COMANDI - time + 0.999);
        return esito($r, 'errore', L("Troppo presto: riprova fra $resta secondi", "Too soon: try again in $resta seconds")) if $resta > 0 && $resta <= $PAUSA_COMANDI;
        $chiesto_il = time;
        return if controllo_negato($r);
    }
    domanda($r, $passo eq 'comandi' ? (parola => L('ACCETTO', 'ACCEPT')) : ());
    riga(L('Chiede: ', 'Asks: ') . $r->{nome});
    esito($r, 'attesa', L('Aspetto il sì sul computer', 'Waiting for the yes on the computer'));
}

sub avvia_lavoro {
    return if $lavoro || !@coda_lavori || !$privati_pronti;    # prima si deve sapere che cosa togliere
    my $r = shift @coda_lavori;
    my $intero = $r->{passo} eq $RAPPORTO;
    $lavoro = lancia('lavoro',
        codice => sub {
            my $fh = shift;
            return $intero ? scrivi_rapporto('', sub { syswrite $fh, byte("HMLPASSO $_[0]/$_[1] $_[2]\n") }) : [fai_controllo($r->{passo})];
        },
        su_dati => sub { $rapporto_stato = $1 if $intero && caratteri($_[0]) =~ /.*HMLPASSO ([^\n]+)\n/s },
        su_fine => sub {
            undef $lavoro;
            my $d = risultato($_[0] =~ s/^HMLPASSO [^\n]*\n//mgr);
            return esito($r, ref $d->{r} eq 'ARRAY' ? @{ $d->{r} } : ('errore', $d->{errore} || '?')) unless $intero;
            $rapporto_stato = '';
            my $f = testo($d->{r});
            if ($f eq '' || !-f byte($f)) {
                riga(L('Il rapporto non è riuscito: ', 'The report failed: ') . ($d->{errore} || '?'), 'male');
                return $r->{id} ne '' ? esito($r, 'errore', $d->{errore} || '?') : ();
            }
            $rapporto_file = $f;
            riga(L('Rapporto salvato: ', 'Report saved: ') . $f);
            return if $r->{id} eq '';
            my $dati = leggi_byte(byte($f), 0);
            manda_file($r->{id}, basename($f), $dati);
            esito($r, 'ok', L('Rapporto salvato sul Mac e mandato', 'Report saved on the Mac and sent'), caratteri($dati));
        });
    return esito($r, 'errore', 'fork') unless $lavoro;
    $rapporto_stato = L('comincio...', 'starting...') if $intero;
}

# --------------------------------------------------------------------------
# Il controllo completo
# --------------------------------------------------------------------------

sub domanda {    # una sola alla volta. Il numero lo sceglie il motore: quello della console serve solo per rispondere a lei
    my ($r, %altro) = @_;
    $richiesta = { %$r, %altro, chiave => unpack('H*', casuali(8)), nata => time, scade => time + $SCADENZA_PASSO };
}

sub non_si_puo {
    my $r = shift;
    my $p = !$comandi ? L('Il controllo completo è spento', 'Full control is off')
        : time - $vista > $VISTA_VALE ? L('La finestra non è visibile sullo schermo', 'The window is not visible on the screen')
        : $comando ? L('Un altro comando è ancora in corso', 'Another command is still running')
        : $richiesta ? L('C\'è già una richiesta che aspetta risposta', 'Another request is still waiting') : '';
    esito($r, 'errore', $p) if $p ne '';
    return $p ne '';
}

sub chiede_comando {
    my ($id, $grezzo) = @_;
    my $t = testo_valido($grezzo);
    my $r = { id => $id, passo => 'comando', nome => '$ ' . substr((split /\n/, $t)[0] // '?', 0, 80) };
    return if non_si_puo($r);
    return esito($r, 'errore', L("Comando vuoto, oltre $MAX_TESTO caratteri o $MAX_RIGHE righe, con segni che non si vedono o con lunghi spazi vuoti",
        "Empty command, over $MAX_TESTO characters or $MAX_RIGHE lines, with characters that cannot be seen or with long blank stretches")) if $t eq '';
    if (vietato($t)) {
        riga(L('Rifiutato, può chiedere o leggere password: ', 'Refused, it may ask for or read passwords: ') . $t, 'male');
        return esito($r, 'errore', L('Rifiutato: può chiedere o leggere password. Per un comando da amministratore comincia con «sudo»: la password la chiede macOS',
            'Refused: it may ask for or read passwords. For an administrator command start with "sudo": macOS asks for the password'));
    }
    return esito($r, 'errore', L('Troppo lungo per un comando da amministratore: nella richiesta della password deve leggersi tutto (300 caratteri, 6 righe)',
        'Too long for an administrator command: the password request must show all of it (300 characters, 6 lines)')) if $t =~ /\bsudo\b/ && !si_vede_intero($t);
    return avvia_comando($r, $t) unless pericoloso($t);
    domanda($r, testo => $t);
    riga(L('Chiede di eseguire: ', 'Asks to run: ') . $t);
    esito($r, 'attesa', L('Può cambiare qualcosa o toccare dati: aspetto il sì sul computer', 'It may change something or touch data: waiting for the yes on the computer'));
}

sub comando_amministratore {    # gli argomenti per osascript: la finestra della password è di macOS, il testo resta fuori dallo script
    my ($t, $file, $mostra) = @_;
    my $riga = join ' ', map { "'" . s/'/'\\''/gr . "'" } '/usr/bin/perl', '-e', $GUARDIA, $$, $file, encode_base64(byte($t), '');
    return ('/usr/bin/osascript', '-e', 'on run a',
        '-e', 'do shell script (item 1 of a) with prompt (item 2 of a) with administrator privileges without altering line endings', '-e', 'end run',
        $riga, byte(L("HackMate Assistenza. «$chi» chiede di eseguire come amministratore: ", "HackMate Assistenza. \"$chi\" asks to run as administrator: ") . $mostra));
}

sub avvia_comando {
    my ($r, $t, $mostra) = @_;
    my $file = "$dir_stato/acceso-" . unpack 'H*', casuali(6);
    my $capo = $t =~ s/\A\s*sudo\s+(?!-)// || $t =~ /\A\s*sudo\s+-u\s/;    # «sudo -u utente ...» parte intero: da root non chiede altro
    if ($capo && open my $fh, '>', $file) { close $fh }
    riga(($capo ? '# ' : '$ ') . $t, 'comando');
    riga(L('macOS chiede la password di amministratore: scrivila solo se sei d\'accordo.', 'macOS asks for the administrator password: type it only if you agree.')) if $capo;
    esito($r, 'corso', $capo ? L('Aspetto la password, che scrive chi è davanti al Mac', 'Waiting for the password, typed by who is at the Mac') : L('In corso...', 'Working...'));
    my $prossimo = time + 2;
    my $c = { file => $file, fermo => '', scade => time + $MAX_DURATA, ps => 0 };
    my $scritto = sub {
        my $f = shift;
        my $coda = length $f->{dati} > $MAX_USCITA ? substr $f->{dati}, -$MAX_USCITA : $f->{dati};
        my $persi = $f->{tagliati} + length($f->{dati}) - length $coda;
        return ($persi ? "[... $persi byte]\n" : '') . caratteri($coda);
    };
    $c->{pid} = lancia('comando', comando => [$capo ? comando_amministratore($t, $file, $mostra // $t) : ('/bin/sh', '-c', byte($t))],
        ambiente => { $MARCA => 1, TERM => 'dumb', PAGER => 'cat' },
        su_dati => sub {
            return if time < $prossimo || $capo;
            $prossimo = time + 3;
            my $x = $scritto->($_[1]);
            esito($r, 'corso', L('In corso...', 'Working...'), length $x > 4000 ? substr $x, -4000 : $x);
        },
        su_fine => sub {
            my (undef, $uscita, $f) = @_;
            unlink $file;
            undef $comando;
            %rimasti = discendenti(%rimasti, $c->{pid} => undef);      # chi resta in sottofondo si ferma allo spegnimento
            my $fatto = $uscita & 127 ? 128 + ($uscita & 127) : $uscita >> 8;
            my $x = $scritto->($f);
            if ($capo) {
                if ($x =~ s/\n?HMLCODICE (\w+)\s*\z//) { $fatto = $1 }
                elsif ($x =~ /\(-128\)/) { $c->{fermo} ||= L('La password non è stata data', 'The password was not given') }
            }
            my $esito = $c->{fermo} || L('Finito, codice ', 'Finished, code ') . $fatto;
            my $mostra = pulisci($x);
            riga(length $mostra > 3000 ? "[...]\n" . substr $mostra, -3000 : $mostra, 'uscita') if $mostra =~ /\S/;
            riga($esito);
            esito($r, $fatto eq '0' && $c->{fermo} eq '' ? 'ok' : 'errore', $esito, $x);
        });
    return esito($r, 'errore', 'fork') unless $c->{pid};
    $comando = $c;
}

sub ferma_comando {
    return unless $comando;
    $comando->{fermo} ||= $_[0];
    unlink $comando->{file};                               # la guardia di un comando da amministratore lo vede e lo uccide
    ferma_tutti($comando->{pid}, %rimasti, $comando->{pid} => undef);
}

sub guarda_comando {
    return unless $comando;
    if (time - $comando->{ps} >= 1) {                      # chi nasce dal comando, per ritrovarlo anche se cambia padre
        $comando->{ps} = time;
        %rimasti = discendenti(%rimasti, $comando->{pid} => undef);
    }
    ferma_comando(L('Fermato: troppo lungo', 'Stopped: it took too long')) if time > $comando->{scade};
}

sub spegni_comandi {
    my $motivo = shift;
    ferma_comando($motivo);
    ferma_tutti(0, %rimasti);
    %rimasti = ();
    return unless $comandi;
    $comandi = 0;
    undef $richiesta if $richiesta && $richiesta->{passo} =~ /^(?:comando|file)$/;
    riga(L('Controllo completo spento: ', 'Full control off: ') . $motivo);
    stato_comandi($motivo);
}

sub chiede_file {
    my ($id, $percorso) = @_;
    my $r = { id => $id, passo => 'file', nome => 'File: ' . substr $percorso, 0, 200 };
    return if non_si_puo($r);
    if ($percorso eq 'rapporto') {
        riga(L('Controllo: rapporto completo', 'Check: full report'));
        push @coda_lavori, { %$r, passo => $RAPPORTO };
        return esito($r, 'corso', L('In corso...', 'Working...'));
    }
    return esito($r, 'errore', L('Serve il percorso intero di un file', 'The full path of a file is needed')) if $percorso !~ m{^/} || testo_valido($percorso) ne $percorso;
    my $vero = caratteri(Cwd::realpath(byte($percorso)) // '');                      # si mostra il file vero, non un collegamento
    return esito($r, 'errore', L('Il file manca, o il suo vero percorso non si può mostrare', 'The file is missing, or its real path cannot be shown')) if !-f byte($vero) || testo_valido($vero) ne $vero;
    $percorso = $vero;
    domanda($r, testo => $percorso);       # potrebbe essere un documento: si chiede sempre
    riga(L('Chiede una copia del file: ', 'Asks for a copy of the file: ') . $percorso);
    esito($r, 'attesa', L('Aspetto il sì sul computer', 'Waiting for the yes on the computer'));
}

sub copia_file {
    my $r = shift;
    my $f = byte($r->{testo});
    my $dati = (Cwd::realpath($f) // '') eq $f && -f $f && -r $f && -s $f <= $MAX_FILE ? leggi_byte($f, 0) : undef;
    my $no = !defined $dati ? L("manca, non si può leggere o supera $MAX_FILE byte", "missing, unreadable or over $MAX_FILE bytes")
        : $inviati + length $dati > $MAX_TOTALE ? L('troppi file in questa sessione', 'too many files in this session') : '';
    return esito($r, 'errore', L('Non riesco a copiarlo: ', 'It cannot be copied: ') . $no) if $no ne '';
    manda_file($r->{id}, basename($r->{testo}), $dati);
    riga(L('File copiato: ', 'File copied: ') . $r->{testo});
    esito($r, 'ok', L('Copiato, byte: ', 'Copied, bytes: ') . length $dati);
}

# Il registro del caricatore di Anathema sta nella partizione EFI, che macOS monta solo da amministratore. Sola lettura.
my $LEGGI_EFI = <<'FINE';
sudo d=$(/usr/sbin/diskutil info / | /usr/bin/awk -F: '/APFS Physical Store|Part of Whole/{gsub(/ /,"",$2); print $2}' | /usr/bin/tail -1)
m=$(/usr/bin/mktemp -d /private/tmp/hml-efi.XXXXXX) || exit 1
if /sbin/mount -t msdos -o rdonly,nobrowse "/dev/${d%s[0-9]*}s1" "$m"; then
  for f in xargs.txt xargs-try.txt boot-try.log boot.log; do
    if [ -f "$m/anathema/$f" ]; then echo "== $f"; /usr/bin/tail -c 100000 "$m/anathema/$f"; echo; fi
  done
  /sbin/umount "$m"
fi
/bin/rmdir "$m"
FINE

# --------------------------------------------------------------------------
# Da chi è davanti: la finestra (righe JSON) o il terminale
# --------------------------------------------------------------------------

sub collega {
    my $dato = testo(shift);
    return if $fase ne 'spento';
    $avviso = '';
    if ($dato ne '') {
        my $buono = normalizza_indirizzo($dato);
        return $avviso = L('Indirizzo non valido: deve cominciare con https://', 'Address not valid: it must start with https://') if $buono eq '';
        $indirizzo_scritto = $buono;
    }
    $url = indirizzo();
    return $avviso = L('Scrivi l\'indirizzo della console: te lo dà chi ti aiuta', 'Type the console address: your helper has it') if $url eq '';
    $codice = nuovo_codice();                              # nuovo ogni volta
    $chiavi = cifra($codice);
    ($fase, $errore, $pausa, $aperta, $punto, $letto, $prossimo_giro, $collegato_da, @uscita) = ('attesa', '', 1, 0, 0, 0, 0, time);
    riga(L('Collegamento acceso: aspetto chi ti aiuta', 'Connection on: waiting for your helper'));
}

sub stacca {
    my $motivo = shift;
    return if $fase eq 'spento';
    spegni_comandi($motivo);
    saluta();
    ferma_figli('rete');
    riga(L('Collegamento chiuso: ', 'Connection closed: ') . $motivo);
    ($fase, $codice, $chiavi, $cid, $chi, $ospite, $richiesta, $aperta, $rete_occupata, $errore, @uscita) = ('spento', '', undef, '', '', undef, undef, 0, 0, '');
    @coda_lavori = grep { $_->{id} eq '' } @coda_lavori;
}

sub dalla_finestra {
    my $r = shift;
    my $tipo = testo($r->{tipo});
    if ($tipo eq 'vista') { $vista = time }
    elsif ($tipo eq 'collega') { collega($r->{indirizzo}) }
    elsif ($tipo eq 'stacca') { stacca(L('interrotto da chi è davanti al Mac', 'stopped by who is at the Mac')) }
    elsif ($tipo eq 'rapporto') { push @coda_lavori, { id => '', passo => $RAPPORTO, nome => '' } unless $rapporto_stato ne '' || grep { $_->{id} eq '' } @coda_lavori }
    elsif ($tipo eq 'comandi-fine') { spegni_comandi(L('tolto da chi è davanti al Mac', 'withdrawn by who is at the Mac')) }
    elsif ($tipo eq 'ferma-comando') { ferma_comando(L('Fermato da chi è davanti al Mac', 'Stopped by who is at the Mac')) }
    elsif ($tipo eq 'fine') { $vivo = 0 }
    elsif ($tipo eq 'accesso' && $ospite && testo($r->{cid}) eq $ospite->{chiave}) { accesso($r->{ok}) }
    elsif ($tipo eq 'passo' && $richiesta && testo($r->{id}) eq $richiesta->{chiave}) { risposta($r) }
}

sub accesso {
    my $ok = shift;
    my $o = $ospite;
    undef $ospite;
    if (!$ok) {
        riga(L('Ingresso rifiutato: ', 'Access refused: ') . $o->{nome});
        return manda(t => 'stato', stato => 'rifiutato', cid => $o->{cid});
    }
    spegni_comandi(L('Si è collegata un\'altra console', 'Another console connected'));
    if (!$privati_pronti) { @PRIVATI = valori_privati(); $privati_pronti = 1 }
    ($fase, $cid, $chi, $richiesta, $inviati) = ('collegato', $o->{cid}, $o->{nome}, undef, 0);
    riga(L('Collegato: ', 'Connected: ') . $chi);
    presentati();
    # subito una copia del rapporto sul disco: se la grafica cade mentre si guarda, resta
    push @coda_lavori, { id => 'primo-' . int time, passo => $RAPPORTO, nome => L('Rapporto completo del Mac', 'Full Mac report') };
}

sub risposta {
    my $r = shift;
    my $f = $richiesta;
    $avviso = '';
    if ($r->{ok} && $f->{parola} && uc(testo($r->{parola}) =~ s/\s+//gr) ne $f->{parola}) {
        return $avviso = L('Per accettare scrivi ', 'To accept, type ') . $f->{parola};
    }
    undef $richiesta;
    if ($r->{ok} && (testo($r->{passo}) ne $f->{passo} || testo($r->{testo}) ne ($f->{testo} // ''))) {    # la finestra rimanda quello che mostrava
        riga(L('Fermato: sullo schermo c\'era un testo diverso. ', 'Stopped: the screen showed a different text. ') . $f->{nome}, 'male');
        return esito($f, 'errore', L('Fermato: sullo schermo c\'era un testo diverso', 'Stopped: the screen showed a different text'));
    }
    if (!$r->{ok}) {
        riga(L('Rifiutato: ', 'Refused: ') . $f->{nome});
        return esito($f, 'errore', L('Rifiutato sul computer', 'Refused on the computer'));
    }
    if ($f->{passo} eq 'comandi') {
        return if controllo_negato($f);
        ($comandi, $acceso, $vista, $guardata) = (1, time, time, 0);
        riga(L('Controllo completo acceso per ', 'Full control on for ') . $chi);
        esito($f, 'ok', L('Controllo completo acceso', 'Full control is on'));
        stato_comandi('');
    }
    elsif ($f->{passo} eq 'file') { copia_file($f) if $comandi }
    elsif ($comando) { esito($f, 'errore', L('Un altro comando è ancora in corso', 'Another command is still running')) }
    elsif ($f->{passo} eq 'efi') { avvia_comando($f, $LEGGI_EFI, L('leggere i registri di avvio nella partizione EFI', 'read the boot logs in the EFI partition')) }
    elsif ($f->{passo} eq 'comando') { avvia_comando($f, $f->{testo}) if $comandi }
}

my $detto = '';
sub terminale_mostra {
    my $d = shift;
    my $t = '';
    for my $r (@{ $d->{righe} }) { next if $r->{n} <= $mostrata; $mostrata = $r->{n}; $t .= "$r->{ora}  $r->{testo}\n" }
    my $q = $d->{richiesta};
    my $ora = $d->{fase} eq 'chiede' ? L("«$d->{ospite}» chiede di entrare: scrivi si o no", "\"$d->{ospite}\" asks to enter: type yes or no")
        : $q ? "$q->{nome}\n" . ($q->{parola} ? L('Potrà eseguire qualsiasi comando come te. Per accettare scrivi ACCETTO, altrimenti no', 'They can run any command as you. To accept type ACCEPT, otherwise no')
            : L('Scrivi si o no', 'Type yes or no'))
        : $d->{fase} eq 'attesa' ? L('Codice: ', 'Code: ') . "$d->{codice}   $d->{portalino}\n" . L('Scrivi stop per interrompere', 'Type stop to interrupt')
        : $d->{fase} eq 'spento' ? L('Scrivi: collega, rapporto oppure esci', 'Type: connect, report or quit') : L('Scrivi stop per interrompere', 'Type stop to interrupt');
    $ora .= "\n$d->{errore}" if $d->{errore} ne '';
    if ($ora ne $detto) { $detto = $ora; $t .= "\n$ora\n" }
    syswrite STDOUT, byte($t) if $t ne '';
}

sub dal_terminale {
    my $t = shift;
    $t =~ s/^\s+|\s+$//g;
    my $d = $ospite ? { tipo => 'accesso', cid => $ospite->{chiave} } : $richiesta && time - $richiesta->{nata} > 1 ? { tipo => 'passo', id => $richiesta->{chiave}, passo => $richiesta->{passo}, testo => $richiesta->{testo} } : undef;
    if ($t =~ /^(?:stop|ferma)$/i) { dalla_finestra({ tipo => 'stacca' }) }
    elsif ($t =~ /^(?:esci|quit|exit)$/i) { $vivo = 0 }
    elsif ($t =~ /^(?:rapporto|report)$/i) { dalla_finestra({ tipo => 'rapporto' }) }
    elsif ($t =~ /^(?:collega|connect)(?:\s+(\S+))?$/i) { dalla_finestra({ tipo => 'collega', indirizzo => $1 }) }
    elsif ($d && $t =~ /^no?$/i) { dalla_finestra({ %$d, ok => 0 }) }
    elsif ($d && ($t =~ /^(?:s[iì]?|yes|y)$/i || $richiesta && $richiesta->{parola})) { dalla_finestra({ %$d, ok => 1, parola => $t }) }
}

# --------------------------------------------------------------------------
# La rete: un curl alla volta, il corpo in un file privato (niente nomi di casella fra gli argomenti)
# --------------------------------------------------------------------------

sub curl {
    my ($attesa, $file) = @_;
    return ('/usr/bin/curl', '-q', '-sS', '--connect-timeout', $attesa > 5 ? 10 : 2, '--max-time', $attesa, '--max-redirs', 0, '--proto', '=https,http',
        '-A', 'HackMate-Live', '--data-binary', "\@$file", '-w', '\nHMLHTTP %{http_code}', $url . 'api.php');
}

sub corpo {
    my %c = @_;
    my $f = "$dir_stato/corpo";
    sysopen my $fh, $f, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW, 0600 or return;
    print $fh join '&', map { "$_=" . $c{$_} =~ s/([^A-Za-z0-9._-])/sprintf '%%%02X', ord $1/ger } sort keys %c;
    close $fh or return;
    return $f;
}

sub chiedi {    # chiedi(azione, campi, sub(doc)): se va male riempie $errore e allunga la pausa
    my ($azione, $campi, $fatto) = @_;
    my $sessione = $chiavi->{sessione};
    my $f = corpo(a => $azione, s => $sessione, %$campi);
    if (!$f) { $prossimo_giro = time + 10; return $errore = L('Non riesco a scrivere i file temporanei: disco pieno?', 'Temporary files cannot be written: is the disk full?') }
    $rete_occupata = lancia('rete', comando => [curl(60, $f)], su_fine => sub {
        my $t = shift;
        $rete_occupata = 0;
        unlink $f;
        return if !$chiavi || $chiavi->{sessione} ne $sessione;
        my $http = $t =~ s/\nHMLHTTP (\d+)\z// ? $1 : 0;
        my $d = $http == 200 ? eval { $JSON->decode($t) } : undef;
        if (ref $d eq 'HASH' && $d->{ok}) { ($errore, $pausa) = ('', 1); return $fatto->($d) }
        my $rifiuto = ref $d eq 'HASH' ? testo($d->{errore}) : '';
        $errore = $rifiuto ne '' ? L('La console rifiuta: ', 'The console refuses: ') . $rifiuto
            : $http ? L('La console risponde ', 'The console answers ') . $http
            : L('Non riesco a raggiungere la console: ', 'The console cannot be reached: ') . substr caratteri($t) =~ s/\s+/ /gr, 0, 160;
        $pausa = $pausa < 2 ? 3 : $pausa * 1.5 > 20 ? 20 : $pausa * 1.5;
        $prossimo_giro = time + $pausa;
        if ($rifiuto eq 'sessione-sconosciuta') {
            $aperta = 0;
            stacca(L('la console ha chiuso la sessione', 'the console closed the session'));
        }
    }) || 0;
}

sub giro_rete {
    return if !$chiavi || $rete_occupata || time < $prossimo_giro;
    return chiedi('apri', {}, sub { $aperta = 1 }) unless $aperta;
    if (@uscita) {
        my ($n, $peso) = (0, 0);
        while ($n < @uscita && (!$n || $peso + length $uscita[$n] <= 500_000)) { $peso += length $uscita[$n++] }
        my @lotto = @uscita[0 .. $n - 1];
        return chiedi('scrivi', { b => 'a', m => join "\n", @lotto }, sub { my %via = map { $_ => 1 } @lotto; @uscita = grep { !$via{$_} } @uscita });
    }
    chiedi('leggi', { b => 'c', da => $punto }, sub {
        my $d = shift;
        $prossimo_giro = time + ($fase eq 'collegato' || $ospite ? $PAUSA : $PAUSA_ATTESA);
        return if ref $d->{m} ne 'ARRAY' || testo($d->{fine}) !~ /\A\d+\z/;
        $punto = $d->{fine};
        for my $t (@{ $d->{m} }) {
            my ($n, $m) = apri($chiavi, 'c', testo($t));
            next unless defined $n && $n > $letto;
            $letto = $n;                                   # niente messaggi ripetuti
            ricevi($m);
        }
    });
}

sub saluta {    # l'ultimo messaggio, se la rete risponde in fretta
    return unless $chiavi && $aperta;
    manda(t => 'stato', stato => 'fine', cid => $cid);
    ferma_figli('rete');
    my $f = corpo(a => 'scrivi', s => $chiavi->{sessione}, b => 'a', m => join "\n", fine(20, @uscita)) or return;
    prog(4, curl(3, $f));
    unlink $f;
}

# --------------------------------------------------------------------------
# Il ciclo
# --------------------------------------------------------------------------

sub manca_qualcuno {    # il motivo per spegnere, '' se va tutto bene. Se non si riesce a saperlo si spegne
    my ($radice, $hid, $da) = @_;
    my ($bloccato) = $radice =~ /"IOConsoleLocked" = (\w+)/;
    my ($fermo) = $hid =~ /"HIDIdleTime" = (\d+)/;
    return L('non riesco a controllare che lo schermo sia sbloccato', 'it cannot be checked that the screen is unlocked') if !defined $bloccato || $bloccato !~ /\A(?:Yes|No)\z/ || !defined $fermo;
    return L('lo schermo è bloccato', 'the screen is locked') if $bloccato eq 'Yes';
    return L('nessuno usa il computer da 20 minuti', 'nobody has used the computer for 20 minutes') if $fermo / 1e9 > $NESSUNO && $da > $NESSUNO;
    return '';
}

sub guarda_presenza {    # solo a controllo completo acceso: finestra visibile, schermo sbloccato, qualcuno al computer
    return unless $comandi;
    return spegni_comandi(L('la finestra non si vede bene', 'the window cannot be seen well')) if time - $vista > $VISTA_VALE;
    return if !$MAC || $guarda_in_corso || time - $guardata < 10;
    $guarda_in_corso = lancia('presenza', codice => sub {
        return [prog(8, '/usr/sbin/ioreg', '-n', 'Root', '-d', '1'), prog(8, '/usr/sbin/ioreg', '-r', '-d', '1', '-w0', '-c', 'IOHIDSystem')];
    }, su_fine => sub {
        ($guarda_in_corso, $guardata) = (0, time);
        return unless $comandi;
        my $r = risultato($_[0])->{r};
        my $no = manca_qualcuno(ref $r eq 'ARRAY' ? (testo($r->[0]), testo($r->[1])) : ('', ''), time - $acceso);
        spegni_comandi($no) if $no ne '';
    }) || 0;
    spegni_comandi(manca_qualcuno('', '', 0)) unless $guarda_in_corso;
}

sub rinfresca_privati {    # un disco o una rete nuovi hanno nomi nuovi
    return if $privati_in_corso || time < $privati_scade || $lavoro;
    $privati_in_corso = lancia('privati', codice => sub { return [valori_privati()] }, su_fine => sub {
        ($privati_in_corso, $privati_scade) = (0, time + 120);
        my $r = risultato($_[0])->{r};
        return unless ref $r eq 'ARRAY';
        my %v = map { $_ => 1 } @PRIVATI, @$r;
        @PRIVATI = sort { length $b <=> length $a || $a cmp $b } keys %v;
        $privati_pronti = 1;
    }) || 0;
}

sub ciclo {
    $SIG{$_} = sub { $vivo = 0 } for qw(TERM INT HUP);
    $SIG{PIPE} = 'IGNORE';
    my $entrata = '';
    while ($vivo) {
        my $vec = '';
        vec($vec, $_, 1) = 1 for fileno STDIN, map { fileno $_->{fh} } grep { !$_->{chiuso} } values %figli;
        my @aperti = grep { !$_->{chiuso} } values %figli;
        if (select($vec, undef, undef, 0.2) > 0) {
            for my $f (@aperti) {
                next unless vec $vec, fileno $f->{fh}, 1;
                my $n = sysread $f->{fh}, $f->{dati}, 65536, length $f->{dati};
                next if !defined $n && $! == EINTR;
                if (!$n) { $f->{chiuso} = 1; next }
                if ($f->{tipo} eq 'comando' && length $f->{dati} > 2 * $MAX_USCITA) {
                    $f->{tagliati} += length($f->{dati}) - $MAX_USCITA;
                    $f->{dati} = substr $f->{dati}, -$MAX_USCITA;
                }
                $f->{su_dati}->($f->{dati}, $f) if $f->{su_dati};
            }
            if (vec $vec, fileno STDIN, 1) {
                my $n = sysread STDIN, $entrata, 65536, length $entrata;
                if (!$n && !(!defined $n && $! == EINTR)) { registra(L('la finestra si è chiusa', 'the window closed')); last }
                while ($entrata =~ s/\A([^\n]*)\n//) {
                    my $r = $1;
                    if ($terminale) { dal_terminale(caratteri($r)); next }
                    my $d = eval { $JSON->decode($r) };
                    dalla_finestra($d) if ref $d eq 'HASH';
                }
            }
        }
        $vista = time if $terminale;
        guarda_figli();
        guarda_presenza();
        guarda_comando();
        rinfresca_privati();
        avvia_lavoro();
        if ($richiesta && time > $richiesta->{scade}) {
            my $r = $richiesta;
            undef $richiesta;
            riga(L('Nessuna risposta: ', 'No answer: ') . $r->{nome});
            esito($r, 'errore', L('Nessuna risposta sul computer', 'No answer on the computer'));
        }
        stacca(L('nessuno è entrato per due ore', 'nobody entered for two hours')) if $fase eq 'attesa' && !$ospite && time - $collegato_da > $ATTESA_MASSIMA;
        giro_rete();
        scrivi_stato();
    }
    stacca(L('la finestra si è chiusa', 'the window closed'));
    spegni_comandi('');
    ferma_figli();
    registra(L('programma chiuso', 'program closed'));
}

sub main {
    my @a = @_;
    umask 022;
    $ENV{PATH} = '/usr/bin:/bin:/usr/sbin:/sbin';
    delete @ENV{ grep { /^(?:DYLD_|PERL|SUDO_)|^(?:BASH_ENV|ENV)$/ } keys %ENV };
    $ENV{HOME} = (getpwuid $<)[7] unless $ENV{HOME} && -d $ENV{HOME};
    scegli_lingua();
    if (@a && $a[0] eq '--rapporto') {
        @PRIVATI = valori_privati();
        print byte(scrivi_rapporto($a[1] // '', sub { print STDERR byte("$_[0]/$_[1] $_[2]\n") })), "\n";
        return 0;
    }
    $GUARDIA = testo_guardia() or return 2;
    if (@a == 2 && $a[0] eq '--stato' && -d $a[1]) { $dir_stato = $a[1]; apri_tubo() or return 2; ciclo(); return 0 }
    if (@a && $a[0] eq '--terminale') {
        require File::Temp;
        $terminale = 1;
        $dir_stato = File::Temp::tempdir('hml-XXXXXXXX', TMPDIR => 1, CLEANUP => 1);
        ciclo();
        return 0;
    }
    print STDERR "motore.pl --terminale | --rapporto [FILE]\n";
    return 2;
}

exit main(@ARGV) unless caller;
1;
