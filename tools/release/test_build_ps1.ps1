# Logic tests for tools/release/build.ps1 (pwsh -NoProfile -File tools/release/test_build_ps1.ps1); wsl is mocked.
param([string]$Script = (Join-Path $PSScriptRoot 'build.ps1'))
$ErrorActionPreference = 'Stop'
$failures = 0
function Assert-Equal($Actual, $Expected, [string]$Name) {
    $a = ConvertTo-Json -InputObject @($Actual) -Compress
    $e = ConvertTo-Json -InputObject @($Expected) -Compress
    if ($a -ne $e) { $script:failures += 1; Write-Host "FAIL $Name`n  actual:   $a`n  expected: $e" } else { Write-Host "ok   $Name" }
}
$bytes = [System.IO.File]::ReadAllBytes($Script)
Assert-Equal ($bytes[0..2] -join ',') '239,187,191' 'UTF-8 BOM present'
Assert-Equal ([System.Text.Encoding]::UTF8.GetString($bytes) -match "`r`n") $true 'CRLF line endings'
$errors = $null; $tokens = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($Script, [ref]$tokens, [ref]$errors)
Assert-Equal $errors.Count 0 'no parse errors'
$newer = @('PipelineChainAst', 'TernaryExpressionAst', 'NullConditionalMemberAccessAst', 'NullConditionalIndexExpressionAst')
Assert-Equal ($ast.FindAll({ param($n) $newer -contains $n.GetType().Name }, $true)).Count 0 'no PowerShell 7-only syntax'
. $Script

$o = Split-BuildArguments @('full', '1.0.15', '--arch', 'all')
Assert-Equal @($o.Distro, $o.RepoPath) @('Ubuntu', '~/agent-business-platform') 'defaults'
Assert-Equal $o.Forward @('full', '1.0.15', '--arch', 'all') 'forwarded verbatim'
$o = Split-BuildArguments @('-Distro', 'Ubuntu-22.04', '-RepoPath', '/home/me/repo', 'patch', '1.0.15', '--base', '/home/me/a b.tar', '--arch', 'amd64')
Assert-Equal @($o.Distro, $o.RepoPath) @('Ubuntu-22.04', '/home/me/repo') 'options'
Assert-Equal $o.Forward @('patch', '1.0.15', '--base', '/home/me/a b.tar', '--arch', 'amd64') 'argv keeps spaces as one element'
Assert-Equal (Get-BuildExecArguments 'Ubuntu' '~/agent-business-platform' @('full', '1.0.15', '--out', 'x; rm -rf /')) @('-d', 'Ubuntu', '--cd', '~/agent-business-platform', '--exec', 'sh', 'tools/release/build.sh', 'full', '1.0.15', '--out', 'x; rm -rf /') 'exec argv (no shell string)'
Assert-Equal (ConvertTo-CommandLine @('--base', '/home/me/a b.tar', '')) '--base "/home/me/a b.tar" ""' 'command line quoting'
Assert-Equal (Get-OutputHint 'Ubuntu' @('full', '1.0.15')) '.local/release/1.0.15' 'default output hint'
Assert-Equal (Get-OutputHint 'Ubuntu' @('full', '1.0.15', '--out', '/data/out')) '/data/out' 'explicit output hint'
if ($failures -gt 0) { Write-Host "$failures failure(s)"; exit 1 }
Write-Host 'all passed'
