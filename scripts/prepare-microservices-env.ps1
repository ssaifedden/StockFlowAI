$ErrorActionPreference = "Stop"

# Run from any directory; the repository root is two levels above this script.
$repoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$envExample = Join-Path $repoRoot ".env.example"
$envFile = Join-Path $repoRoot ".env"

if (-not (Test-Path $envExample)) {
    throw "Missing .env.example at $envExample"
}

if (-not (Test-Path $envFile)) {
    Copy-Item $envExample $envFile
    Write-Host "Created .env from .env.example."
}
else {
    $currentLines = @(Get-Content $envFile)
    $exampleLines = @(Get-Content $envExample)
    $keysToEnsure = @("DOCUMENTS_DB_PASSWORD", "DOCUMENTS_DJANGO_SECRET_KEY", "AUDIT_DB_PASSWORD", "AUDIT_DJANGO_SECRET_KEY")
    $updated = $false

    foreach ($key in $keysToEnsure) {
        $exampleLine = $exampleLines | Where-Object { $_ -match "^$([regex]::Escape($key))=(.+)$" } | Select-Object -First 1
        if (-not $exampleLine) {
            throw "Missing $key in .env.example"
        }

        $match = $currentLines | Where-Object { $_ -match "^\s*$([regex]::Escape($key))=" } | Select-Object -First 1
        if ($match) {
            if ($match -match "^\s*$([regex]::Escape($key))=\s*$") {
                $index = [Array]::IndexOf($currentLines, $match)
                $currentLines[$index] = $exampleLine
                $updated = $true
            }
        }
        else {
            $currentLines += $exampleLine
            $updated = $true
        }
    }

    if ($updated) {
        Set-Content -Path $envFile -Value $currentLines -Encoding UTF8
        Write-Host "Added the missing Documents Service settings to .env."
    }
    else {
        Write-Host "Documents Service settings already exist in .env; no changes made."
    }
}

Push-Location $repoRoot
try {
    docker compose --env-file $envFile -f infra/docker-compose.microservices.yml config --quiet
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose configuration validation failed."
    }
    Write-Host "Docker Compose configuration is valid."
}
finally {
    Pop-Location
}
