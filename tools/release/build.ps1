# build.ps1 - 在 Windows 上直接打包（不需要 WSL）：用本机 Python 3.10+、uv 和 Docker Desktop 运行 tools/release/build.py，参数原样转发。
#
#   .\tools\release\build.ps1 full 1.0.15 --arch all
#   .\tools\release\build.ps1 patch 1.0.15 --base D:\bundles\abp-full-1.0.14-amd64.tar --arch amd64
#
# 需要：git 克隆出的代码目录、Python 3.10+（py -3 或 python）、uv、Docker Desktop（含 buildx）。
# 脚本未签名时可这样运行：powershell -ExecutionPolicy Bypass -File .\tools\release\build.ps1 ...
# 本文件必须保存为带 BOM 的 UTF-8（含中文提示，Windows PowerShell 5.1 依赖 BOM 识别编码）。

$ErrorActionPreference = 'Stop'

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

function Get-BuildArguments([string[]]$Python, [string]$Root, [string[]]$Forward) {
    # 解释器与参数分开；用户参数是独立的 argv 元素，不拼接 shell 字符串
    return @{
        Exe = $Python[0]
        Arguments = @($Python | Select-Object -Skip 1) + @(($Root.TrimEnd('\', '/') + '\tools\release\build.py')) + @($Forward)
    }
}

function Start-Build([string[]]$Forward) {
    if (@($Forward).Count -lt 2) {
        Write-Host '用法：build.ps1 full <版本> [--arch amd64|arm64|all] [--out 目录]'
        Write-Host '      build.ps1 patch <版本> --base <全量包.tar> [--arch amd64|arm64] [--out 目录]'
        exit 2
    }
    $python = Get-PythonCommand
    if (-not $python) { Write-Host 'build: 需要 Python 3.10 或更高（命令 py -3 或 python）。' -ForegroundColor Red; exit 1 }
    $root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    $call = Get-BuildArguments $python $root $Forward
    Push-Location $root
    try { & $call.Exe @($call.Arguments) } finally { Pop-Location }
    exit $LASTEXITCODE
}

if ($MyInvocation.InvocationName -ne '.') { Start-Build $args }
