# Charge .env dans la session PowerShell pour lancer Django HORS de Docker
# (tests rapides, débogage), contre le PostgreSQL et le Redis de docker-compose.
# Usage :  . ./scripts/env-local.ps1      (notez le point au début : « dot-sourcing »)
$racine = Split-Path -Parent $PSScriptRoot
foreach ($ligne in Get-Content (Join-Path $racine ".env") -Encoding UTF8) {
    if ($ligne -match '^\s*([A-Z_][A-Z0-9_]*)=(.*)$') {
        Set-Item -Path "env:$($Matches[1])" -Value $Matches[2]
    }
}
# 127.0.0.1 plutôt que « localhost » : sous Windows, localhost se résout d'abord en IPv6 (::1)
# alors que Docker n'écoute qu'en IPv4 ; chaque connexion attendrait un délai d'expiration.
$env:DATABASE_URL = "postgres://app:$($env:DB_PASSWORD)@127.0.0.1:55432/saint_charles"
$env:REDIS_URL = ""   # sans Redis : cache mémoire et tâches Celery exécutées immédiatement
$env:OIDC_JWKS_URL = "http://localhost:8080/realms/saint-charles/protocol/openid-connect/certs"
Write-Host "Variables chargées. Base : localhost:55432"
