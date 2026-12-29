binmode STDOUT, ':utf8';
# Solo prove: fa quello che farebbe chi è davanti al Mac, parlando col motore come la finestra. persona.pl MOTORE
use strict; use warnings; use JSON::PP; use IPC::Open2; use File::Temp qw(tempdir); use Time::HiRes qw(sleep);
$| = 1;
my $motore = shift; my $dir = tempdir('hml-prova-XXXXXX', TMPDIR => 1);
my $pid = open2(my $su, my $giu, '/usr/bin/perl', $motore, '--stato', $dir); $giu->autoflush(1); $su->blocking(0);
sub dice { print $giu encode_json({@_}), "\n" }
my ($arrivato, $ora, @righe) = ('', {});
sub stato {    # una riga JSON per ogni cambiamento
    while (sysread $su, $arrivato, 65536, length $arrivato) { }
    while ($arrivato =~ s/\A([^\n]*)\n//) { $ora = decode_json($1); push @righe, @{ $ora->{righe} } }
    return { %$ora, righe => \@righe };
}
my ($codice, $entrato, %visto, $n) = ('', 0); $n = 0;
$SIG{PIPE} = 'IGNORE';
for (1 .. 4200) {
    sleep 0.4;
    my $d = stato(); next unless $d->{fase};
    dice(tipo => 'vista');
    if (!$codice && $d->{fase} eq 'spento') { print "ESITO spento-in-partenza SI\n" if !$visto{s}++; dice(tipo => 'collega') }
    if ($d->{codice} && $d->{codice} ne $codice) { $codice = $d->{codice}; print "CODICE-A $codice\n" }
    if ($d->{fase} eq 'chiede') { dice(tipo => 'accesso', ok => 1, cid => $d->{ospite_cid}); $entrato = 1; next }
    if (my $q = $d->{richiesta}) {
        next if $visto{$q->{id}}++;
        print "richiesta $q->{passo} ", $q->{testo} // '', "\n";
        if ($q->{parola}) { dice(tipo => 'passo', ok => 1, id => $q->{id}, passo => $q->{passo}, testo => $q->{testo} // '', parola => 'no'); sleep 1.5; print 'ESITO senza-parola ', (stato()->{comandi} ? 'ACCESO' : 'resta spento SI'), "\n" }
        dice(tipo => 'passo', ok => $q->{passo} eq 'comando' ? 0 : 1, id => $q->{id}, passo => $q->{passo}, testo => $q->{testo} // '', parola => $q->{parola});
    }
    for my $r (@{ $d->{righe} }) { next if $r->{n} <= $n; $n = $r->{n}; my $t = $r->{testo}; $t =~ s/\n/ | /g; print "schermo: ", substr($t, 0, 160), "\n" }
    print "errore: $d->{errore}\n" if $d->{errore} && !$visto{"e$d->{errore}"}++;
    last if $entrato && $d->{fase} eq 'attesa';
}
close $giu; print "finito\n";
