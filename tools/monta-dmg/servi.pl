# servi.pl FILE PORTA SECONDI: un solo file in sola lettura, solo da 127.0.0.1, con gli intervalli (Range)
use strict; use warnings; use IO::Socket::INET;
my ($f, $porta, $sec) = @ARGV; my $n = -s $f; my $fine = time + $sec; $SIG{PIPE} = 'IGNORE'; $SIG{CHLD} = 'IGNORE'; $| = 1;
my $s = IO::Socket::INET->new(LocalAddr => '127.0.0.1', LocalPort => $porta, Listen => 32, ReuseAddr => 1) or die "porta: $!";
$SIG{ALRM} = sub { exit 0 }; alarm $sec; print "pronto $n\n";
while (1) { my $c = $s->accept or next; my $p = fork; if ($p) { close $c; next } alarm $sec;
  open my $h, '<', $f or exit; binmode $h; binmode $c;
  while (defined(my $r = <$c>)) { my ($m) = $r =~ /^(GET|HEAD) \/immagine\.dmg / or do { print "rifiuto $r"; exit }; my ($a, $b, $i) = (0, $n - 1, 0);
    while (defined(my $l = <$c>)) { last if $l =~ /^\r?\n$/; if ($l =~ /^Range:\s*bytes=(\d*)-(\d*)/i) { $i = 1; if ($1 eq '') { $a = $n - $2 } else { $a = $1; $b = $2 if $2 ne '' && $2 < $n } } }
    print "$m ", ($i ? "$a-$b" : 'tutto'), "\n"; my $q = $b - $a + 1;
    print $c 'HTTP/1.1 ', ($i ? '206 Partial Content' : '200 OK'), "\r\nContent-Type: application/x-apple-diskimage\r\nAccept-Ranges: bytes\r\nETag: \"hml1\"\r\nContent-Length: $q\r\n", ($i ? "Content-Range: bytes $a-$b/$n\r\n" : ''), "\r\n";
    if ($m eq 'GET') { seek $h, $a, 0; while ($q > 0) { my $k = read $h, my $d, ($q > 65536 ? 65536 : $q); last unless $k; print $c $d or exit; $q -= $k } } $c->flush } exit }
