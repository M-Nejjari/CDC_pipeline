$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$api = 'http://localhost:8083'
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        Invoke-RestMethod -Uri ($api + '/') -TimeoutSec 3 | Out-Null
        $ready = $true
        break
    } catch {
        Start-Sleep -Seconds 2
    }
}
if (-not $ready) { throw 'Kafka Connect ne repond pas. Verifier Docker Desktop et docker compose ps.' }

foreach ($file in @('postgres-commandes.json', 'postgres-sink.json')) {
    $path = Join-Path $projectRoot ('connectors\' + $file)
    $document = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
    $validation = $document.config | ConvertTo-Json -Depth 30 | ConvertFrom-Json
    $validation | Add-Member -NotePropertyName name -NotePropertyValue $document.name
    $uri = "$api/connector-plugins/$($validation.'connector.class')/config/validate"
    $result = Invoke-RestMethod -Uri $uri -Method Put -ContentType 'application/json' -Body ($validation | ConvertTo-Json -Depth 30) -TimeoutSec 45
    if ($result.error_count -ne 0) {
        $fields = $result.configs | Where-Object { $_.value.errors.Count -gt 0 } | ForEach-Object { $_.value.name }
        throw "Configuration invalide pour $($document.name) : $fields"
    }
    $request = @{
        Uri = $api + '/connectors/' + $document.name + '/config'
        Method = 'Put'
        ContentType = 'application/json'
        Body = ($document.config | ConvertTo-Json -Depth 30)
        TimeoutSec = 30
    }
    Invoke-RestMethod @request | Out-Null
    $ok = $false
    for ($i = 0; $i -lt 90; $i++) {
        Start-Sleep -Seconds 1
        try {
            $status = Invoke-RestMethod -Uri ($api + '/connectors/' + $document.name + '/status') -TimeoutSec 5
        } catch { continue }
        $tasks = @($status.tasks)
        $failed = @($tasks | Where-Object { $_.state -eq 'FAILED' })
        if ($status.connector.state -eq 'FAILED' -or $failed.Count -gt 0) {
            Write-Host "$($document.name) : $($status.connector.state) / $($tasks.state)"
            throw ('Connecteur en echec : ' + $document.name + '. Consulter docker compose logs --tail 60 connect.')
        }
        $notRunning = @($tasks | Where-Object { $_.state -ne 'RUNNING' })
        if ($status.connector.state -eq 'RUNNING' -and $tasks.Count -gt 0 -and $notRunning.Count -eq 0) {
            $ok = $true
            Write-Host "$($document.name) : $($status.connector.state) / $($tasks.state)"
            break
        }
    }
    if (-not $ok) { throw ('Delai depasse pour ' + $document.name + '. Verifier son statut et les journaux.') }
}
Write-Host 'Les connecteurs source et sink sont RUNNING.'
