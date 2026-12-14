# abp.ps1 - Windows 10/11 入口：在专用 WSL 发行版 "abp" 里运行同一个 abp（Docker Desktop，WSL2 后端）。
#
#   abp.ps1 prepare -RootFs <Ubuntu WSL rootfs.tar.gz> [-InstallDir D:\abp]
#   abp.ps1 check   [-InstallDir D:\abp] [-Yes]
#   abp.ps1 install <bundle.tar> [-InstallDir D:\abp] [-Yes] [abp install 的全部参数，如 --http --domain 192.168.1.10]
#   abp.ps1 upgrade <bundle.tar> | rollback | status | logs <service> | backup | restore <dir> | cert <cert.pem> <key.pem>
#           | prune | knowledge enable ... | admin-password   （与 Linux 上的 abp 参数相同）
#
# 需要“以管理员身份运行”的 Windows PowerShell 5.1（或 PowerShell 7）。安装包里的脚本没有签名，可这样运行：
#   powershell -ExecutionPolicy Bypass -File .\abp.ps1 <命令> ...
# 本文件必须保存为带 BOM 的 UTF-8（含中文提示，Windows PowerShell 5.1 依赖 BOM 识别编码）。

$ErrorActionPreference = 'Stop'

$script:Distro = 'abp'
$script:DefaultInstallDir = 'D:\abp'
$script:LastExit = 0
$script:Local = $false
$script:Project = $null

# ---- 输出与错误 ----------------------------------------------------------------------------------
function Write-Abp([string]$Message) { Write-Host ("abp: " + $Message) }
function Write-AbpWarn([string]$Message) { Write-Host ("abp: 警告：" + $Message) -ForegroundColor Yellow }
function Stop-Abp([string]$Message) { throw ("ABP:" + $Message) }

# ---- WSL 调用（测试时用同名函数 wsl 替换） ------------------------------------------------------
function Invoke-WslText {
    # 管理类命令（wsl -l、--status）输出 UTF-16
    param([string[]]$WslArgs)
    $ErrorActionPreference = 'Continue'
    $previous = $null
    $output = @()
    try { $previous = [Console]::OutputEncoding; [Console]::OutputEncoding = [System.Text.Encoding]::Unicode } catch { }
    $script:LastExit = 127
    try { $output = & wsl @WslArgs 2>&1; $script:LastExit = $LASTEXITCODE } catch { $script:LastExit = 127; $output = @() } finally {
        try { if ($previous) { [Console]::OutputEncoding = $previous } } catch { }
    }
    return @($output | ForEach-Object { ("" + $_) -replace "`0", '' })
}

function Invoke-WslLinux {
    # 发行版里的命令，捕获输出（UTF-8）
    param([string[]]$WslArgs)
    $ErrorActionPreference = 'Continue'
    $previous = $null
    $output = @()
    $script:LastExit = 127
    try { $previous = [Console]::OutputEncoding; [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
    try { $output = & wsl @WslArgs 2>&1; $script:LastExit = $LASTEXITCODE } catch { $script:LastExit = 127; $output = @() } finally {
        try { if ($previous) { [Console]::OutputEncoding = $previous } } catch { }
    }
    return @($output | ForEach-Object { "" + $_ })
}

function ConvertTo-CommandLine([string[]]$Arguments) {
    # Windows 命令行引用规则（CommandLineToArgvW）；Windows PowerShell 5.1 的 Process 没有 ArgumentList
    $parts = foreach ($argument in @($Arguments)) {
        if ($argument -ne '' -and $argument -notmatch '[\s"]') { $argument; continue }
        $escaped = ($argument -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1'
        '"' + $escaped + '"'
    }
    return ($parts -join ' ')
}

function Invoke-WslConsole {
    # 交互式运行：直接继承控制台（实时输出、可输入确认），返回退出码
    param([string[]]$WslArgs)
    $previous = $null
    try { $previous = [Console]::OutputEncoding; [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
    try {
        $info = New-Object System.Diagnostics.ProcessStartInfo
        $info.FileName = 'wsl.exe'
        $info.Arguments = ConvertTo-CommandLine $WslArgs
        $info.UseShellExecute = $false
        $process = [System.Diagnostics.Process]::Start($info)
        $process.WaitForExit()
        return $process.ExitCode
    } finally {
        try { if ($previous) { [Console]::OutputEncoding = $previous } } catch { }
    }
}

function Invoke-InDistro {
    param([string[]]$Command)
    return Invoke-WslLinux -WslArgs (@('-d', $script:Distro, '-u', 'root', '--exec') + $Command)
}

function Get-DistroInfo {
    # 返回 $null（不存在）或 @{ Name; State; Version }
    $lines = @(Invoke-WslText -WslArgs @('-l', '-v'))
    if ($script:LastExit -ne 0) { return $null }
    foreach ($line in ($lines | Select-Object -Skip 1)) {
        $text = ($line -replace '^\s*\*', '').Trim()
        if (-not $text) { continue }
        $parts = $text -split '\s+'
        if ($parts.Count -ge 3 -and $parts[0] -eq $script:Distro) {
            return @{ Name = $parts[0]; State = $parts[1]; Version = $parts[2] }
        }
    }
    return $null
}

function ConvertTo-WslPath([string]$Path) {
    $full = $Path
    $rooted = ($full -match '^[A-Za-z]:[\\/]') -or $full.StartsWith('\\') -or [System.IO.Path]::IsPathRooted($full)
    if (-not $rooted) { $full = Join-Path (Get-Location).ProviderPath $full }
    $converted = @(Invoke-InDistro -Command @('wslpath', '-a', $full))
    if ($script:LastExit -ne 0 -or -not $converted -or -not ("" + $converted[0]).Trim()) {
        Stop-Abp ("无法把路径转换为 WSL 路径：" + $Path + "（发行版 abp 是否已准备好？）")
    }
    return ("" + $converted[0]).Trim()
}

# ---- 参数处理 ---------------------------------------------------------------------------------
function Split-Arguments([string[]]$Raw) {
    # 只识别 -InstallDir/-RootFs/-Distro/-Local/-Yes/-Help（单横线）；其余原样交给 abp（--yes 等是 abp 自己的参数）
    $result = @{ InstallDir = $null; RootFs = $null; Distro = $null; Project = $null; Local = $false; Yes = $false; Help = $false; Command = $null; Rest = @() }
    $rest = New-Object System.Collections.Generic.List[string]
    $i = 0
    $list = @($Raw)
    while ($i -lt $list.Count) {
        $token = [string]$list[$i]
        switch -CaseSensitive -Regex ($token.ToLowerInvariant()) {
            '^-installdir$' { if ($i + 1 -ge $list.Count) { Stop-Abp '-InstallDir 需要一个目录' }; $result.InstallDir = [string]$list[$i + 1]; $i += 2; continue }
            '^-rootfs$' { if ($i + 1 -ge $list.Count) { Stop-Abp '-RootFs 需要一个文件' }; $result.RootFs = [string]$list[$i + 1]; $i += 2; continue }
            '^-distro$' { if ($i + 1 -ge $list.Count) { Stop-Abp '-Distro 需要一个发行版名称' }; $result.Distro = [string]$list[$i + 1]; $i += 2; continue }
            '^-project$' { if ($i + 1 -ge $list.Count) { Stop-Abp '-Project 需要一个名称' }; $result.Project = [string]$list[$i + 1]; $i += 2; continue }
            '^-local$' { $result.Local = $true; $i += 1; continue }
            '^-yes$' { $result.Yes = $true; $i += 1; continue }
            '^-help$' { $result.Help = $true; $i += 1; continue }
            default { $rest.Add($token); $i += 1; continue }
        }
    }
    if ($rest.Count -gt 0) {
        $result.Command = $rest[0]
        $result.Rest = @($rest | Select-Object -Skip 1)
    }
    return $result
}

function Convert-AbpArguments {
    # 路径类参数（安装包、证书、备份目录）转换为 WSL 路径，其余原样传递
    param([string]$Command, [string[]]$Arguments)
    $converted = New-Object System.Collections.Generic.List[string]
    $positional = 0
    $i = 0
    $list = @($Arguments)
    while ($i -lt $list.Count) {
        $token = [string]$list[$i]
        if ($token -eq '--cert' -or $token -eq '--key') {
            $converted.Add($token)
            if ($i + 1 -lt $list.Count) { $converted.Add((ConvertTo-WslPath ([string]$list[$i + 1]))) }
            $i += 2
            continue
        }
        if ($token.StartsWith('-')) { $converted.Add($token); $i += 1; continue }
        $positional += 1
        $isPath = (($Command -eq 'install' -or $Command -eq 'upgrade' -or $Command -eq 'restore') -and $positional -eq 1) -or ($Command -eq 'cert' -and $positional -le 2)
        if ($isPath) { $converted.Add((ConvertTo-WslPath $token)) } else { $converted.Add($token) }
        $i += 1
    }
    return @($converted)
}

function Get-PlannedPorts([string[]]$Arguments) {
    # 与 abp install 的默认值一致：--http 只用 HTTP 端口(80)；--behind-proxy 默认 8443/8080；否则 443/80
    $list = @($Arguments)
    $plain = $list -contains '--http'
    $behind = $list -contains '--behind-proxy'
    $https = if ($behind) { 8443 } else { 443 }
    $http = if ($behind) { 8080 } else { 80 }
    for ($i = 0; $i -lt $list.Count - 1; $i++) {
        $value = 0
        if ($list[$i] -eq '--port-https' -and [int]::TryParse([string]$list[$i + 1], [ref]$value)) { $https = $value }
        if ($list[$i] -eq '--port-http' -and [int]::TryParse([string]$list[$i + 1], [ref]$value)) { $http = $value }
    }
    if ($plain) { return @($http) }
    return @($https, $http)
}

function Get-AbpExecArguments([string]$WslInstallDir, [string]$AbpScript, [string[]]$Converted) {
    # 不经过 sh -c 拼接：每个参数是 wsl.exe --exec 后的独立 argv 元素
    $environment = @(('ABP_HOME=' + $WslInstallDir))
    if ($script:Project) { $environment += ('ABP_PROJECT=' + $script:Project) }
    return @('-d', $script:Distro, '-u', 'root', '--exec', 'env') + $environment + @('sh', $AbpScript) + @($Converted)
}

# ---- 安装目录记录 -----------------------------------------------------------------------------
function Get-RecordFile {
    $base = $env:ProgramData
    if (-not $base) { $base = [System.IO.Path]::GetTempPath() }
    return (Join-Path $base 'abp\home')
}

function Get-InstallDir([string]$Explicit) {
    if ($Explicit) { return $Explicit.TrimEnd('\') }
    $record = Get-RecordFile
    if (Test-Path -LiteralPath $record) {
        $first = Get-Content -LiteralPath $record -TotalCount 1
        if ($first -and ("" + $first).Trim()) { return ("" + $first).Trim().TrimEnd('\') }
    }
    return $script:DefaultInstallDir
}

function Save-InstallDir([string]$Dir) {
    $record = Get-RecordFile
    $folder = Split-Path -Parent $record
    if (-not (Test-Path -LiteralPath $folder)) { New-Item -ItemType Directory -Force -Path $folder | Out-Null }
    [System.IO.File]::WriteAllText($record, ($Dir + "`r`n"), (New-Object System.Text.UTF8Encoding($false)))
}

# ---- 权限与目录 -------------------------------------------------------------------------------
function Test-Elevated {
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object System.Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Assert-Elevated {
    if (-not $script:Local -and -not (Test-Elevated)) { Stop-Abp '需要管理员权限：请“以管理员身份运行 PowerShell”后重试。' }
}

function Initialize-InstallDir([string]$Dir) {
    $root = [System.IO.Path]::GetPathRoot($Dir)
    if ($root -and -not (Test-Path -LiteralPath $root)) {
        Stop-Abp ("找不到磁盘 " + $root + "；请用 -InstallDir 指定其他安装目录，例如 -InstallDir C:\abp")
    }
    if (-not (Test-Path -LiteralPath $Dir)) { New-Item -ItemType Directory -Force -Path $Dir | Out-Null }
    # 只保留 Administrators、SYSTEM 和当前用户（Docker Desktop 以该用户读取挂载的配置文件）；用 SID，不依赖系统语言
    $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $ErrorActionPreference = 'Continue'
    & icacls $Dir /inheritance:r /grant:r '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' ('*' + $sid + ':(OI)(CI)F') | Out-Null
    if ($LASTEXITCODE -ne 0) { Stop-Abp ("无法设置目录权限：" + $Dir) }
}

# ---- .wslconfig -------------------------------------------------------------------------------
function Merge-WslConfig {
    # 在 [wsl2] 里设置 memory 和 kernelCommandLine（追加 sysctl.vm.max_map_count），保留其他内容
    param([string[]]$Lines, [string]$Memory = '16GB', [string]$MapCount = '262144')
    $token = 'sysctl.vm.max_map_count=' + $MapCount
    $out = New-Object System.Collections.Generic.List[string]
    $section = ''
    $sawSection = $false
    $sawMemory = $false
    $sawKernel = $false
    $insertAt = -1
    foreach ($line in @($Lines)) {
        $text = [string]$line
        if ($text -match '^\s*\[(.+?)\]\s*$') {
            if ($section -eq 'wsl2' -and -not $sawMemory) { $out.Insert($insertAt, ('memory=' + $Memory)); $sawMemory = $true; $insertAt += 1 }
            if ($section -eq 'wsl2' -and -not $sawKernel) { $out.Insert($insertAt, ('kernelCommandLine = ' + $token)); $sawKernel = $true }
            $section = $Matches[1].Trim().ToLowerInvariant()
            if ($section -eq 'wsl2') { $sawSection = $true }
            $out.Add($text)
            if ($section -eq 'wsl2') { $insertAt = $out.Count }
            continue
        }
        if ($section -eq 'wsl2' -and $text -match '^\s*memory\s*=') {
            $out.Add('memory=' + $Memory); $sawMemory = $true; $insertAt = $out.Count; continue
        }
        if ($section -eq 'wsl2' -and $text -match '^\s*kernelCommandLine\s*=\s*(.*)$') {
            $current = $Matches[1].Trim().Trim('"')
            if ($current -notmatch ('(^|\s)sysctl\.vm\.max_map_count=\d+')) { $current = (($current + ' ' + $token).Trim()) }
            else { $current = ($current -replace 'sysctl\.vm\.max_map_count=\d+', $token) }
            $out.Add('kernelCommandLine = ' + $current); $sawKernel = $true; $insertAt = $out.Count; continue
        }
        $out.Add($text)
        if ($section -eq 'wsl2' -and $text.Trim()) { $insertAt = $out.Count }
    }
    if ($sawSection) {
        if (-not $sawMemory) { $out.Insert($insertAt, ('memory=' + $Memory)); $insertAt += 1; $sawMemory = $true }
        if (-not $sawKernel) { $out.Insert($insertAt, ('kernelCommandLine = ' + $token)); $sawKernel = $true }
    } else {
        if ($out.Count -gt 0 -and $out[$out.Count - 1].Trim()) { $out.Add('') }
        $out.Add('[wsl2]'); $out.Add('memory=' + $Memory); $out.Add('kernelCommandLine = ' + $token)
    }
    return @($out)
}

function Update-WslConfig([string]$Path, [string]$Memory = '16GB') {
    $lines = @()
    if (Test-Path -LiteralPath $Path) {
        $lines = @(Get-Content -LiteralPath $Path)
        $backup = $Path + '.bak-' + (Get-Date -Format 'yyyyMMddHHmmss')
        Copy-Item -LiteralPath $Path -Destination $backup
        Write-Abp ("已备份原文件：" + $backup)
    }
    $merged = Merge-WslConfig -Lines $lines -Memory $Memory
    [System.IO.File]::WriteAllLines($Path, [string[]]$merged, (New-Object System.Text.UTF8Encoding($false)))
    Write-Abp ("已写入 " + $Path)
}

function Confirm-Action([string]$Question, [bool]$AssumeYes) {
    if ($AssumeYes) { return $true }
    $answer = Read-Host ($Question + ' [Y/N]')
    return ($answer -match '^(y|yes|是)$')
}

# ---- 检查 -------------------------------------------------------------------------------------
function Test-PortFree([int]$Port) {
    $listening = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    return ($listening.Count -eq 0)
}

function New-CheckResult([string]$Level, [string]$Message) { return @{ Level = $Level; Message = $Message } }

function Invoke-Check {
    param([string]$InstallDir, [string]$BundlePath = $null, [int[]]$Ports = @(443, 80), [bool]$AssumeYes = $false)
    $results = New-Object System.Collections.Generic.List[object]
    $needWslConfig = $false

    if ($script:Local) { $results.Add((New-CheckResult 'OK' '本地测试模式（不需要管理员权限）')) }
    elseif (Test-Elevated) { $results.Add((New-CheckResult 'OK' '管理员权限')) }
    else { $results.Add((New-CheckResult 'FAIL' '需要管理员权限：请“以管理员身份运行 PowerShell”后重试。')) }

    $null = Invoke-WslText -WslArgs @('--status')
    if ($script:LastExit -ne 0) {
        $results.Add((New-CheckResult 'FAIL' 'WSL 不可用：请先启用“适用于 Linux 的 Windows 子系统”和“虚拟机平台”并重启，再安装 WSL 离线安装包（见 docs/deploy/README.md 的 Windows 一节）。'))
    } else {
        $results.Add((New-CheckResult 'OK' 'WSL 可用'))
        $distro = Get-DistroInfo
        if (-not $distro) {
            $results.Add((New-CheckResult 'FAIL' '没有名为 abp 的 WSL 发行版：先执行 abp.ps1 prepare -RootFs <Ubuntu rootfs.tar.gz>。'))
        } elseif ($distro.Version -ne '2') {
            $results.Add((New-CheckResult 'FAIL' ('发行版 abp 是 WSL' + $distro.Version + '，需要 WSL2：wsl --set-version abp 2')))
        } else {
            $results.Add((New-CheckResult 'OK' '发行版 abp（WSL2）'))
            $docker = @(Invoke-InDistro -Command @('docker', 'version', '--format', '{{.Server.Version}}'))
            $compose = $null
            if ($script:LastExit -eq 0) { $compose = @(Invoke-InDistro -Command @('docker', 'compose', 'version')) }
            if ($script:LastExit -ne 0) {
                $results.Add((New-CheckResult 'FAIL' ('发行版 ' + $script:Distro + ' 里不能使用 docker：请启动 Docker Desktop，并在 Settings → Resources → WSL integration 里为 ' + $script:Distro + ' 打开集成。')))
            } else {
                $results.Add((New-CheckResult 'OK' ('Docker ' + (("" + $docker[0]).Trim()) + '，compose 可用')))
                $memory = @(Invoke-InDistro -Command @('docker', 'info', '--format', '{{.MemTotal}}'))
                $bytes = [int64]0
                if ($script:LastExit -eq 0 -and [int64]::TryParse((("" + $memory[0]).Trim()), [ref]$bytes)) {
                    $gib = [math]::Round($bytes / 1GB, 1)
                    if ($bytes -lt 12GB) { $results.Add((New-CheckResult 'FAIL' ('Docker 可用内存 ' + $gib + ' GiB，不足 12 GiB（建议 16 GiB）。'))); $needWslConfig = $true }
                    elseif ($bytes -lt 16GB) { $results.Add((New-CheckResult 'WARN' ('Docker 可用内存 ' + $gib + ' GiB，建议 16 GiB 以上。'))) }
                    else { $results.Add((New-CheckResult 'OK' ('Docker 可用内存 ' + $gib + ' GiB'))) }
                } else {
                    $results.Add((New-CheckResult 'WARN' '读取不到 Docker 可用内存。'))
                }
            }
            $map = @(Invoke-InDistro -Command @('cat', '/proc/sys/vm/max_map_count'))
            $value = [int64]0
            if ($script:LastExit -eq 0 -and [int64]::TryParse((("" + $map[0]).Trim()), [ref]$value)) {
                if ($value -lt 262144) { $results.Add((New-CheckResult 'FAIL' ('vm.max_map_count 是 ' + $value + '，需要 262144 以上（知识库引擎要求）。'))); $needWslConfig = $true }
                else { $results.Add((New-CheckResult 'OK' ('vm.max_map_count = ' + $value))) }
            } else {
                $results.Add((New-CheckResult 'WARN' '读取不到 vm.max_map_count。'))
            }
        }
    }

    foreach ($port in $Ports) {
        if (Test-PortFree $port) { $results.Add((New-CheckResult 'OK' ('端口 ' + $port + ' 空闲'))) }
        else { $results.Add((New-CheckResult 'FAIL' ('端口 ' + $port + ' 已被占用（常见原因：IIS、其他 Web 服务）；停止占用程序，或安装时用 --port-https / --port-http 换端口。'))) }
    }

    $root = [System.IO.Path]::GetPathRoot($InstallDir)
    if ($root -and (Test-Path -LiteralPath $root)) {
        $free = (New-Object System.IO.DriveInfo($root)).AvailableFreeSpace
        $need = 20GB
        if ($BundlePath -and (Test-Path -LiteralPath $BundlePath)) { $need = 3 * (Get-Item -LiteralPath $BundlePath).Length }
        $freeText = [math]::Round($free / 1GB, 1)
        if ($free -lt $need) { $results.Add((New-CheckResult 'FAIL' ('安装目录所在磁盘 ' + $root + ' 剩余 ' + $freeText + ' GiB，不足所需的 ' + [math]::Round($need / 1GB, 1) + ' GiB（安装包的 3 倍）。'))) }
        else { $results.Add((New-CheckResult 'OK' ('磁盘 ' + $root + ' 剩余 ' + $freeText + ' GiB'))) }
    } else {
        $results.Add((New-CheckResult 'FAIL' ('找不到安装目录所在磁盘：' + $InstallDir + '；请用 -InstallDir 指定其他目录。')))
    }
    $systemDrive = $env:SystemDrive
    if ($systemDrive -and (Test-Path -LiteralPath ($systemDrive + '\'))) {
        $cFree = (New-Object System.IO.DriveInfo(($systemDrive + '\'))).AvailableFreeSpace
        if ($cFree -lt 20GB) { $results.Add((New-CheckResult 'WARN' ($systemDrive + ' 剩余 ' + [math]::Round($cFree / 1GB, 1) + ' GiB：Docker Desktop 的磁盘镜像默认在 C:，建议在 Docker Desktop 设置里改到 D:。'))) }
    }

    foreach ($item in $results) {
        $tag = switch ($item.Level) { 'OK' { '[通过]' } 'WARN' { '[警告]' } default { '[失败]' } }
        Write-Host ($tag + ' ' + $item.Message)
    }
    $failed = @($results | Where-Object { $_.Level -eq 'FAIL' }).Count -gt 0

    if ($needWslConfig -and $env:UserProfile) {
        $path = Join-Path $env:UserProfile '.wslconfig'
        if (Confirm-Action ('是否写入 ' + $path + '（memory=16GB，vm.max_map_count=262144；会先备份原文件并保留其他设置）？') $AssumeYes) {
            Update-WslConfig -Path $path
            Write-Abp '请执行 wsl --shutdown，并重启 Docker Desktop，然后重新运行 check。'
        }
    }
    return (-not $failed)
}

# ---- 命令 -------------------------------------------------------------------------------------
function Get-BundleAbp([string]$BundlePath) {
    # 用安装包自带的 abp（与 Linux 步骤相同），先用 Windows 自带 tar.exe 取出
    if (-not (Test-Path -LiteralPath $BundlePath)) { Stop-Abp ("找不到安装包：" + $BundlePath) }
    $temp = Join-Path ([System.IO.Path]::GetTempPath()) ('abp-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $temp | Out-Null
    $ErrorActionPreference = 'Continue'
    & tar.exe -xf $BundlePath -C $temp abp 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $temp 'abp'))) {
        Stop-Abp ("无法从安装包取出 abp：" + $BundlePath)
    }
    return (Join-Path $temp 'abp')
}

function Invoke-Abp {
    param([string]$WslInstallDir, [string]$AbpScript, [string]$Command, [string[]]$Arguments)
    $converted = Convert-AbpArguments -Command $Command -Arguments $Arguments
    $wslArgs = Get-AbpExecArguments -WslInstallDir $WslInstallDir -AbpScript $AbpScript -Converted (@($Command) + $converted)
    return (Invoke-WslConsole -WslArgs $wslArgs)
}

function Invoke-Prepare($Options) {
    Assert-Elevated
    if (-not $Options.RootFs) { Stop-Abp '用法：abp.ps1 prepare -RootFs <Ubuntu WSL rootfs.tar.gz> [-InstallDir D:\abp]' }
    if (-not (Test-Path -LiteralPath $Options.RootFs)) { Stop-Abp ("找不到文件：" + $Options.RootFs) }
    $null = Invoke-WslText -WslArgs @('--status')
    if ($script:LastExit -ne 0) { Stop-Abp 'WSL 不可用：请先启用 Windows 功能并安装 WSL 离线安装包（见 docs/deploy/README.md 的 Windows 一节）。' }
    if (Get-DistroInfo) {
        Stop-Abp ('发行版 abp 已经存在。如确认不再需要它（会删除其中的全部数据），可先执行：wsl --unregister abp；本脚本不会自动删除。')
    }
    $installDir = Get-InstallDir $Options.InstallDir
    Initialize-InstallDir $installDir
    $target = Join-Path $installDir 'wsl'
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    $rootfs = (Resolve-Path -LiteralPath $Options.RootFs).ProviderPath
    Write-Abp ("正在导入发行版 abp 到 " + $target + "（需要几分钟）…")
    $null = Invoke-WslText -WslArgs @('--import', $script:Distro, $target, $rootfs, '--version', '2')
    if ($script:LastExit -ne 0) { Stop-Abp '导入失败：请确认 rootfs 文件完整，且 WSL2 可用。' }
    # /etc/wsl.conf：默认 root；/mnt 自动挂载带 metadata（chmod 才会生效）；不把 Windows PATH 带进来
    $conf = "[user]`ndefault=root`n`n[automount]`noptions=`"metadata,umask=022`"`n`n[interop]`nappendWindowsPath=false`n"
    $temp = Join-Path ([System.IO.Path]::GetTempPath()) ('abp-wsl-' + [guid]::NewGuid().ToString('N') + '.conf')
    [System.IO.File]::WriteAllBytes($temp, [System.Text.Encoding]::ASCII.GetBytes($conf))
    $wslTemp = ConvertTo-WslPath $temp
    $null = @(Invoke-InDistro -Command @('cp', $wslTemp, '/etc/wsl.conf'))
    $copyExit = $script:LastExit
    Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
    if ($copyExit -ne 0) { Stop-Abp '无法写入 /etc/wsl.conf。' }
    $null = Invoke-WslText -WslArgs @('--terminate', $script:Distro)
    Write-Abp '发行版 abp 已准备好。下一步：'
    Write-Host '  1. 打开 Docker Desktop → Settings → Resources → WSL integration，打开 abp 的开关，点 Apply & restart；'
    Write-Host '  2. 运行 abp.ps1 check 确认环境；'
    if ($Options.InstallDir) { Write-Host ('  3. 安装时请带上同样的 -InstallDir ' + $installDir) }
}

function Invoke-CheckCommand($Options) {
    $installDir = Get-InstallDir $Options.InstallDir
    $ok = Invoke-Check -InstallDir $installDir -Ports (Get-PlannedPorts @()) -AssumeYes $Options.Yes
    if (-not $ok) { Stop-Abp '检查未通过，请按上面的提示处理后重试。' }
    Write-Abp '检查通过。'
}

function Invoke-InstallOrUpgrade($Options) {
    Assert-Elevated
    $command = $Options.Command
    if ($Options.Rest.Count -lt 1) { Stop-Abp ('用法：abp.ps1 ' + $command + ' <安装包.tar> [参数]') }
    $bundle = [string]$Options.Rest[0]
    $installDir = Get-InstallDir $Options.InstallDir
    $ports = @()
    if ($command -eq 'install') { $ports = Get-PlannedPorts $Options.Rest }
    $bundleFile = if (Test-Path -LiteralPath $bundle) { (Resolve-Path -LiteralPath $bundle).ProviderPath } else { $bundle }
    $ok = Invoke-Check -InstallDir $installDir -BundlePath $bundleFile -Ports $ports -AssumeYes $Options.Yes
    if (-not $ok) { Stop-Abp '检查未通过，已停止；请按上面的提示处理后重试。' }
    if ($command -eq 'upgrade' -and -not (Test-Path -LiteralPath (Join-Path $installDir 'config\abp.env'))) {
        Stop-Abp ($installDir + ' 里没有已安装的平台；首次安装请用 install（或用 -InstallDir 指定安装目录）。')
    }
    Initialize-InstallDir $installDir
    $localRelease = Test-Path -LiteralPath $bundleFile -PathType Container
    # 本地发布目录（build_bundle.py --kind local）里已有 abp，不需要从 tar 里取
    $abpScript = if ($localRelease) { Join-Path $bundleFile 'abp' } else { Get-BundleAbp $bundleFile }
    try {
        $wslHome = ConvertTo-WslPath $installDir
        $wslScript = ConvertTo-WslPath $abpScript
        $exit = Invoke-Abp -WslInstallDir $wslHome -AbpScript $wslScript -Command $command -Arguments $Options.Rest
    } finally {
        if (-not $localRelease) { Remove-Item -LiteralPath (Split-Path -Parent $abpScript) -Recurse -Force -ErrorAction SilentlyContinue }
    }
    if ($exit -ne 0) { exit $exit }
    if ($command -eq 'install' -and -not $script:Local) {
        Save-InstallDir $installDir
        Write-Abp ('安装目录已记录：' + (Get-RecordFile))
        Write-Abp ('之后的命令：' + $installDir + '\current\abp.ps1 <命令>（或使用安装包里的 abp.ps1）')
    }
}

function Invoke-Operate($Options) {
    Assert-Elevated
    $installDir = Get-InstallDir $Options.InstallDir
    if (-not (Get-DistroInfo)) { Stop-Abp ('没有名为 ' + $script:Distro + ' 的 WSL 发行版：先执行 abp.ps1 prepare（或用 -Distro 指定已有的发行版）。') }
    $wslHome = ConvertTo-WslPath $installDir
    $resolved = @(Invoke-InDistro -Command @('readlink', '-f', ($wslHome + '/current/abp')))
    $abpScript = ("" + $resolved[0]).Trim()
    if ($script:LastExit -ne 0 -or -not $abpScript -or $abpScript -notlike '*/abp') {
        Stop-Abp ($installDir + ' 里没有已安装的平台（找不到 current\abp）；请先安装，或用 -InstallDir 指定安装目录。')
    }
    $exit = Invoke-Abp -WslInstallDir $wslHome -AbpScript $abpScript -Command $Options.Command -Arguments $Options.Rest
    if ($exit -ne 0) { exit $exit }
}

function Show-Usage {
    Write-Host 'abp.ps1 - Windows 10/11 入口（在 WSL 发行版 abp 里运行 abp）'
    Write-Host '  abp.ps1 prepare -RootFs <rootfs.tar.gz> [-InstallDir D:\abp]'
    Write-Host '  abp.ps1 check [-InstallDir D:\abp] [-Yes]'
    Write-Host '  abp.ps1 install <安装包.tar> [-InstallDir D:\abp] [-Yes] [--http ... 等 abp 参数]'
    Write-Host '  abp.ps1 upgrade <安装包.tar> | rollback | status | logs <服务> | backup | restore <目录> | cert <证书> <私钥> | prune | knowledge | admin-password'
}

function Start-Abp([string[]]$Raw) {
    $options = Split-Arguments $Raw
    if ($options.Distro) { $script:Distro = $options.Distro }
    if ($options.Local) { $script:Local = $true }
    if ($options.Project) { $script:Project = $options.Project }
    if ($options.Help -or -not $options.Command) { Show-Usage; return }
    switch ($options.Command) {
        'prepare' { Invoke-Prepare $options }
        'check' { Invoke-CheckCommand $options }
        'install' { Invoke-InstallOrUpgrade $options }
        'upgrade' { Invoke-InstallOrUpgrade $options }
        default { Invoke-Operate $options }
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    try { Start-Abp $args }
    catch {
        $message = $_.Exception.Message
        if ($message.StartsWith('ABP:')) { Write-Host ('abp: ' + $message.Substring(4)) -ForegroundColor Red; exit 1 }
        throw
    }
}
