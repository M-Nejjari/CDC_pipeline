param(
    [ValidateSet('installer','demarrer','etat','test','demo','reprendre','arreter')]
    [string]$Action='etat',
    [ValidateRange(0,30)][int]$Attente=0
)
$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$dc=@('compose','-f','compose.yaml','-f','compose.app.yaml')
function Invoke-LaboDocker {
    docker @dc @args
    if ($LASTEXITCODE -ne 0) {throw "Echec de Docker Compose"}
}
function Invoke-LaboPython {
    python -X utf8 @args
    if ($LASTEXITCODE -ne 0) {throw 'Verification interrompue'}
}
switch ($Action) {
    'installer' {
        & "$PSScriptRoot/preparer-dossiers.ps1"
        & "$PSScriptRoot/interfaces.ps1" -SecretsOnly
        Invoke-LaboDocker config --quiet
        Invoke-LaboDocker run --rm --no-deps --user 0 --entrypoint sh kafka -ec 'if [ ! -e /tmp/kafka-logs/meta.properties ]; then chown 1000:1000 /tmp/kafka-logs; fi'
        Invoke-LaboDocker up -d --wait --wait-timeout 180 postgres postgres-sink kafka
        & "$PSScriptRoot/interfaces.ps1"
        Invoke-LaboDocker up -d --wait --wait-timeout 240 connect nifi kafka-ui
        & "$PSScriptRoot/configurer-connecteurs.ps1"
        Invoke-LaboPython scripts/importer_nifi.py
        Invoke-LaboDocker build boutique
        Invoke-LaboDocker up -d --no-deps --wait boutique ventes suivi
    }
    'demarrer' { Invoke-LaboDocker start --wait --wait-timeout 240 }
    'etat' {
        Invoke-LaboDocker ps
        $api='http://127.0.0.1:8083/connectors'
        foreach ($n in (Invoke-RestMethod $api -TimeoutSec 5)) {
            $s=Invoke-RestMethod "$api/$n/status" -TimeoutSec 5
            Write-Output "$n $($s.connector.state) / $($s.tasks.state)"
        }
    }
    'test' { Invoke-LaboPython scripts/verifier_sink.py --pause }
    'demo' { Invoke-LaboPython scripts/demonstration.py --attente $Attente }
    'reprendre' {
        $nom=(Get-Content -Raw connectors/postgres-sink.json|ConvertFrom-Json).name
        $url="http://127.0.0.1:8083/connectors/$nom"
        $s=Invoke-RestMethod "$url/status" -TimeoutSec 5
        if ($s.connector.state -eq 'PAUSED') {Invoke-RestMethod "$url/resume" -Method Put -TimeoutSec 10 | Out-Null}
        for ($i=0;$i -lt 45;$i++) {
            $s=Invoke-RestMethod "$url/status" -TimeoutSec 5
            if ($s.connector.state -eq 'RUNNING' -and $s.tasks.Count -gt 0 -and !($s.tasks | Where-Object state -ne 'RUNNING')) {
                Write-Output "$nom RUNNING"
                return
            }
            Start-Sleep -Seconds 1
        }
        throw "Verifier le statut et les journaux du sink"
    }
    'arreter' { Invoke-LaboDocker stop -t 75 }
}

