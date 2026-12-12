# Windows PowerShell 5.1. The launcher's environment changes are process-local.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$env:PYTHONUTF8 = '1'
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONPATH = ''
$venv = Join-Path $root '.venv\Scripts\python.exe'
$check = 'import struct,sys;sys.exit(not ((3,11)<=sys.version_info[:2]<=(3,12) and struct.calcsize(chr(80))==8))'
$python = $null

if (Test-Path -LiteralPath $venv) {
    $python = $venv
} else {
    # Do not invoke the Microsoft Store placeholder for python.exe.
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($launcher) {
        foreach ($version in '-3.12', '-3.11') {
            # PowerShell 5.1 treats stderr as an error record when redirected.
            $ErrorActionPreference = 'SilentlyContinue'
            & $launcher.Source $version -I -c $check 2>$null
            $ErrorActionPreference = 'Stop'
            if ($LASTEXITCODE -eq 0) {
                & $launcher.Source $version (Join-Path $PSScriptRoot 'bootstrap.py') @args
                exit $LASTEXITCODE
            }
        }
    }
    if (-not $python) {
        foreach ($candidate in (Get-Command python.exe -All -CommandType Application -ErrorAction SilentlyContinue)) {
            if ($candidate.Source -match '\\WindowsApps\\python.exe$') { continue }
            & $candidate.Source -I -c $check
            if ($LASTEXITCODE -eq 0) {
                $python = $candidate.Source
                break
            }
        }
    }
}

if (-not $python) {
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'Windows x64 lazimdir.' }
    Write-Host 'Python 3.12 yalniz layihe qovluguna yuklenecek. Sistem PATH deyismir.'
    $tools = Join-Path $root '.tools'
    $uv = Join-Path $tools 'uv\uv.exe'
    if (-not (Test-Path -LiteralPath $uv)) {
        New-Item -ItemType Directory -Path $tools -Force | Out-Null
        $url = 'https://github.com/astral-sh/uv/releases/download/0.12.13/uv-x86_64-pc-windows-msvc.zip'
        $hash = 'a86c9dc7bad9b03f388583b7187c05fe9951c2e0d392217e8fd43d97787f6ec2'
        $archive = Join-Path $tools 'uv-win.zip'
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $ProgressPreference = 'SilentlyContinue'
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $archive
        if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $hash) { throw 'uv arxivi yoxlamadan kecmedi.' }
        Expand-Archive -LiteralPath $archive -DestinationPath (Join-Path $tools 'uv') -Force
        Remove-Item -LiteralPath $archive
    }
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $tools 'python'
    & $uv venv --python 3.12 --managed-python --seed (Join-Path $root '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Python qurasdirila bilmedi. docs\SETUP.md faylina baxin.' }
    $python = $venv
}
& $python (Join-Path $PSScriptRoot 'bootstrap.py') @args
exit $LASTEXITCODE
