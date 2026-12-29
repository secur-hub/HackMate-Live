# apri.pl FILE [accetto]: monta un .dmg con diskutil da un indirizzo che risponde solo su 127.0.0.1, in sola lettura.
# Scrive il volume. Uscite: 10 password, 11 licenza da accettare, 12 non si legge, 13 non si monta.
use strict; use warnings; use IO::Socket::INET; use POSIX ();
my ($f, $si) = @ARGV; my $n = -s $f; my $t;
sub esci { print STDERR "$_[1]\n"; exit $_[0] }
open my $h, '<:raw', $f or esci(12, 'Il file non si legge.'); $n && $n > 512 or esci(12, 'Il file è vuoto o rovinato.');
read $h, $t, 8; esci(10, 'password') if $t eq 'encrcdsa'; seek $h, $n - 8, 0; read $h, $t, 8; esci(10, 'password') if $t eq 'cdsaencr';
seek $h, $n - 512, 0; read $h, $t, 512;
if (substr($t, 0, 4) eq 'koly') { my ($p, $q) = unpack 'Q>Q>', substr $t, 216, 16; if ($q && $q < 6e7 && $p + $q <= $n) { seek $h, $p, 0; read $h, $t, $q; esci(11, 'licenza') if $t =~ /<key>LPic</ && !$si } }
open my $u, '<:raw', '/dev/urandom' or die; read $u, $t, 16; my $g = unpack 'H*', $t;
my $s = IO::Socket::INET->new(LocalAddr => '127.0.0.1', LocalPort => 0, Listen => 64) or esci(13, "server: $!"); my $porta = $s->sockport;
pipe my $da, my $a or die; my $server = fork; defined $server or die;
if (!$server) { POSIX::setsid(); close $a; open STDIN, '<', '/dev/null'; open STDOUT, '>', '/dev/null'; open STDERR, '>', '/dev/null'; servi(); kill 'TERM', -$$; exit }
close $da; close $s; my ($o, $c) = ('', undef);
my $k = open $c, '-|'; defined $k or die; if (!$k) { open STDERR, '>&', \*STDOUT; alarm 90; exec '/usr/sbin/diskutil', 'image', 'attach', '--readOnly', "http://127.0.0.1:$porta/$g.dmg"; exit 1 }
{ local $/; $o = <$c> // '' } close $c; my ($d) = $o =~ m{^/dev/(disk\d+)}m; my ($v) = $o =~ m{\t\s*(/Volumes/[^\t\n]+?)\s*$}m;
if (!$v || !montato($v)) { system '/usr/sbin/diskutil', 'eject', $d if $d; kill 'TERM', $server; esci(13, substr($o, 0, 500) || 'diskutil non risponde.') }
syswrite $a, $v; close $a; print "$v\n"; exit 0;
sub montato { my @x = lstat $_[0]; my @y = stat '/Volumes'; @x && $x[0] != $y[0] }
sub servi { $SIG{CHLD} = 'IGNORE'; $SIG{PIPE} = 'IGNORE'; my ($vol, $via) = ('', 0); my $vivo = time;
  while (1) { my $r = ''; vec($r, fileno $s, 1) = 1; vec($r, fileno $da, 1) = 1 if !$vol; my $q = select $r, undef, undef, 3;
    if ($q > 0 && !$vol && vec $r, fileno $da, 1) { sysread($da, $vol, 4096) or return }
    if ($vol && time - $vivo >= 3) { $vivo = time; if (montato($vol)) { $via = 0 } elsif (++$via > 1) { return } }
    next unless $q > 0 && vec $r, fileno $s, 1; my $c = $s->accept or next; my $p = fork; if (defined $p && !$p) { uno($c); POSIX::_exit(0) } close $c } }
sub uno { my $c = shift; binmode $c; open my $i, '<:raw', $f or return;
  while (defined(my $r = <$c>)) { my ($m) = $r =~ m{^(GET|HEAD) /\Q$g\E\.dmg } or do { print $c "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"; return }; my ($x, $y, $z) = (0, $n - 1, 0);
    while (defined(my $l = <$c>)) { last if $l =~ /^\r?\n$/; if ($l =~ /^Range:\s*bytes=(\d*)-(\d*)/i) { $z = 1; if ($1 eq '') { $x = $2 > $n ? 0 : $n - $2 } else { $x = $1; $y = $2 if $2 ne '' && $2 < $n } } }
    if ($x > $y) { print $c "HTTP/1.1 416 Range Not Satisfiable\r\nContent-Length: 0\r\n\r\n"; $c->flush; next } my $q = $y - $x + 1;
    print $c 'HTTP/1.1 ', ($z ? '206 Partial Content' : '200 OK'), "\r\nContent-Type: application/x-apple-diskimage\r\nAccept-Ranges: bytes\r\nETag: \"$g\"\r\nContent-Length: $q\r\n", ($z ? "Content-Range: bytes $x-$y/$n\r\n" : ''), "\r\n";
    if ($m eq 'GET') { seek $i, $x, 0; while ($q > 0) { my $k = read $i, my $d, ($q > 262144 ? 262144 : $q); return unless $k; print $c $d or return; $q -= $k } } $c->flush } }
