<#
.SYNOPSIS
    Empacota o Lazulify para Windows: gera dist\Lazulify\Lazulify.exe (pasta unica, sem console).

.DESCRIPTION
    Usa o PyInstaller do .venv do projeto com a receita packaging\lazulify.spec. A interface ja
    precisa estar compilada em lazulify\web (npm run build em frontend). A saida fica em build\
    e dist\ na raiz do projeto; a pasta dist\Lazulify inteira e o que se compartilha.

    Este arquivo fica em ASCII de proposito: o PowerShell 5.1 le .ps1 sem BOM como ANSI.

.PARAMETER Console
    Gera um gemeo de diagnostico com terminal, dist\Lazulify-console, para ler um traceback de
    inicializacao. Nao e para compartilhar.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File packaging\build.ps1
#>
[CmdletBinding()]
param(
    [switch]$Console
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$spec = Join-Path $PSScriptRoot 'lazulify.spec'
$distRoot = Join-Path $root 'dist'
$workRoot = Join-Path $root 'build'
$name = 'Lazulify'
if ($Console) { $name = 'Lazulify-console' }
$target = Join-Path $distRoot $name
$exe = Join-Path $target ($name + '.exe')

if (-not (Test-Path -LiteralPath $python)) {
    throw "Ambiente nao encontrado em $python. Veja 'Instalar' no README.md."
}
& $python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('PyInstaller') else 1)"
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller nao esta no .venv. Rode: .venv\Scripts\python.exe -m pip install pyinstaller"
}
if (-not (Test-Path -LiteralPath (Join-Path $root 'lazulify\web\index.html'))) {
    throw "A interface nao foi compilada (lazulify\web\index.html). Rode 'npm run build' em frontend."
}

# A running copy keeps its files locked, and the old folder could not be replaced.
$running = @(Get-CimInstance Win32_Process -Filter "Name = '$name.exe'" | Where-Object {
    $_.ExecutablePath -and $_.ExecutablePath.StartsWith($target + '\', [System.StringComparison]::OrdinalIgnoreCase)
})
if ($running.Count -gt 0) {
    throw "Feche o $name aberto a partir de $target antes de empacotar de novo."
}

# Start from a clean state: only this build's own folders are removed.
foreach ($stale in @((Join-Path $workRoot 'lazulify'), $target)) {
    if (Test-Path -LiteralPath $stale) {
        Remove-Item -LiteralPath $stale -Recurse -Force
    }
}

$env:LAZULIFY_BUILD_CONSOLE = '0'
if ($Console) { $env:LAZULIFY_BUILD_CONSOLE = '1' }

$clock = [System.Diagnostics.Stopwatch]::StartNew()
# PyInstaller writes its log to stderr; that must not count as a PowerShell error.
$ErrorActionPreference = 'Continue'
& $python -m PyInstaller $spec --noconfirm --distpath $distRoot --workpath $workRoot
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
$env:LAZULIFY_BUILD_CONSOLE = $null
if ($code -ne 0) {
    throw "O PyInstaller falhou (codigo $code)."
}
if (-not (Test-Path -LiteralPath $exe)) {
    throw "O PyInstaller terminou, mas $exe nao existe."
}

$files = @(Get-ChildItem -LiteralPath $target -Recurse -File)
$bytes = ($files | Measure-Object -Property Length -Sum).Sum
$summary = '{0}: {1} arquivos, {2:N1} MB, em {3:N0} s' -f $target, $files.Count, ($bytes / 1MB), $clock.Elapsed.TotalSeconds
Write-Host ''
Write-Host $summary
Write-Host "Executavel: $exe"
