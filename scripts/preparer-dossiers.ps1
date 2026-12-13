$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $projectRoot '.env'
if (-not (Test-Path -LiteralPath $envFile)) {
    $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $lines = foreach ($key in Get-Content -LiteralPath (Join-Path $projectRoot '.env.example')) {
            $bytes = New-Object byte[] 20
            $random.GetBytes($bytes)
            $key + [BitConverter]::ToString($bytes).Replace('-', '')
        }
        Set-Content -LiteralPath $envFile -Value $lines -Encoding ASCII
    } finally {
        $random.Dispose()
    }
}
foreach ($name in @('insertion', 'mise-a-jour', 'suppression', 'snapshot', 'tombstones', 'rejets')) {
    $folder = Join-Path $projectRoot ('data\nifi-output\' + $name)
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
}
Write-Host 'Dossiers de sortie NiFi prets.'
