$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "=== Rewind AI Windows Setup ===" -ForegroundColor Cyan

# Detect Python 3.11+
$PythonExe = $null
foreach ($candidate in @(
    (Get-Command python -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source),
    "$env:LocalAppData\Programs\Python\Python313\python.exe",
    "$env:LocalAppData\Programs\Python\Python312\python.exe",
    "$env:LocalAppData\Programs\Python\Python311\python.exe"
)) {
    if ($candidate -and (Test-Path $candidate)) {
        $ver = & $candidate -c "import sys; print(int(sys.version_info >= (3, 11)))" 2>$null
        if ($ver -eq "1") {
            $PythonExe = $candidate
            break
        }
    }
}

if (-not $PythonExe) {
    Write-Error "Python 3.11+ is required. Please install Python 3.11+ and re-run setup.ps1."
}

Write-Host "Using Python: $PythonExe"

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment .venv..."
    & $PythonExe -m venv .venv
}

Write-Host "Installing backend dependencies..."
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example"
}

Write-Host "Installing frontend dependencies..."
Push-Location frontend
npm install
Pop-Location

Write-Host "Initializing Git demo fixture..."
& .\.venv\Scripts\python.exe fixtures\init_git_fixture.py

Write-Host "Running system doctor..."
& .\.venv\Scripts\python.exe scripts\doctor.py

Write-Host "Setup complete. Run .\scripts\start.ps1 to launch Rewind AI." -ForegroundColor Green
