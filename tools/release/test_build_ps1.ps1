# Logic tests for tools/release/build.ps1 (pwsh -NoProfile -File tools/release/test_build_ps1.ps1).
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

$call = Get-BuildArguments @('py', '-3') 'D:\project\abp' @('full', '1.0.15', '--arch', 'all')
Assert-Equal $call.Exe 'py' 'interpreter'
Assert-Equal $call.Arguments @('-3', 'D:\project\abp\tools\release\build.py', 'full', '1.0.15', '--arch', 'all') 'py launcher arguments'
$call = Get-BuildArguments @('python') '/r' @('patch', '1.0.15', '--base', 'D:\a b\base.tar', 'x; rm -rf /')
Assert-Equal $call.Arguments @('/r\tools\release\build.py', 'patch', '1.0.15', '--base', 'D:\a b\base.tar', 'x; rm -rf /') 'argv elements stay separate'
if ($failures -gt 0) { Write-Host "$failures failure(s)"; exit 1 }
Write-Host 'all passed'
