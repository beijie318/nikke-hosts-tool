# 安装 Git 钩子到 .git/hooks/
# 用法：powershell -ExecutionPolicy Bypass -File scripts\install-hooks.ps1
$ErrorActionPreference = "Stop"

$repo = Split-Path -Parent $PSScriptRoot
$src  = Join-Path $PSScriptRoot "hooks\pre-commit"
$dst  = Join-Path $repo ".git\hooks\pre-commit"

if (-not (Test-Path (Join-Path $repo ".git"))) {
    Write-Host "错误：没找到 .git 目录，请在仓库根目录下运行" -ForegroundColor Red
    exit 1
}

Write-Host "安装 pre-commit -> $dst"
# 必须无 BOM + LF：Git 在 Windows 上用 sh 执行钩子，BOM 会导致 "bad interpreter"
$content = [IO.File]::ReadAllText($src) -replace "`r`n", "`n"
[IO.File]::WriteAllText($dst, $content, (New-Object Text.UTF8Encoding($false)))

Write-Host "完成。每次 git commit 会自动检查：" -ForegroundColor Green
Write-Host "  - 密钥 / Token / 密码 / 邮箱 / 内网 IP / 本机路径"
Write-Host "  - 超过 1 MB 的二进制文件"
Write-Host "  - Python 语法错误"
Write-Host "  - 仅大小写不同的文件名冲突"
Write-Host ""
Write-Host "临时跳过：git commit --no-verify"