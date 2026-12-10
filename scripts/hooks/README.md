安装 Git 钩子
=============

本仓库的 pre-commit 钩子用来防止误提交：
  - 密钥 / Token / 密码 / 邮箱 / 内网 IP / 本机路径
  - 超过 1 MB 的二进制文件
  - Python 语法错误
  - 仅大小写不同的文件名冲突

## 安装（clone 后执行一次）

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-hooks.ps1
```

装完后每次 git commit 都会自动检查。检查不通过会阻止提交。

## 跳过检查（不推荐）

```powershell
git commit --no-verify
```
