# local.ps1 - Windows 一条命令：从当前代码构建镜像并在本机运行整个平台（Docker Desktop + WSL）。
#
#   .\local.ps1 up      [-InstallDir D:\abp-local] [-Port 8080] [-Distro Ubuntu]
#   .\local.ps1 status | logs <服务> [--tail N] | down | admin-password | reset
#
# up    ：检查环境 -> 构建镜像（取自当前已跟踪的文件，新文件需先 git add） -> 首次安装（HTTP，仅本机访问）或升级（数据保留）
# down  ：停止容器（数据保留，再次 up 即可）
# reset ：删除本地测试的全部数据（容器、卷、安装目录），需要输入 RESET 确认
#
# 前提：Docker Desktop（并在 Settings -> Resources -> WSL integration 里打开一个 WSL 发行版）、Python 3.10+、uv、git。
# 未签名脚本可这样运行：powershell -ExecutionPolicy Bypass -File .\local.ps1 up（或双击/使用 local.cmd）。
# 本文件必须保存为带 BOM 的 UTF-8（含中文提示，Windows PowerShell 5.1 依赖 BOM 识别编码）。

$ErrorActionPreference = 'Stop'

$script:Root = $PSScriptRoot
$script:Project = 'abp-local'
$script:DefaultPort = 8080

function Write-Local([string]$Message) { Write-Host ('local: ' + $Message) }
function Stop-Local([string]$Message) { throw ('LOCAL:' + $Message) }

# ---- 参数 -------------------------------------------------------------------------------------
function Split-LocalArguments([string[]]$Raw) {
    $result = @{ Verb = $null; InstallDir = $null; Port = $script:DefaultPort; Distro = $null; Yes = $false; Rest = @() }
    $rest = New-Object System.Collections.Generic.List[string]
    $list = @($Raw)
    $i = 0
    while ($i -lt $list.Count) {
        $token = [string]$list[$i]
        switch -Regex ($token.ToLowerInvariant()) {
            '^-installdir$' { if ($i + 1 -ge $list.Count) { Stop-Local '-InstallDir 需要一个目录' }; $result.InstallDir = [string]$list[$i + 1]; $i += 2; continue }
            '^-port$' {
                $value = 0
                if ($i + 1 -ge $list.Count -or -not [int]::TryParse([string]$list[$i + 1], [ref]$value) -or $value -lt 1 -or $value -gt 65535) { Stop-Local '-Port 需要 1-65535 的端口号' }
                $result.Port = $value; $i += 2; continue
            }
            '^-distro$' { if ($i + 1 -ge $list.Count) { Stop-Local '-Distro 需要一个发行版名称' }; $result.Distro = [string]$list[$i + 1]; $i += 2; continue }
            '^-yes$' { $result.Yes = $true; $i += 1; continue }
            default { $rest.Add($token); $i += 1; continue }
        }
    }
    if ($rest.Count -gt 0) { $result.Verb = $rest[0]; $result.Rest = @($rest | Select-Object -Skip 1) }
    return $result
}

function Get-DefaultInstallDir([bool]$HasDDrive) {
    if ($HasDDrive) { return 'D:\abp-local' }
    return 'C:\abp-local'
}

# ---- Python / 发行版 --------------------------------------------------------------------------
function Test-PythonCommand([string[]]$Command) {
    try {
        $exe = $Command[0]
        $arguments = @($Command | Select-Object -Skip 1) + @('-c', 'import sys; print(1 if sys.version_info >= (3, 10) else 0)')
        $output = & $exe @arguments 2>$null
        return (("" + $output).Trim() -eq '1')
    } catch { return $false }
}

function Get-PythonCommand {
    foreach ($candidate in @(@('py', '-3'), @('python'), @('python3'))) {
        if (Test-PythonCommand $candidate) { return $candidate }
    }
    return $null
}

function Select-Distro {
    # 指定的发行版必须存在；否则取默认的（不是 docker-desktop*），再否则第一个
    param([string]$Requested, [string[]]$Names, [string]$Default)
    $usable = @($Names | Where-Object { $_ -and $_ -notlike 'docker-desktop*' })
    if ($Requested) {
        if ($usable -contains $Requested) { return $Requested }
        return $null
    }
    if ($Default -and ($usable -contains $Default)) { return $Default }
    if ($usable.Count -gt 0) { return $usable[0] }
    return $null
}

function Get-WslDistros {
    # 返回 @{ Names = @(...); Default = '...' }
    $previous = $null
    try { $previous = [Console]::OutputEncoding; [Console]::OutputEncoding = [System.Text.Encoding]::Unicode } catch { }
    $ErrorActionPreference = 'Continue'
    try { $lines = @(& wsl -l -v 2>&1) } catch { $lines = @() } finally { try { if ($previous) { [Console]::OutputEncoding = $previous } } catch { } }
    $names = New-Object System.Collections.Generic.List[string]
    $default = $null
    foreach ($line in ($lines | Select-Object -Skip 1)) {
        $text = (("" + $line) -replace "`0", '').Trim()
        if (-not $text) { continue }
        $isDefault = $text.StartsWith('*')
        $parts = ($text -replace '^\*', '').Trim() -split '\s+'
        if ($parts.Count -ge 3) {
            $names.Add($parts[0])
            if ($isDefault) { $default = $parts[0] }
        }
    }
    return @{ Names = @($names); Default = $default }
}

function Test-DockerInDistro([string]$Distro) {
    $ErrorActionPreference = 'Continue'
    try { $null = & wsl -d $Distro -u root --exec docker version --format '{{.Server.Version}}' 2>&1; return ($LASTEXITCODE -eq 0) } catch { return $false }
}

function Get-IntegrationMessage([string]$Distro) {
    return ('发行版 ' + $Distro + ' 里还不能使用 docker。请打开 Docker Desktop -> Settings -> Resources -> WSL integration，打开“' + $Distro + '”的开关，点 Apply & restart，然后重新运行本命令。')
}

# ---- 决策 -------------------------------------------------------------------------------------
function Get-InstallAction([bool]$Installed) {
    if ($Installed) { return 'upgrade' }
    return 'install'
}

function Get-AbpArguments {
    # 交给 abp.ps1 的参数（abp.ps1 自己把 Windows 路径转换成 WSL 路径）
    param([string]$Action, [string]$ReleaseDir, [string]$InstallDir, [string]$Distro, [int]$Port)
    $common = @('-Local', '-Distro', $Distro, '-Project', $script:Project, '-InstallDir', $InstallDir)
    if ($Action -eq 'install') {
        return $common + @('install', $ReleaseDir, '--http', '--domain', 'localhost', '--port-http', [string]$Port, '--bind', '127.0.0.1')
    }
    return $common + @('upgrade', $ReleaseDir)
}

function Test-ResetConfirmation([string]$Answer) { return ($Answer -ceq 'RESET') }

function New-LocalPassword {
    $alphabet = 'abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    $bytes = New-Object byte[] 16
    $generator = New-Object System.Security.Cryptography.RNGCryptoServiceProvider
    try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
    return (-join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] }))
}

# ---- 执行 -------------------------------------------------------------------------------------
function Invoke-AbpScript([string[]]$ArgList) {
    $script = Join-Path $script:Root 'infra\deploy\abp.ps1'
    & $script @ArgList
    return $LASTEXITCODE
}

function ConvertTo-WslPathLocal([string]$Distro, [string]$Path) {
    $out = @(& wsl -d $Distro -u root --exec wslpath -a $Path 2>$null)
    if ($LASTEXITCODE -ne 0 -or -not $out) { Stop-Local ('无法转换路径：' + $Path) }
    return ("" + $out[0]).Trim()
}

function Set-AdminPassword([string]$Distro, [string]$InstallDir, [string]$Password) {
    # 密码经临时文件重定向给 abp admin-password --stdin；sh -c 的脚本是常量，路径是独立参数
    $wslHome = ConvertTo-WslPathLocal $Distro $InstallDir
    $temp = Join-Path $InstallDir 'tmp\admin-password.txt'
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $temp) | Out-Null
    [System.IO.File]::WriteAllText($temp, $Password + "`n", (New-Object System.Text.UTF8Encoding($false)))
    try {
        $wslTemp = ConvertTo-WslPathLocal $Distro $temp
        $arguments = @('-d', $Distro, '-u', 'root', '--exec', 'env', ('ABP_HOME=' + $wslHome), ('ABP_PROJECT=' + $script:Project), 'sh', '-c', 'sh "$(readlink -f "$ABP_HOME/current/abp")" admin-password --stdin < "$1"', '_', $wslTemp)
        & wsl @arguments
        if ($LASTEXITCODE -ne 0) { Stop-Local '设置管理员密码失败；可稍后运行 abp.ps1 admin-password 重试。' }
    } finally {
        Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
    }
}

function Assert-Prerequisites([string]$RequestedDistro) {
    $python = Get-PythonCommand
    if (-not $python) { Stop-Local '需要 Python 3.10 或更高（命令 py -3 或 python）：请安装 Python 后重试。' }
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Stop-Local '缺少 uv（用来导出锁定的 Python 依赖）：见 docs/deploy/BUILD.md，例如 pip install uv。' }
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Stop-Local '缺少 docker：请安装并启动 Docker Desktop。' }
    $ErrorActionPreference = 'Continue'
    $null = & docker info 2>&1
    if ($LASTEXITCODE -ne 0) { Stop-Local 'Docker 没有运行：请启动 Docker Desktop，等它显示 Running 后重试。' }
    $null = & docker buildx version 2>&1
    if ($LASTEXITCODE -ne 0) { Stop-Local '缺少 docker buildx：请升级 Docker Desktop。' }
    $ErrorActionPreference = 'Stop'
    $found = Get-WslDistros
    $distro = Select-Distro -Requested $RequestedDistro -Names $found.Names -Default $found.Default
    if (-not $distro) {
        if ($RequestedDistro) { Stop-Local ('没有名为 ' + $RequestedDistro + ' 的 WSL 发行版（wsl -l -v 可以查看）。') }
        Stop-Local '没有可用的 WSL 发行版：请先安装 Ubuntu（wsl --install -d Ubuntu），再在 Docker Desktop 的 WSL integration 里打开它。'
    }
    if (-not (Test-DockerInDistro $distro)) { Stop-Local (Get-IntegrationMessage $distro) }
    return @{ Python = $python; Distro = $distro }
}

function Get-ReleaseDir { return (Join-Path $script:Root '.local\release\local') }

function Invoke-Up($Options) {
    $env = Assert-Prerequisites $Options.Distro
    $hasD = Test-Path -LiteralPath 'D:\'
    $installDir = if ($Options.InstallDir) { $Options.InstallDir.TrimEnd('\') } else { Get-DefaultInstallDir $hasD }
    if (-not $Options.InstallDir -and -not $hasD) { Write-Local ('没有 D 盘，使用 ' + $installDir + '（可用 -InstallDir 指定）') }
    $python = $env.Python
    Write-Local '构建镜像（首次需要较长时间：拉取基础镜像并构建）…'
    $started = Get-Date
    $exe = $python[0]
    $arguments = @($python | Select-Object -Skip 1) + @((Join-Path $script:Root 'tools\release\build_bundle.py'), '--kind', 'local')
    Push-Location $script:Root
    try { & $exe @arguments } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { Stop-Local '构建失败（见上面的输出）。' }
    Write-Local ('构建完成，用时 ' + [int]((Get-Date) - $started).TotalSeconds + ' 秒')
    $release = Get-ReleaseDir
    $installed = Test-Path -LiteralPath (Join-Path $installDir 'config\abp.env')
    $action = Get-InstallAction $installed
    $abp = Get-AbpArguments -Action $action -ReleaseDir $release -InstallDir $installDir -Distro $env.Distro -Port $Options.Port
    $exit = Invoke-AbpScript $abp
    if ($exit -ne 0) { Stop-Local ($action + ' 失败（见上面的输出）。') }
    $url = 'http://localhost:' + $Options.Port
    if ($action -eq 'install') {
        $password = New-LocalPassword
        Set-AdminPassword $env.Distro $installDir $password
        $note = Join-Path $installDir 'local-admin.txt'
        [System.IO.File]::WriteAllText($note, ("账号：admin`r`n密码：" + $password + "`r`n"), (New-Object System.Text.UTF8Encoding($false)))
        Write-Local ('管理员账号：admin  密码：' + $password + '（也保存在 ' + $note + '；以后可用 abp.ps1 admin-password 修改）')
    }
    Write-Local ('已就绪：' + $url)
}

function Invoke-LocalCommand($Options, [string[]]$AbpCommand) {
    $found = Get-WslDistros
    $distro = Select-Distro -Requested $Options.Distro -Names $found.Names -Default $found.Default
    if (-not $distro) { Stop-Local '没有可用的 WSL 发行版。' }
    $installDir = if ($Options.InstallDir) { $Options.InstallDir.TrimEnd('\') } else { Get-DefaultInstallDir (Test-Path -LiteralPath 'D:\') }
    if (-not (Test-Path -LiteralPath (Join-Path $installDir 'config\abp.env'))) { Stop-Local ($installDir + ' 里没有本地安装；先运行 .\local.ps1 up。') }
    $arguments = @('-Local', '-Distro', $distro, '-Project', $script:Project, '-InstallDir', $installDir) + $AbpCommand
    $exit = Invoke-AbpScript $arguments
    if ($exit -ne 0) { exit $exit }
}

function Invoke-Reset($Options) {
    $found = Get-WslDistros
    $distro = Select-Distro -Requested $Options.Distro -Names $found.Names -Default $found.Default
    $installDir = if ($Options.InstallDir) { $Options.InstallDir.TrimEnd('\') } else { Get-DefaultInstallDir (Test-Path -LiteralPath 'D:\') }
    Write-Local ('将删除本地测试的全部数据：项目 ' + $script:Project + ' 的容器和数据卷，以及目录 ' + $installDir)
    $answer = if ($Options.Yes) { 'RESET' } else { Read-Host '输入 RESET 确认' }
    if (-not (Test-ResetConfirmation $answer)) { Stop-Local '未确认，已取消。' }
    if (-not $distro) { Stop-Local '没有可用的 WSL 发行版，无法删除。' }
    if (Test-Path -LiteralPath (Join-Path $installDir 'config\abp.env')) {
        $exit = Invoke-AbpScript (@('-Local', '-Distro', $distro, '-Project', $script:Project, '-InstallDir', $installDir, 'destroy', '--yes'))
        if ($exit -ne 0) { Stop-Local '删除容器和数据卷失败。' }
    }
    if (Test-Path -LiteralPath $installDir) {
        # 目录里有 WSL 符号链接，由 WSL 删除
        $wslDir = ConvertTo-WslPathLocal $distro $installDir
        & wsl -d $distro -u root --exec rm -rf $wslDir
        Remove-Item -LiteralPath $installDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    Write-Local '已删除。'
}

function Show-LocalUsage {
    Write-Host 'local.ps1 - 构建镜像并在本机运行平台'
    Write-Host '  .\local.ps1 up [-InstallDir D:\abp-local] [-Port 8080] [-Distro <WSL 发行版>]'
    Write-Host '  .\local.ps1 status | logs <服务> [--tail N] | down | admin-password | reset'
}

function Start-Local([string[]]$Raw) {
    $options = Split-LocalArguments $Raw
    switch ($options.Verb) {
        'up' { Invoke-Up $options }
        'status' { Invoke-LocalCommand $options @('status') }
        'logs' { Invoke-LocalCommand $options (@('logs') + $options.Rest) }
        'down' { Invoke-LocalCommand $options @('stop') }
        'admin-password' { Invoke-LocalCommand $options @('admin-password') }
        'reset' { Invoke-Reset $options }
        default { Show-LocalUsage }
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    try { Start-Local $args }
    catch {
        $message = $_.Exception.Message
        if ($message.StartsWith('LOCAL:')) { Write-Host ('local: ' + $message.Substring(6)) -ForegroundColor Red; exit 1 }
        if ($message.StartsWith('ABP:')) { Write-Host ('abp: ' + $message.Substring(4)) -ForegroundColor Red; exit 1 }
        throw
    }
}
