# Launch both Backend (FastAPI) and Frontend (Vite) for The Care Circle
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$nodeDir = "$env:LOCALAPPDATA\Programs\nodejs"
if (Test-Path "$nodeDir\node.exe") {
    $env:PATH = "$nodeDir;$env:PATH"
}

Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; `$env:PATH='$nodeDir;' + `$env:PATH; & '$nodeDir\npm.cmd' run dev"
Write-Host "The Care Circle starting at http://localhost:5173 (Backend: http://127.0.0.1:8000)"

