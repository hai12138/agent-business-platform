# build.ps1 - 在 Windows 上打包：调用 WSL（Ubuntu）里克隆的仓库中的 tools/release/build.sh，参数原样转发。
#
#   .\build.ps1 full 1.0.15 --arch all
#   .\build.ps1 patch 1.0.15 --base ~/bases/abp-full-1.0.14-amd64.tar --arch amd64
#   .\build.ps1 -Distro Ubuntu-22.04 -RepoPath /home/me/agent-business-platform full 1.0.15
#
# 仓库必须克隆在 WSL 的 Linux 文件系统里（如 ~/agent-business-platform），不要放在 /mnt/c、/mnt/d 下。
# build.sh 的参数（--base、--out 等）里的路径是 WSL 路径。脚本未签名时可这样运行：
#   powershell -ExecutionPolicy Bypass -File .\build.ps1 ...
# 本文件必须保存为带 BOM 的 UTF-8（含中文提示，Windows PowerShell 5.1 依赖 BOM 识别编码）。

$ErrorActionPreference = 'Stop'

function Write-Build([string]$Message) { Write-Host ("build: " + $Message) }

function ConvertTo-CommandLine([string[]]$Arguments) {
    $parts = foreach ($argument in @($Arguments)) {
        if ($argument -ne '' -and $argument -notmatch '[\s"]') { $argument; continue }
        $escaped = ($argument -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1'
        '"' + $escaped + '"'
    }
    return ($parts -join ' ')
}

function Split-BuildArguments([string[]]$Raw) {
    # 只识别 -Distro / -RepoPath；其余（build.sh 的参数）原样转发
    $result = @{ Distro = 'Ubuntu'; RepoPath = '~/agent-business-platform'; Forward = @() }
    $forward = New-Object System.Collections.Generic.List[string]
    $list = @($Raw)
    $i = 0
    while ($i -lt $list.Count) {
        $token = [string]$list[$i]
        if ($token -ieq '-Distro' -and $i + 1 -lt $list.Count) { $result.Distro = [string]$list[$i + 1]; $i += 2; continue }
        if ($token -ieq '-RepoPath' -and $i + 1 -lt $list.Count) { $result.RepoPath = [string]$list[$i + 1]; $i += 2; continue }
        $forward.Add($token)
        $i += 1
    }
    $result.Forward = @($forward)
    return $result
}

function Get-BuildExecArguments([string]$Distro, [string]$RepoPath, [string[]]$Forward) {
    # wsl.exe --cd 支持 ~；用户参数是独立的 argv 元素，不拼接 shell 字符串
    return @('-d', $Distro, '--cd', $RepoPath, '--exec', 'sh', 'tools/release/build.sh') + @($Forward)
}

function Invoke-WslConsole {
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

function Invoke-WslCapture {
    param([string[]]$WslArgs)
    $ErrorActionPreference = 'Continue'
    $output = @(& wsl @WslArgs 2>&1)
    return @($output | ForEach-Object { ("" + $_) -replace "`0", '' })
}

function Get-OutputHint([string]$Distro, [string[]]$Forward) {
    # 输出目录（--out，默认 <仓库>/.local/release/<版本>）对应的 Windows 路径
    $out = $null
    for ($i = 0; $i -lt $Forward.Count - 1; $i++) { if ($Forward[$i] -eq '--out') { $out = $Forward[$i + 1] } }
    if (-not $out -and $Forward.Count -ge 2) { $out = '.local/release/' + $Forward[1] }
    return $out
}

function Start-Build([string[]]$Raw) {
    $options = Split-BuildArguments $Raw
    if ($options.Forward.Count -lt 2) {
        Write-Host '用法：build.ps1 [-Distro Ubuntu] [-RepoPath ~/agent-business-platform] full <版本> [--arch amd64|arm64|all] [--out 目录]'
        Write-Host '      build.ps1 ... patch <版本> --base <全量包.tar> [--arch amd64|arm64] [--out 目录]'
        exit 2
    }
    $exit = Invoke-WslConsole -WslArgs (Get-BuildExecArguments $options.Distro $options.RepoPath $options.Forward)
    if ($exit -ne 0) { Write-Host ('build: 构建失败（退出码 ' + $exit + '）。常见原因见 docs/deploy/BUILD.md 的“常见错误”。') -ForegroundColor Red; exit $exit }
    $out = Get-OutputHint $options.Distro $options.Forward
    if ($out) {
        $absolute = Invoke-WslCapture -WslArgs @('-d', $options.Distro, '--cd', $options.RepoPath, '--exec', 'wslpath', '-w', $out)
        if ($absolute.Count -gt 0 -and ("" + $absolute[0]).Trim()) { Write-Build ('输出目录（Windows 路径）：' + ("" + $absolute[0]).Trim()) }
    }
}

if ($MyInvocation.InvocationName -ne '.') { Start-Build $args }
