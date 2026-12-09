<#
.SYNOPSIS
    Gera o instalador do Lazulify para Windows e o latest.yml que o LazuliHub le.

.DESCRIPTION
    Empacota com o NSIS a pasta do PyInstaller (dist\Lazulify, feita por packaging\build.ps1),
    pela receita packaging\installer.nsi. A versao vem de lazulify\__init__.py. A saida fica
    em dist\instalador:

        Lazulify-Setup-<versao>.exe   instalador por usuario, em portugues
        latest.yml                    version, path e sha512 em base64, como o Hub le

    Os dois arquivos vao juntos para a pasta publica de downloads. Este script nao publica
    nada, e so le a pasta de origem: pode rodar com o Lazulify aberto.

    Precisa do NSIS 3 (makensis). Procura no PATH, em Arquivos de Programas e na copia que o
    Tauri guarda em %LOCALAPPDATA%\tauri\NSIS.

    Este arquivo fica em ASCII de proposito: o PowerShell 5.1 le .ps1 sem BOM como ANSI.

.PARAMETER Source
    A pasta do PyInstaller a empacotar. Padrao: dist\Lazulify.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File packaging\installer.ps1
#>
[CmdletBinding()]
param(
    [string]$Source
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$root = Split-Path -Parent $PSScriptRoot
$recipe = Join-Path $PSScriptRoot 'installer.nsi'
$outDir = Join-Path $root 'dist\instalador'
if (-not $Source) { $Source = Join-Path $root 'dist\Lazulify' }

# ------------------------------------------------------------------------------- version
$init = Join-Path $root 'lazulify\__init__.py'
$found = [regex]::Match((Get-Content -LiteralPath $init -Raw -Encoding UTF8), '(?m)^__version__\s*=\s*"([^"]+)"')
if (-not $found.Success) {
    throw "Nao achei __version__ em $init."
}
$version = $found.Groups[1].Value
# The Hub refuses a version or a file name with anything but letters, digits and . _ + -
if ($version -notmatch '^[0-9][0-9A-Za-z._+-]*$' -or $version.Contains('..')) {
    throw "A versao '$version' tem caracteres que o LazuliHub nao aceita (use algo como 1.2.3)."
}
# Four numbers for the .exe version resource, the same way lazulify.spec builds them.
$numbers = @([regex]::Matches($version, '\d+') | ForEach-Object { [int]$_.Value }) + @(0, 0, 0, 0)
$version4 = ($numbers[0..3]) -join '.'

# -------------------------------------------------------------------------------- inputs
if (-not (Test-Path -LiteralPath $Source -PathType Container)) {
    throw "A pasta $Source nao existe. Rode packaging\build.ps1 antes."
}
$Source = (Resolve-Path -LiteralPath $Source).ProviderPath.TrimEnd('\')
$exe = Join-Path $Source 'Lazulify.exe'
if (-not (Test-Path -LiteralPath $exe)) {
    throw "Nao achei Lazulify.exe em $Source. Rode packaging\build.ps1 antes."
}
# A stale folder would ship old code under the new version number.
$packed = (Get-Item -LiteralPath $exe).VersionInfo.ProductVersion
if ($packed -ne $version) {
    throw "A pasta $Source foi empacotada como versao '$packed', mas lazulify\__init__.py diz '$version'. Rode packaging\build.ps1 de novo."
}
foreach ($needed in @($recipe, (Join-Path $root 'LICENSE'), (Join-Path $root 'lazulify\web\icon.ico'))) {
    if (-not (Test-Path -LiteralPath $needed)) {
        throw "Falta o arquivo $needed."
    }
}

# ------------------------------------------------------------------------------ makensis
$candidates = @()
$onPath = Get-Command 'makensis.exe' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if ($onPath) { $candidates += $onPath.Path }
foreach ($base in @(${env:ProgramFiles(x86)}, $env:ProgramFiles)) {
    if ($base) { $candidates += (Join-Path $base 'NSIS\makensis.exe') }
}
if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA 'tauri\NSIS\makensis.exe') }
$makensis = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $makensis) {
    throw "Nao achei o makensis.exe (NSIS 3). Instale o NSIS ou ponha o makensis no PATH."
}
$nsis = [string](& $makensis '/VERSION' | Select-Object -First 1)
if ($nsis -notmatch '^v(\d+)' -or [int]$Matches[1] -lt 3) {
    throw "O makensis em $makensis e '$nsis'; a receita precisa do NSIS 3."
}

# --------------------------------------------------------------------------------- build
$name = "Lazulify-Setup-$version.exe"
$installer = Join-Path $outDir $name
$latest = Join-Path $outDir 'latest.yml'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
# Never leave a latest.yml that describes another installer.
foreach ($stale in @($installer, $latest)) {
    if (Test-Path -LiteralPath $stale) {
        Remove-Item -LiteralPath $stale -Force
    }
}

$clock = [System.Diagnostics.Stopwatch]::StartNew()
# makensis writes its warnings to stderr; that must not count as a PowerShell error.
$ErrorActionPreference = 'Continue'
& $makensis '/V2' '/INPUTCHARSET' 'UTF8' "/DVERSION=$version" "/DVERSION4=$version4" "/DSOURCE=$Source" "/DOUTFILE=$installer" $recipe
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code -ne 0) {
    throw "O makensis falhou (codigo $code)."
}
if (-not (Test-Path -LiteralPath $installer)) {
    throw "O makensis terminou, mas $installer nao existe."
}

# ---------------------------------------------------------------------------- latest.yml
# The electron-builder layout. The Hub reads only the unindented version, path and sha512.
$stream = [System.IO.File]::OpenRead($installer)
try {
    $hasher = [System.Security.Cryptography.SHA512]::Create()
    try {
        $sha512 = [System.Convert]::ToBase64String($hasher.ComputeHash($stream))
    } finally {
        $hasher.Dispose()
    }
} finally {
    $stream.Dispose()
}
$bytes = (Get-Item -LiteralPath $installer).Length
$date = [DateTime]::UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'", [System.Globalization.CultureInfo]::InvariantCulture)
$lines = @(
    "version: $version",
    'files:',
    "  - url: $name",
    "    sha512: $sha512",
    "    size: $bytes",
    "path: $name",
    "sha512: $sha512",
    "releaseDate: '$date'",
    ''
)
# UTF-8 without BOM and with LF: a BOM would hide the first field from the Hub.
[System.IO.File]::WriteAllText($latest, ($lines -join "`n"), (New-Object System.Text.UTF8Encoding($false)))

$summary = '{0}: {1:N1} MB, em {2:N0} s' -f $installer, ($bytes / 1MB), $clock.Elapsed.TotalSeconds
Write-Host ''
Write-Host $summary
Write-Host "latest.yml: $latest (versao $version)"
