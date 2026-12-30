# Plays the game from this folder, after tools\compile.py and tools\build.py. The player is the one of sm64-doom-win. The paths come from config.json.
#   powershell -File start.ps1            the first time from power-on, and it keeps a state. Later it begins there
#   powershell -File start.ps1 -PowerOn   always from power-on
#   powershell -File start.ps1 -Game FILE  another input file, such as build/freedoom/ep1/coin-operated.n64replay
# Everything else goes to play.exe, for example: powershell -File start.ps1 --upscale 4
param([switch]$PowerOn, [string]$Game = '', [Parameter(ValueFromRemainingArguments = $true)][string[]]$Options = @())
$ErrorActionPreference = 'Stop'
$b = Join-Path $PSScriptRoot 'build'
$config = Get-Content (Join-Path $PSScriptRoot 'config.json') -Raw | ConvertFrom-Json
$rom = $config.rom
$win = if ([IO.Path]::IsPathRooted($config.win)) { $config.win } else { Join-Path $PSScriptRoot $config.win }
$game = if ($Game) { $Game } else { Join-Path $b 'coin-operated.n64replay' }
$exe = Join-Path $win 'build\play.exe'
$boot = Join-Path $b 'program\boot.bin'
foreach ($f in $game, $exe, $boot) { if (-not (Test-Path $f)) { throw "$f is missing. README.md says how to build it." } }
$state = Join-Path $b ('start_' + (Get-FileHash $game -Algorithm SHA1).Hash.Substring(0, 10) + '.state')
if ($PowerOn) { & $exe $rom $game --boot $boot @Options }
elseif (Test-Path $state) { & $exe $rom $game --boot $boot --state $state @Options }
else {
    Get-ChildItem $b -Filter 'start_*.state' | Remove-Item
    & $exe $rom $game --boot $boot --save-state $state @Options
}
exit $LASTEXITCODE
