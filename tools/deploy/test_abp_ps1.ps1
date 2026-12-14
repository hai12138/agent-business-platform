# Logic tests for infra/deploy/abp.ps1 (run with: pwsh -NoProfile -File tools/deploy/test_abp_ps1.ps1).
# `wsl` is replaced by a function; nothing here needs Windows. Windows PowerShell 5.1 specifics (console
# encoding, Process start, icacls, Get-NetTCPConnection, tar.exe) are not exercised.
param([string]$Script = (Join-Path $PSScriptRoot '..\..\infra\deploy\abp.ps1'))
$ErrorActionPreference = 'Stop'
$failures = 0
function Assert-Equal($Actual, $Expected, [string]$Name) {
    $a = ConvertTo-Json -InputObject @($Actual) -Compress
    $e = ConvertTo-Json -InputObject @($Expected) -Compress
    if ($a -ne $e) { $script:failures += 1; Write-Host "FAIL $Name`n  actual:   $a`n  expected: $e" } else { Write-Host "ok   $Name" }
}

# 1. syntax, encoding
$bytes = [System.IO.File]::ReadAllBytes($Script)
Assert-Equal ($bytes[0..2] -join ',') '239,187,191' 'UTF-8 BOM present'
$text = [System.Text.Encoding]::UTF8.GetString($bytes)
Assert-Equal ($text -match "`r`n") $true 'CRLF line endings'
$errors = $null; $tokens = $null
[void][System.Management.Automation.Language.Parser]::ParseFile($Script, [ref]$tokens, [ref]$errors)
Assert-Equal $errors.Count 0 'no parse errors'
$ast = [System.Management.Automation.Language.Parser]::ParseFile($Script, [ref]$tokens, [ref]$errors)
$newer = @('PipelineChainAst', 'TernaryExpressionAst', 'NullConditionalMemberAccessAst', 'NullConditionalIndexExpressionAst')
$pwsh7 = $ast.FindAll({ param($n) ($newer -contains $n.GetType().Name) -or ($n -is [System.Management.Automation.Language.BinaryExpressionAst] -and $n.Operator.ToString() -eq 'QuestionQuestion') }, $true)
Assert-Equal $pwsh7.Count 0 'no PowerShell 7-only syntax'

# 2. load without running main
. $Script

# wsl mock
$global:WslCalls = @()
function wsl {
    $a = @($args)
    $global:WslCalls += , $a
    $global:LASTEXITCODE = 0
    if ($a -contains 'wslpath') {
        $p = $a[-1]
        if ($p -match '^([A-Za-z]):[\\/](.*)$') { return ('/mnt/' + $Matches[1].ToLower() + '/' + ($Matches[2] -replace '\\', '/')) }
        $global:LASTEXITCODE = 1; return ''
    }
    if ($a[0] -eq '-l') { return @('  NAME      STATE           VERSION', '* Ubuntu    Running         2', '  abp       Stopped         2') }
}

# 3. argument splitting
$o = Split-Arguments @('install', 'D:\b.tar', '-InstallDir', 'E:\x', '--http', '--domain', '10.0.0.5', '-Yes', '--yes')
Assert-Equal $o.Command 'install' 'command'
Assert-Equal $o.InstallDir 'E:\x' 'install dir'
Assert-Equal $o.Yes $true '-Yes consumed'
Assert-Equal $o.Rest @('D:\b.tar', '--http', '--domain', '10.0.0.5', '--yes') 'rest keeps abp flags, including --yes'
$o = Split-Arguments @('-RootFs', 'C:\u.tar.gz', 'prepare')
Assert-Equal @($o.Command, $o.RootFs) @('prepare', 'C:\u.tar.gz') 'options before the command'
Assert-Equal (Split-Arguments @()).Command $null 'no command'

# 4. path conversion
Assert-Equal (Convert-AbpArguments -Command 'install' -Arguments @('D:\bundles\abp full.tar', '--tls', 'file', '--cert', 'C:\c\a.pem', '--key', 'C:\c\k.pem', '--domain', 'x.example')) @('/mnt/d/bundles/abp full.tar', '--tls', 'file', '--cert', '/mnt/c/c/a.pem', '--key', '/mnt/c/c/k.pem', '--domain', 'x.example') 'install paths'
Assert-Equal (Convert-AbpArguments -Command 'cert' -Arguments @('C:\a.pem', 'C:\k.pem')) @('/mnt/c/a.pem', '/mnt/c/k.pem') 'cert files'
Assert-Equal (Convert-AbpArguments -Command 'restore' -Arguments @('D:\abp\backups\20261211', '--yes')) @('/mnt/d/abp/backups/20261211', '--yes') 'restore dir'
Assert-Equal (Convert-AbpArguments -Command 'logs' -Arguments @('platform', '--tail', '50')) @('platform', '--tail', '50') 'logs untouched'
Assert-Equal (Convert-AbpArguments -Command 'knowledge' -Arguments @('enable', '--admin', 'admin', '--embedding-model', 'C:\notapath')) @('enable', '--admin', 'admin', '--embedding-model', 'C:\notapath') 'knowledge untouched'

# 5. ports
Assert-Equal (Get-PlannedPorts @()) @(443, 80) 'default ports'
Assert-Equal (Get-PlannedPorts @('--http')) @(80) 'http only'
Assert-Equal (Get-PlannedPorts @('--http', '--port-http', '8080')) @(8080) 'http port'
Assert-Equal (Get-PlannedPorts @('--behind-proxy')) @(8443, 8080) 'behind proxy defaults'
Assert-Equal (Get-PlannedPorts @('--port-https', '9443', '--port-http', '9080')) @(9443, 9080) 'explicit ports'

# 6. exec argv: an argv array for wsl.exe --exec, never a shell string
Assert-Equal (Get-AbpExecArguments '/mnt/d/abp' '/mnt/c/Temp/abp-1/abp' @('install', '/mnt/d/b.tar', '--domain', 'a b; rm -rf /')) @('-d', 'abp', '-u', 'root', '--exec', 'env', 'ABP_HOME=/mnt/d/abp', 'sh', '/mnt/c/Temp/abp-1/abp', 'install', '/mnt/d/b.tar', '--domain', 'a b; rm -rf /') 'exec argv'
Assert-Equal (ConvertTo-CommandLine @('a', 'b c', '', 'x"y', 'C:\dir with space\')) 'a "b c" "" "x\"y" "C:\dir with space\\"' 'command line quoting'

# 7. distro detection
$d = Get-DistroInfo
Assert-Equal @($d.Name, $d.Version) @('abp', '2') 'distro abp found'

# 8. install dir record
$env:ProgramData = Join-Path ([System.IO.Path]::GetTempPath()) ('abp-test-' + [guid]::NewGuid().ToString('N'))
Assert-Equal (Get-InstallDir $null) 'D:\abp' 'default install dir'
Save-InstallDir 'E:\platform'
Assert-Equal (Get-InstallDir $null) 'E:\platform' 'recorded install dir'
Assert-Equal (Get-InstallDir 'F:\other\') 'F:\other' 'explicit install dir wins'

# 9. .wslconfig merge
$token = 'kernelCommandLine = sysctl.vm.max_map_count=262144'
Assert-Equal (Merge-WslConfig -Lines @()) @('[wsl2]', 'memory=16GB', $token) 'empty file'
$mixed = @('[wsl2]', 'processors=4', 'memory=8GB', 'kernelCommandLine = quiet', '', '[experimental]', 'autoMemoryReclaim=gradual')
Assert-Equal (Merge-WslConfig -Lines $mixed) @('[wsl2]', 'processors=4', 'memory=16GB', 'kernelCommandLine = quiet sysctl.vm.max_map_count=262144', '', '[experimental]', 'autoMemoryReclaim=gradual') 'merge keeps other keys and sections'
Assert-Equal (Merge-WslConfig -Lines @('[experimental]', 'x=1')) @('[experimental]', 'x=1', '', '[wsl2]', 'memory=16GB', $token) 'no wsl2 section'
Assert-Equal (Merge-WslConfig -Lines @('[wsl2]', 'processors=2', '', '[experimental]', 'x=1')) @('[wsl2]', 'processors=2', 'memory=16GB', $token, '', '[experimental]', 'x=1') 'wsl2 section without the keys'
$again = Merge-WslConfig -Lines (Merge-WslConfig -Lines $mixed)
Assert-Equal $again (Merge-WslConfig -Lines $mixed) 'merge is idempotent'
Assert-Equal (Merge-WslConfig -Lines @('[wsl2]', 'kernelCommandLine = sysctl.vm.max_map_count=1000')) @('[wsl2]', $token, 'memory=16GB') 'old sysctl value replaced'

# -Distro / -Local / -Project (local one-command mode)
$o = Split-Arguments @('install', 'D:\r\local', '-Local', '-Distro', 'Ubuntu', '-Project', 'abp-local', '-InstallDir', 'D:\abp-local', '--http')
Assert-Equal @($o.Distro, $o.Local, $o.Project, $o.InstallDir) @('Ubuntu', $true, 'abp-local', 'D:\abp-local') 'local options'
Assert-Equal $o.Rest @('D:\r\local', '--http') 'local options are not passed on'
$script:Distro = 'Ubuntu'; $script:Project = 'abp-local'
Assert-Equal (Get-AbpExecArguments '/mnt/d/abp-local' '/mnt/d/abp-local/current/abp' @('status')) @('-d', 'Ubuntu', '-u', 'root', '--exec', 'env', 'ABP_HOME=/mnt/d/abp-local', 'ABP_PROJECT=abp-local', 'sh', '/mnt/d/abp-local/current/abp', 'status') 'project and distro reach the exec argv'
$script:Distro = 'abp'; $script:Project = $null

if ($failures -gt 0) { Write-Host "$failures failure(s)"; exit 1 }
Write-Host 'all passed'
