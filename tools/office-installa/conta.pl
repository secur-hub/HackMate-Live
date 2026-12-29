# Quante volte al secondo ogni filo chiama Wine: dai messaggi di Wine e del suo server tiene solo i nomi. Uscita: ora filo quante nome
use strict; my %c; $SIG{TERM} = $SIG{INT} = 'IGNORE';
while (<STDIN>) {
  my ($f, $k);
  if (/^([0-9a-f]{4}): (\w+)\(\) = (\w+)(.*)/) { my ($a, $n, $e, $r) = ($1, $2, $3, $4); $f = $a; if ($e ne '0') { $k = "risposta $n $e" } elsif ($n eq 'get_message' && $r =~ /msg=([0-9a-f]+)/) { $k = "messaggio $1" } else { next } }
  elsif (/^([0-9a-f]{4}): (\w+)\(/) { ($f, $k) = ($1, "server $2") }
  elsif (/^(?:[0-9a-f]{4}:)?([0-9a-f]{4}):(trace|warn|fixme|err):(\w+):(\w+)/) { ($f, $k) = ($1, "$2 $3:$4") }
  else { next }
  $c{time() . " $f\t$k"}++;
}
for (sort keys %c) { my ($a, $k) = split /\t/; print "$a $c{$_} $k\n" }
