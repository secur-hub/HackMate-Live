# Carica il portalino della modalita' assistita su uno spazio web, con FTP cifrato (FTPS).
# La password si scrive senza che si veda: arriva a curl dall'ingresso standard, non sulla riga di comando, e non viene salvata.
# Ogni file si carica da solo e se ne controlla la dimensione sul server: un caricamento interrotto puo' lasciare un file vuoto.
#   -Server    nome del server FTP, come scritto nel suo certificato
#   -Cartella  dove mettere i file, dalla radice FTP (su Aruba: www.dominio.it/assistenza)
#   -Sito      l'indirizzo web di quella cartella
param(
    [Parameter(Mandatory = $true)][string]$Server,
    [Parameter(Mandatory = $true)][string]$Cartella,
    [Parameter(Mandatory = $true)][string]$Sito,
    [string]$Utente = (Read-Host 'Nome utente FTP')
)
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Sito = $Sito.TrimEnd('/') + '/'
$qui = Join-Path $PSScriptRoot 'portalino'

function Read-Portalino {
    try { Invoke-RestMethod -Uri ($Sito + 'api.php?ora=' + [DateTime]::Now.Ticks) -TimeoutSec 20 } catch { $null }
}

# Se la cartella esiste gia' e non e' la nostra, non si sovrascrive niente.
$prima = Read-Portalino
if (-not $prima -or $prima.servizio -ne 'hackmate-live-assistenza') {
    $occupata = $true
    try { $null = Invoke-WebRequest -Uri $Sito -UseBasicParsing -TimeoutSec 20 }
    catch { if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 404) { $occupata = $false } }
    if ($occupata) { Write-Host "In $Sito c'e' gia' qualcosa (o il sito non risponde): non carico niente."; exit 1 }
}

$segreta = Read-Host "Password FTP di $Utente" -AsSecureString
$chiara = (New-Object Management.Automation.PSCredential $Utente, $segreta).GetNetworkCredential().Password
$accesso = 'user = "' + ($Utente + ':' + $chiara).Replace('\', '\\').Replace('"', '\"') + '"'
$OutputEncoding = New-Object Text.UTF8Encoding $false
$curl = Join-Path $env:SystemRoot 'System32\curl.exe'         # percorso intero: certi terminali non hanno System32 nel PATH
$comuni = @('-K', '-', '--ssl-reqd', '--silent', '--show-error', '--connect-timeout', '20', '--max-time', '60')
# TLS 1.2: con l'1.3 la chiusura del canale dati puo' far perdere la fine del file.
$comuni += @('--tls-max', '1.2')
$radice = 'ftp://' + $Server + '/' + $Cartella.Trim('/') + '/'

foreach ($nome in '.htaccess', 'console.css', 'console.js', 'index.html', 'api.php') {
    $file = Join-Path $qui $nome
    $attesa = (Get-Item -LiteralPath $file -Force).Length
    $arrivata = -1
    for ($volta = 1; $volta -le 3 -and $arrivata -ne $attesa; $volta++) {
        $accesso | & $curl @comuni --ftp-create-dirs -T $file ($radice + $nome)
        if ($LASTEXITCODE -eq 67) { Write-Host 'Nome utente o password non accettati.'; exit 1 }   # non si insiste: l'accesso si puo' bloccare
        if ($LASTEXITCODE -ne 0) { continue }
        $riga = $accesso | & $curl @comuni -I ($radice + $nome) | Select-String '^Content-Length: *(\d+)'
        if ($riga) { $arrivata = [long]$riga.Matches[0].Groups[1].Value }
    }
    if ($arrivata -ne $attesa) { Write-Host "$nome non e' arrivato intero ($arrivata byte su $attesa)."; exit 1 }
    Write-Host "  $nome  $arrivata byte"
}

$dopo = Read-Portalino
if ($dopo -and $dopo.ok -and $dopo.servizio -eq 'hackmate-live-assistenza') { Write-Host "Fatto: la console e' su $Sito" }
elseif ($dopo) { Write-Host "File caricati, ma la cartella non e' scrivibile da PHP: cambia i permessi di $Cartella."; exit 1 }
else { Write-Host "File caricati, ma $($Sito)api.php non risponde: controlla la cartella e che PHP sia attivo."; exit 1 }
