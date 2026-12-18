# Starts Auscult at http://127.0.0.1:8000 . Does not open a browser.
# Creates .venv only when missing and installs requirements only when an import fails.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py)) {
    if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv .venv } else { & python -m venv .venv }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create .venv. Install Python 3.10 or newer.' }
}
& $py -c "import fastapi, uvicorn, numpy, scipy, httpx, pydantic" 2>$null
if ($LASTEXITCODE -ne 0) {
    & $py -m pip install --disable-pip-version-check -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency install failed.' }
}
& $py -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
