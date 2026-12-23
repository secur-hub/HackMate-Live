<#
Chiavetta di HackMate con lo schermo nero prima del menu: mette il menu di OpenCore nel modo piu' semplice.
Lavora SOLO sulla chiavetta con etichetta HACKINTOSH. Non tocca il disco del PC.
 1. copia sul Desktop i registri opencore-*.txt e la configurazione di prima (cartella «HackMate-registri»);
 2. menu di solo testo, risoluzione lasciata al PC, nessun conto alla rovescia, niente registro su file.
Uso: PowerShell come amministratore. Con -Cartella si lavora su una cartella qualsiasi (prove).
#>
param([string]$Cartella = '', [string]$Uscita = (Join-Path ([Environment]::GetFolderPath('Desktop')) 'HackMate-registri'))
$ErrorActionPreference = 'Stop'
$punto = $null; $part = $null
try {
    if (-not $Cartella) {
        $v = @(Get-Volume | Where-Object { $_.FileSystemLabel -eq 'HACKINTOSH' -and $_.FileSystem -eq 'FAT32' })
        if ($v.Count -ne 1) { throw "Chiavette HACKINTOSH trovate: $($v.Count). Ne serve una sola." }
        $part = $v[0] | Get-Partition
        if (($part | Get-Disk).BusType -ne 'USB') { throw 'Il volume HACKINTOSH non e'' su una chiavetta USB: mi fermo.' }
        if ($v[0].DriveLetter) { $Cartella = "$($v[0].DriveLetter):\" }
        else {
            # la partizione e' di tipo EFI: Windows non le da' una lettera
            $punto = Join-Path $env:TEMP ('hackmate-' + [guid]::NewGuid().ToString('N')); [void](New-Item -ItemType Directory $punto)
            $part | Add-PartitionAccessPath -AccessPath $punto; $Cartella = $punto
        }
    }
    $conf = Join-Path $Cartella 'EFI\OC\config.plist'
    if (-not (Test-Path -LiteralPath $conf)) { throw 'Sulla chiavetta non trovo EFI\OC\config.plist.' }
    [void](New-Item -ItemType Directory -Force $Uscita)
    $reg = @(Get-ChildItem -LiteralPath $Cartella -Filter 'opencore-*.txt' -File)
    foreach ($r in $reg) { Copy-Item -LiteralPath $r.FullName -Destination $Uscita -Force }
    Write-Host "Registri di OpenCore trovati: $($reg.Count)"
    $prima = Join-Path $Uscita 'config-prima.plist'
    if (-not (Test-Path -LiteralPath $prima)) { Copy-Item -LiteralPath $conf -Destination $prima }

    $t = [IO.File]::ReadAllText($conf)
    function Set-Valore([string]$testo, [string]$chiave, [string]$nuovo) {
        $re = [regex]("(<key>$chiave</key>\s*)(<string>[^<]*</string>|<string\s*/>|<integer>[^<]*</integer>)")
        if ($re.Matches($testo).Count -ne 1) { throw "Voce $chiave non trovata una volta sola: non cambio niente." }
        $re.Replace($testo, [Text.RegularExpressions.MatchEvaluator]{ param($m) $m.Groups[1].Value + $nuovo })
    }
    $t = Set-Valore $t 'PickerMode' '<string>Builtin</string>'
    $t = Set-Valore $t 'Resolution' '<string></string>'
    $t = Set-Valore $t 'Timeout' '<integer>0</integer>'
    $t = Set-Valore $t 'Target' '<integer>3</integer>'
    [void][xml]($t -replace '<!DOCTYPE[^>]*>', '')      # deve restare un XML valido
    [IO.File]::WriteAllText($conf, $t, (New-Object Text.UTF8Encoding $false))
    if ([IO.File]::ReadAllText($conf) -ne $t) { throw 'La rilettura non torna: rimetti config-prima.plist.' }
    Write-Host 'FATTO: menu di testo, risoluzione del PC, nessun conto alla rovescia.'
    Write-Host "Copie salvate in: $Uscita"
}
finally {
    if ($punto) { $part | Remove-PartitionAccessPath -AccessPath $punto; Remove-Item -LiteralPath $punto -Confirm:$false }
}
