param([switch]$SecretsOnly)
$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$keys = 'SHOP_PASSWORD','SOURCE_READ_PASSWORD','TARGET_READ_PASSWORD'
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    foreach ($key in $keys) {
        if (-not (Select-String -LiteralPath .env -Pattern "^$key=" -Quiet)) {
            $bytes = New-Object byte[] 20
            $rng.GetBytes($bytes)
            Add-Content -LiteralPath .env -Encoding ASCII -Value ($key+'='+[BitConverter]::ToString($bytes).Replace('-',''))
        }
    }
} finally { $rng.Dispose() }
$values = @{}
foreach ($line in Get-Content .env) {
    $pair=$line.Split('=',2)
    if ($keys -contains $pair[0]) { $values[$pair[0]]=$pair[1] }
}
foreach ($key in $keys) { if (!$values[$key]) {throw "Variable absente $key"} }
if ($SecretsOnly) {return}
try {
    foreach ($service in 'postgres-sink','postgres') {
        $argsDb = @('compose','exec','-T','-e','CDC_READER')
        if ($service -eq 'postgres') {
            $env:CDC_READER = $values.SOURCE_READ_PASSWORD
            $env:CDC_SHOP = $values.SHOP_PASSWORD
            $argsDb += @('-e','CDC_SHOP')
            $db='commandes'
        } else {
            $env:CDC_READER = $values.TARGET_READ_PASSWORD
            $db='commandes_cible'
        }
        Get-Content -Raw sql/interfaces.sql | docker @argsDb $service psql -X -v ON_ERROR_STOP=1 -U postgres -d $db
        if ($LASTEXITCODE -ne 0) {throw "Migration impossible sur $db"}
    }
} finally { $env:CDC_READER=$null; $env:CDC_SHOP=$null }
