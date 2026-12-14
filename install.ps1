$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Test-Python312([string]$Executable, [string[]]$PrefixArgs = @()) {
    & $Executable @PrefixArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)" *> $null
    return $LASTEXITCODE -eq 0
}

$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $venvPython -PathType Leaf) {
    if (-not (Test-Python312 $venvPython)) { throw 'Existing .venv uses Python older than 3.12. Move it aside manually, then rerun install.ps1.' }
    $selectedPython = $venvPython
    Write-Host 'Reusing existing Python 3.12+ virtual environment.'
} else {
    if (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.venv') -PathType Leaf) { throw '.venv exists as a file; it was left untouched.' }
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    $selected = $null
    if ($launcher) {
        foreach ($version in @('3.14','3.13','3.12')) {
            & $launcher.Source "-$version" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)" *> $null
            if ($LASTEXITCODE -eq 0) { $selected = @($launcher.Source, "-$version"); break }
        }
    }
    if (-not $selected) {
        $python = Get-Command python -ErrorAction SilentlyContinue
        if ($python -and (Test-Python312 $python.Source)) { $selected = @($python.Source) }
    }
    if (-not $selected) { throw 'Python 3.12 or newer was not found. Install Python 3.12+ and rerun this script.' }
    $exe = $selected[0]
    $prefix = @($selected | Select-Object -Skip 1)
    & $exe @prefix -m venv (Join-Path $PSScriptRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create .venv.' }
    $selectedPython = $venvPython
}

Write-Host 'Installing SkarfNet dependencies into .venv…'
& $selectedPython -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. The existing project data was not changed.' }
& $selectedPython -c "import textual, typer, httpx, sqlalchemy, pydantic; from backend.database import init_db; init_db(); print('SkarfNet core check passed')"
if ($LASTEXITCODE -ne 0) { throw 'SkarfNet startup check failed.' }
Write-Host ''
Write-Host 'Install complete. Start the interactive terminal with .\start.bat'
