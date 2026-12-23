<?php
/*
 * HackMate-Live, modalità assistita: il punto d'incontro fra la live e la console.
 *
 * Tiene due caselle per sessione, "a" (dalla live) e "c" (dalla console), come file nella cartella hml-dati. I messaggi
 * arrivano già cifrati e firmati: qui non c'è nessuna chiave e non si può leggere né falsificare niente.
 *
 * Solo POST, risposta sempre in JSON con codice 200 (certi spazi condivisi sostituiscono le pagine d'errore):
 *   a=apri   s=SESSIONE              la live apre una sessione nuova
 *   a=scrivi s=SESSIONE b=a|c m=...  aggiunge messaggi, uno per riga
 *   a=leggi  s=SESSIONE b=a|c da=N   messaggi dal punto N in poi, e il punto a cui si è arrivati
 *   a=chiudi s=SESSIONE              cancella la sessione
 *
 * Va bene PHP 5.6 o più recente. Nessun database.
 */

define('CARTELLA', dirname(__FILE__) . '/hml-dati');
define('GUARDIA', "<?php exit; ?>\n");      // i file sono .php: aperti dal browser non mostrano niente, su qualsiasi server
define('MAX_MESSAGGIO', 300000);
define('MAX_CASELLA', 40000000);
define('MAX_SESSIONI', 30);
define('MAX_LETTURA', 600000);
define('VITA', 86400);                      // senza messaggi da un giorno: si cancella
define('VITA_MAI_USATA', 7200);             // nessuna console si è mai collegata: due ore

ini_set('display_errors', '0');
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

function rispondi($doc)
{
    echo json_encode($doc);
    exit;
}

function errore($codice)
{
    rispondi(array('ok' => false, 'errore' => $codice));
}

function campo($nome)
{
    return isset($_POST[$nome]) && is_string($_POST[$nome]) ? $_POST[$nome] : '';
}

function percorso($sessione, $casella)
{
    return CARTELLA . '/' . $sessione . '-' . $casella . '.php';
}

function sessioni()
{
    $nomi = array();
    foreach ((array) glob(CARTELLA . '/*-a.php') as $file) {
        $nome = substr(basename($file), 0, -6);
        if (preg_match('/^[0-9a-f]{32}\z/', $nome)) {
            $nomi[] = $nome;
        }
    }
    return $nomi;
}

function cancella($sessione)
{
    foreach (array('a', 'c') as $casella) {
        @unlink(percorso($sessione, $casella));
    }
}

function pulizia()
{
    foreach (sessioni() as $nome) {
        $console = percorso($nome, 'c');
        $usata = @filesize($console) > strlen(GUARDIA);
        $ultimo = max((int) @filemtime(percorso($nome, 'a')), (int) @filemtime($console));
        if (time() - $ultimo > ($usata ? VITA : VITA_MAI_USATA)) {
            cancella($nome);
        }
    }
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    // Aperto dal browser: serve a controllare che il caricamento sia andato bene.
    $scrive = (is_dir(CARTELLA) || @mkdir(CARTELLA, 0700)) && is_writable(CARTELLA);
    rispondi(array('ok' => $scrive, 'servizio' => 'hackmate-live-assistenza', 'versione' => 1,
        'cartella' => $scrive ? 'scrivibile' : 'NON scrivibile'));
}

$sessione = campo('s');
if (!preg_match('/^[0-9a-f]{32}\z/', $sessione)) {
    errore('sessione-non-valida');
}
$azione = campo('a');

if ($azione === 'apri') {
    if (!is_dir(CARTELLA) && !@mkdir(CARTELLA, 0700)) {
        errore('cartella-non-scrivibile');
    }
    if (!is_file(CARTELLA . '/index.html')) {
        @file_put_contents(CARTELLA . '/index.html', '');      // niente elenco dei file
    }
    pulizia();
    if (is_file(percorso($sessione, 'a'))) {
        rispondi(array('ok' => true));      // la prima risposta si era persa per strada
    }
    if (count(sessioni()) >= MAX_SESSIONI) {
        errore('troppe-sessioni');
    }
    foreach (array('c', 'a') as $casella) {
        if (@file_put_contents(percorso($sessione, $casella), GUARDIA) === false) {
            errore('cartella-non-scrivibile');
        }
    }
    rispondi(array('ok' => true));
}

if (!is_file(percorso($sessione, 'a'))) {
    errore('sessione-sconosciuta');
}

if ($azione === 'chiudi') {
    cancella($sessione);
    rispondi(array('ok' => true));
}

$casella = campo('b');
if ($casella !== 'a' && $casella !== 'c') {
    errore('casella-non-valida');
}
$file = percorso($sessione, $casella);

if ($azione === 'scrivi') {
    $righe = explode("\n", campo('m'));
    foreach ($righe as $riga) {
        if (strlen($riga) > MAX_MESSAGGIO || !preg_match('/^[A-Za-z0-9+\/]+={0,2}\z/', $riga)) {
            errore('messaggio-non-valido');
        }
    }
    $testo = implode("\n", $righe) . "\n";
    $f = @fopen($file, 'r+b');              // r+: se nel frattempo la sessione è stata cancellata non la ricrea
    if (!$f || !flock($f, LOCK_EX)) {
        errore('scrittura');
    }
    fseek($f, 0, SEEK_END);
    $prima = ftell($f);
    if ($prima + strlen($testo) > MAX_CASELLA) {
        errore('casella-piena');
    }
    if (fwrite($f, $testo) !== strlen($testo) || !fflush($f)) {
        ftruncate($f, $prima);              // disco pieno: niente messaggi a metà
        errore('scrittura');
    }
    flock($f, LOCK_UN);
    fclose($f);
    rispondi(array('ok' => true));
}

if ($azione === 'leggi') {
    $da = campo('da');
    $da = preg_match('/^[0-9]{1,9}\z/', $da) ? max((int) $da, strlen(GUARDIA)) : strlen(GUARDIA);
    $f = @fopen($file, 'rb');
    if (!$f || !flock($f, LOCK_SH)) {
        errore('lettura');
    }
    fseek($f, 0, SEEK_END);
    $lunghezza = ftell($f);
    $messaggi = array();
    if ($da < $lunghezza) {
        fseek($f, $da);
        $pezzo = stream_get_contents($f, MAX_LETTURA);
        $ultimo = strrpos($pezzo, "\n");
        if ($ultimo !== false) {
            $messaggi = explode("\n", substr($pezzo, 0, $ultimo));
            $da += $ultimo + 1;
        }
    }
    flock($f, LOCK_UN);
    fclose($f);
    rispondi(array('ok' => true, 'm' => $messaggi, 'fine' => $da, 'altro' => $da < $lunghezza));
}

errore('azione-non-valida');
