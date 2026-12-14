# Logic tests for local.ps1 (pwsh -NoProfile -File tools/release/test_local_ps1.ps1); wsl is mocked.
param([string]$Script = (Join-Path $PSScriptRoot '..\..\local.ps1'))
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

function wsl {
    $a = @($args)
    $global:LASTEXITCODE = 0
    if ($a[0] -eq '-l') { return @('  NAME              STATE           VERSION', '* docker-desktop   Running         2', '  Ubuntu-22.04      Stopped         2', '  Debian            Stopped         2') }
}

# arguments
$o = Split-LocalArguments @('up', '-InstallDir', 'E:\x\', '-Port', '9090', '-Distro', 'Debian')
Assert-Equal @($o.Verb, $o.InstallDir, $o.Port, $o.Distro) @('up', 'E:\x\', 9090, 'Debian') 'options'
$o = Split-LocalArguments @('logs', 'platform', '--tail', '20')
Assert-Equal @($o.Verb, $o.Port) @('logs', 8080) 'defaults'
Assert-Equal $o.Rest @('platform', '--tail', '20') 'logs arguments pass through'
$threw = $false; try { Split-LocalArguments @('up', '-Port', 'abc') | Out-Null } catch { $threw = $_.Exception.Message.StartsWith('LOCAL:') }
Assert-Equal $threw $true 'a bad port is refused'

# distro choice and integration message
$found = Get-WslDistros
Assert-Equal $found.Names @('docker-desktop', 'Ubuntu-22.04', 'Debian') 'distros parsed'
Assert-Equal $found.Default 'docker-desktop' 'default parsed'
Assert-Equal (Select-Distro -Requested $null -Names $found.Names -Default $found.Default) 'Ubuntu-22.04' 'docker-desktop is never chosen; first usable'
Assert-Equal (Select-Distro -Requested 'Debian' -Names $found.Names -Default $found.Default) 'Debian' 'requested distro'
Assert-Equal (Select-Distro -Requested 'Nope' -Names $found.Names -Default $found.Default) $null 'unknown requested distro'
Assert-Equal (Select-Distro -Requested 'docker-desktop' -Names $found.Names -Default $null) $null 'docker-desktop requested'
Assert-Equal (Select-Distro -Requested $null -Names @('docker-desktop') -Default 'docker-desktop') $null 'only docker-desktop'
Assert-Equal (Select-Distro -Requested $null -Names @('Debian', 'Ubuntu') -Default 'Ubuntu') 'Ubuntu' 'the default distro wins'
$message = Get-IntegrationMessage 'Ubuntu-22.04'
Assert-Equal ($message -match 'Settings -> Resources -> WSL integration' -and $message -match 'Ubuntu-22.04') $true 'integration message names the setting and the distro'

# install or upgrade
Assert-Equal (Get-InstallAction $false) 'install' 'first run installs'
Assert-Equal (Get-InstallAction $true) 'upgrade' 'later runs upgrade'
Assert-Equal (Get-AbpArguments -Action 'install' -ReleaseDir 'D:\r\local' -InstallDir 'D:\abp-local' -Distro 'Ubuntu' -Port 8080) @('-Local', '-Distro', 'Ubuntu', '-Project', 'abp-local', '-InstallDir', 'D:\abp-local', 'install', 'D:\r\local', '--http', '--domain', 'localhost', '--port-http', '8080', '--bind', '127.0.0.1') 'install arguments'
Assert-Equal (Get-AbpArguments -Action 'upgrade' -ReleaseDir 'D:\r\local' -InstallDir 'D:\abp-local' -Distro 'Ubuntu' -Port 8080) @('-Local', '-Distro', 'Ubuntu', '-Project', 'abp-local', '-InstallDir', 'D:\abp-local', 'upgrade', 'D:\r\local') 'upgrade arguments'
Assert-Equal (Get-DefaultInstallDir $true) 'D:\abp-local' 'default install dir'
Assert-Equal (Get-DefaultInstallDir $false) 'C:\abp-local' 'fallback without D:'

# reset confirmation and password
Assert-Equal (Test-ResetConfirmation 'RESET') $true 'RESET confirms'
foreach ($answer in @('reset', 'Reset', 'yes', '', 'RESET ', $null)) { Assert-Equal (Test-ResetConfirmation $answer) $false ("not confirmed: '" + $answer + "'") }
$first = New-LocalPassword; $second = New-LocalPassword
Assert-Equal (($first -match '^[A-Za-z0-9]{16}$') -and $first -ne $second) $true 'random 16-character password'
if ($failures -gt 0) { Write-Host "$failures failure(s)"; exit 1 }
Write-Host 'all passed'
