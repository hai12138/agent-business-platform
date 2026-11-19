# Locates Python >= 3.9 and runs tools\start_platform.py.
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'tools\start_platform.py'
$check = 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'
$launchers = @(@('py', '-3'), @('python'))
foreach ($launcher in $launchers) {
    if (-not (Get-Command $launcher[0] -ErrorAction SilentlyContinue)) { continue }
    $extra = @($launcher | Select-Object -Skip 1)
    & $launcher[0] @extra -c $check 2>$null
    if ($LASTEXITCODE -eq 0) {
        & $launcher[0] @extra $script @args
        exit $LASTEXITCODE
    }
}
Write-Error '需要 Python 3.9 或更高版本（py -3 / python）。'
exit 1
