# Génère un fichier .env avec des secrets aléatoires (développement local).
# Usage :  ./scripts/generer-env.ps1
$racine = Split-Path -Parent $PSScriptRoot
$cible = Join-Path $racine ".env"
if (Test-Path $cible) { Write-Host ".env existe déjà : rien n'est modifié."; exit 0 }

function Get-Aleatoire([int]$octets) {
    $b = New-Object byte[] $octets
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
    return [Convert]::ToBase64String($b)
}
function Get-MotDePasse { return (Get-Aleatoire 24) -replace '[+/=]', 'x' }

$contenu = (Get-Content (Join-Path $racine ".env.example") -Raw -Encoding UTF8)
$contenu = $contenu -replace 'DB_PASSWORD=.*', "DB_PASSWORD=$(Get-MotDePasse)"
$contenu = $contenu -replace 'KEYCLOAK_ADMIN_PASSWORD=.*', "KEYCLOAK_ADMIN_PASSWORD=$(Get-MotDePasse)"
$contenu = $contenu -replace 'KEYCLOAK_ADMIN_CLIENT_SECRET=.*', "KEYCLOAK_ADMIN_CLIENT_SECRET=$(Get-MotDePasse)"
$contenu = $contenu -replace 'DJANGO_SECRET_KEY=.*', "DJANGO_SECRET_KEY=$(Get-Aleatoire 48)"
$contenu = $contenu -replace 'CHIFFREMENT_CLES=.*', "CHIFFREMENT_CLES=v1:$(Get-Aleatoire 32)"
$contenu = $contenu -replace 'EMPREINTE_CLE=.*', "EMPREINTE_CLE=$(Get-Aleatoire 32)"
[System.IO.File]::WriteAllText($cible, $contenu)
Write-Host ".env créé avec des secrets aléatoires."
