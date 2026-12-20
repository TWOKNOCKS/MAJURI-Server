$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -3.12 -m venv .venv
}
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
& $python -m uvicorn app.main:app --env-file .env --host 127.0.0.1 --port 8000 --reload --no-access-log
