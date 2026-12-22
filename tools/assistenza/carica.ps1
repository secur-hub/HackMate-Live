# Carica il portalino della modalita' assistita su uno spazio web, con FTP cifrato (FTPS).
# La password la chiede curl: non si vede, non finisce nella cronologia e non viene salvata.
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
    try { Invoke-RestMethod -Uri ($Sito + 'api.php') -TimeoutSec 20 } catch { $null }
}

# Se la cartella esiste gia' e non e' la nostra, non si sovrascrive niente.
$prima = Read-Portalino
if (-not $prima -or $prima.servizio -ne 'hackmate-live-assistenza') {
    $occupata = $true
    try { $null = Invoke-WebRequest -Uri $Sito -UseBasicParsing -TimeoutSec 20 }
    catch { if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 404) { $occupata = $false } }
    if ($occupata) { Write-Host "In $Sito c'e' gia' qualcosa (o il sito non risponde): non carico niente."; exit 1 }
}

$argomenti = @('--ssl-reqd', '--ftp-create-dirs', '--fail', '--show-error', '--silent', '--connect-timeout', '20', '-u', $Utente)
foreach ($nome in '.htaccess', 'console.css', 'console.js', 'index.html', 'api.php') {
    $argomenti += @('-T', (Join-Path $qui $nome), ('ftp://' + $Server + '/' + $Cartella.Trim('/') + '/' + $nome))
}
& curl.exe @argomenti
if ($LASTEXITCODE -ne 0) { Write-Host "Caricamento non riuscito (curl: $LASTEXITCODE)."; exit 1 }

$dopo = Read-Portalino
if ($dopo -and $dopo.ok -and $dopo.servizio -eq 'hackmate-live-assistenza') { Write-Host "Fatto: la console e' su $Sito" }
elseif ($dopo) { Write-Host "File caricati, ma la cartella non e' scrivibile da PHP: cambia i permessi di $Cartella."; exit 1 }
else { Write-Host "File caricati, ma $($Sito)api.php non risponde: controlla la cartella e che PHP sia attivo."; exit 1 }
