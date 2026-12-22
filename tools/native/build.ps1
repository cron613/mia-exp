# Audio controls are not shipped: the short curves made C slower than Python.
# Pass -Controls to build them again for experiments.
param([string]$Zig = 'zig', [switch]$Controls)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$source = Join-Path $PSScriptRoot 'mia_controls.c'
$outputDir = Join-Path $project 'game/python-packages/mia_cue/native'
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null

$targets = @(
    @('x86_64-windows-gnu', 'mia_controls_win_amd64.dll'),
    @('x86_64-linux-gnu.2.17', 'mia_controls_linux_x86_64.so')
)
if (-not $Controls) { $targets = @() }
foreach ($target in $targets) {
    $output = Join-Path $outputDir $target[1]
    & $Zig cc -target $target[0] -std=c11 -O3 -ffp-contract=off -fvisibility=hidden -shared -s $source -o $output
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host ('Built ' + $target[1])
}
# Zig emits the link-time import library alongside the Windows DLL.
$importLib = Join-Path $outputDir 'mia_controls.lib'
if (Test-Path -LiteralPath $importLib) { Remove-Item -LiteralPath $importLib }

$cryptoDir = Join-Path $project 'game/python-packages/mia_native'
New-Item -ItemType Directory -Force -Path $cryptoDir | Out-Null
$cryptoSource = Join-Path $PSScriptRoot 'mia_aes_gcm.c'
$cryptoOutput = Join-Path $cryptoDir 'mia_crypto_win_amd64.dll'
& $Zig cc -target x86_64-windows-gnu -std=c11 -O3 -shared -s $cryptoSource -lbcrypt -o $cryptoOutput
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$cryptoImportLib = Join-Path $cryptoDir 'mia_aes_gcm.lib'
if (Test-Path -LiteralPath $cryptoImportLib) { Remove-Item -LiteralPath $cryptoImportLib }
Write-Host 'Built mia_crypto_win_amd64.dll'
