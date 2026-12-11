# 安装 Git 钩子到 .git/hooks/
# 用法：powershell -ExecutionPolicy Bypass -File scripts\install-hooks.ps1
#
# 作用：把仓库里的 scripts/hooks/pre-commit 装到本机的 .git/hooks/，
#       之后每次 git commit 都会自动执行检查。
#       钩子源码在仓库里（可被 review），装到本地才生效。
$ErrorActionPreference = "Stop"

$repo = Split-Path -Parent $PSScriptRoot
$src  = Join-Path $PSScriptRoot "hooks\pre-commit"
$dst  = Join-Path $repo ".git\hooks\pre-commit"

if (-not (Test-Path (Join-Path $repo ".git"))) {
    Write-Host "错误：没找到 .git 目录，请在仓库根目录下运行" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $src)) {
    Write-Host "错误：找不到 $src" -ForegroundColor Red
    exit 1
}

Write-Host "安装 pre-commit -> $dst"

# 必须无 BOM + LF：
#   - BOM 会让 sh 报 "bad interpreter: /usr/bin/env: No such file"
#   - CRLF 会让 sh 报 "bad interpreter: /usr/bin/env python^M"
$content = [IO.File]::ReadAllText($src) -replace "`r`n", "`n"
if ($content.Length -gt 0 -and $content[0] -eq [char]0xFEFF) {
    $content = $content.Substring(1)
}
[IO.File]::WriteAllText($dst, $content, (New-Object Text.UTF8Encoding($false)))

# Linux/macOS 需要执行位；Windows 上 git 会忽略，但设置了对跨平台协作有好处
if (Get-Command git -ErrorAction SilentlyContinue) {
    Push-Location $repo
    try {
        git update-index --chmod=+x scripts/hooks/pre-commit 2>$null | Out-Null
    } catch { }
    Pop-Location
}

Write-Host "完成。每次 git commit 会自动检查：" -ForegroundColor Green
Write-Host "  - 密钥 / Token / 密码 / 邮箱 / 内网 IP / 本机路径"
Write-Host "  - 超过 1 MB 的二进制文件"
Write-Host "  - Python 语法错误"
Write-Host "  - 仅大小写不同的文件名冲突"
Write-Host ""
Write-Host "临时跳过：git commit --no-verify"
Write-Host ""
Write-Host "验证是否生效：随便改个文件后执行 git commit，应出现 [pre-commit] 提示"