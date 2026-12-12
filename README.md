# NIKKE hosts 工具

> 给《NIKKE：胜利女神》国际服找一个**自己网络下最快的 CDN 边缘 IP**，写进 hosts，不用加速器也能连。

[![Platform](https://img.shields.io/badge/platform-Windows-blue)]()
[![Python](https://img.shields.io/badge/python-3.8%2B-yellow)]()
[![License](https://img.shields.io/badge/license-MIT-green)]()

---

## 这个工具解决什么问题

NIKKE 国际服的客户端连的是 `*.nikke-kr.com` 这类固定域名。有些地区直连 DNS 分到的节点很慢，
手动改 hosts 把域名指向更快的边缘 IP 就能显著改善。但**选哪个 IP 有坑**——本工具把踩过的坑都自动化了：

| 只看 ping 会怎样 | 本工具的做法 |
|---|---|
| 选到延迟低但**根本不是游戏服务器**的 IP（证书已属于别的业务） | 校验证书 SAN，不匹配的直接排除 |
| 选到证书**已过期 3 年**的 IP（SAN 能对上，但游戏拒绝登录） | 用系统根证书做完整链校验，过期单独标出 |
| 下载域名按延迟选，结果**下资源只有 27 KB/s** | 下载域名单独测真实吞吐 |
| 测一次就定论，撞上瞬间卡顿误判 | 延迟多次取优、速度两采样取最好 |

## 快速开始

### 下载直接跑（推荐）

去 [Releases](https://github.com/beijie318/nikke-hosts-tool/releases/latest) 下载 `nikke-hosts-tool.exe`，**双击即可**，无需安装 Python。

```
菜单 → 选 7（按默认地址检测）→ 结束时输 y 写入 hosts
```

写入会弹 UAC，点【是】。程序会自动备份原 hosts，用菜单 6 可随时恢复。

> **exe 必须放在可写目录**（桌面、D 盘、U 盘），不要放 `C:\Program Files`——
> 单文件 exe 要在自己旁边解压运行时文件，那个目录需要管理员权限，会启动失败。

### 从源码跑

```powershell
git clone https://github.com/beijie318/nikke-hosts-tool.git
cd nikke-hosts-tool
python ping-tool/nikke_ping_tool.py
```

或双击 `ping-tool\启动.bat`（会自动找 Python：自带 → `py` → `python` → 常见安装路径）。

## 菜单

| 选项 | 做什么 | 耗时 |
|---|---|---|
| 1 | 完整检测：延迟 + 证书 + 下载速度 → 生成推荐清单 | 约 1 分钟 |
| 2 | 快速检测：只测延迟 + 证书 | 约 30 秒 |
| 3 | 只测指定域名（如只关心日服就选 `1,6,7`） | 视选择 |
| 4 | 写入上次生成的推荐配置 | 几秒 |
| 5 | 查看当前 hosts 里的 NIKKE 记录 | 立刻 |
| 6 | 从备份恢复 hosts | 几秒 |
| 7 | 按默认地址检测：hosts 现有记录 + 内置 17 条，不依赖日志 | 约 20–40 秒 |
| 8 | 返回菜单（操作结束时询问） | 立刻 |
| 0 | 退出 | — |

## 检测结果的读法

每个 IP 会同时给三项判断：

```
域名                           IP                   来源      延迟      证书         下载速度
cloud.nikke-kr.com           108.156.144.16       内置   191ms      OK            -
nikke-jp.com                 43.174.12.42         内置    68ms      OK            -
jp-lobby.nikke-kr.com        43.174.250.69       hosts   179ms      OK            -
```

- **延迟**：TCP 443 握手，3 次取最好值
- **证书**：四种状态
  | 状态 | 含义 | 能不能用 |
  |---|---|---|
  | `OK` | 链完整、域名匹配、未过期 | ✅ |
  | `不符` | 证书属于别人（如 `*.cdn.myqcloud.com`） | ❌ |
  | `过期` | SAN 对但已过期，游戏会拒绝登录 | ❌ |
  | `超时` | 没抓到证书，多为链路拥塞 | 重测一次 |
- **速度**：只对下载域名测，2MB 采样两次取最好

## 几个关键结论

这些是实测出来的，不是猜的：

1. **SAN 匹配 ≠ 证书可用。** 一批 `18.65.x` 的 AWS 节点证书有效期是 `2022-07-18 ~ 2023-07-19`，
   早过期了。选它们游戏会在 TLS 握手阶段直接抛
   `UNITYTLS_X509VERIFY_FLAG_NOT_TRUSTED`，表现为**能启动、能选服务器、但登录失败**。
2. **`cloud.nikke-kr.com` 是启动必需的，不能删。** 游戏启动第 4/7 步
   「Catalogue resources path upgrade」要靠它拿资源清单，这条被注释掉就会卡在 4/7
   并弹「系统错误」。**删 hosts 里的其它任何一条都比删这条安全。**
3. **`cloud.nikke-kr.com` 无法测下载速度。** 日志里它只暴露 `latest-6xx.txt` 这类
   版本号文件（几百字节），真正的 `catalog.ndb` 路径游戏没打印。所以这条按
   **延迟 + 证书**选，是唯一可行的依据。
4. **资源本体走的是另一套 CDN，改 hosts 影响不到。** 实测游戏资源全部来自
   `sg-gamenative001-*.file.myqcloud.com`（腾讯云），这个域名由游戏自己解析，
   不在 hosts 里。工具会显示它的实时速度作为参考，但无法优化。
5. **延迟低 ≠ 下载快。** `43.174.12.42` 延迟 60ms 但下载只有 819 KB/s；
   `108.156.144.16` 延迟 170ms 却有 6.7 MB/s。
6. **网关类域名优先选 `43.174.x` 段。** 这批证书正常续期（到 2027 年），`18.x` 那批不再续。
7. **延迟测量要预热。** 首次 TCP 建连含 DNS/路由缓存未命中开销，实测虚高
   50%~100%（`43.174.12.42` 冷启动 128ms、预热后 64ms）。工具会先预热 1 次
   再测 4 次取最优。

## 目录结构

```
nikke-hosts-tool/
├── ping-tool/                主程序（单文件，无第三方依赖）
│   ├── nikke_ping_tool.py    全部逻辑
│   ├── 启动.bat              启动器
│   └── python/               内嵌 Python 运行时（gitignore 排除）
├── tools/                    独立探测脚本，排查问题时用
│   ├── probe_hosts.py        候选收集 + 延迟 + 证书
│   ├── cross_test.py         域名 × IP 交叉矩阵
│   ├── verify_http.py        真实 HTTPS 请求验证
│   ├── speed_test.py         单轮吞吐测试
│   ├── speed_multi.py        多轮交错取中位数
│   ├── apply_hosts.py        按映射表改 hosts
│   └── legacy/               早期的 PowerShell 实现（已废弃，仅留档）
├── assets/
│   ├── app.ico               应用图标（7 个尺寸，16~256）
│   └── icon-source.png       图标源素材
├── scripts/
│   ├── hooks/pre-commit      提交前检查（密钥/大文件/语法）
│   └── install-hooks.ps1     一键安装钩子到 .git/hooks/
├── docs/
│   ├── 使用说明.txt           给普通用户的图文说明
│   ├── CHANGELOG-2026-11.md  排查与变更记录
│   ├── logs/                 各次探测的完整输出
│   ├── results/              机器可读结果（JSON/CSV）
│   └── frames/               原始教程视频的关键帧
├── build.ps1                 一键打包 exe + zip
├── .gitattributes            换行符与可执行位规则
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

> **不进仓库的部分**（`.gitignore` 排除）：
> - `release/` — 发布产物 19 MB，走 GitHub Releases 分发
> - `ping-tool/python/` — 内嵌运行时 21 MB，`build.ps1` 首次构建时自动下载

## 开发者：安装预提交钩子

钩子源码在 `scripts/hooks/pre-commit`，clone 后执行一次即可启用：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-hooks.ps1
```

之后每次 `git commit` 会自动拦截：

- 密钥 / Token / 密码 / 邮箱 / 内网 IP / 本机路径
- 超过 1 MB 的二进制文件
- Python 语法错误
- 仅大小写不同的文件名冲突

临时跳过用 `git commit --no-verify`。

> 钩子本身放在 `.git/hooks/` 不会进版本控制，所以要在仓库里留一份源码（`scripts/hooks/`），
> 这是社区通用做法。`.gitattributes` 已规定钩子用 LF 换行，避免 Windows 检出后
> `#!/usr/bin/env python` 变成 `python\r` 在 Linux 上失效。

## 自行构建

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

会做三件事：

1. `pip install pyinstaller`（若未安装）
2. 用 `--runtime-tmpdir .` 打单文件 exe（解压到自己目录，绕开受限的 `%TEMP%`）
3. 下载官方嵌入式 Python，打包成开箱即用的 zip

## 恢复 / 卸载

### 方式一：用程序（推荐）

菜单 **6 → 从备份恢复**，会列出可用的备份让你选，自动完成覆盖和刷新 DNS。

### 方式二：手动

**第 1 步：删掉 hosts 里对应的行**

用管理员身份打开记事本，编辑：

```
C:\Windows\System32\drivers\etc\hosts
```

把这 17 行（或其中改动过的部分）删掉，或者在行首加 `#` 注释掉：

```
43.174.12.42    nikke-jp.com
43.174.12.42    nikke-kr.com
43.174.12.42    nikke-en.com
...（其余 *.nikke-kr.com 同理）
```

**第 2 步：刷新 DNS 缓存**

```powershell
ipconfig /flushdns
```

这一步不能省——Windows 会缓存解析结果，只改文件不刷新可能仍走旧 IP。

### 备份在哪

程序每次写入前自动备份，位置固定为**程序所在目录下的 `backup\` 文件夹**：

```
<程序所在目录>\backup\hosts-YYYYMMDD-HHMMSS.bak
```

例如 exe 放在 `D:\tools\`，备份就在 `D:\tools\backup\`；用 zip 版解压到 `D:\nikke-hosts\`，
备份就在 `D:\nikke-hosts\backup\`。文件按时间戳命名，越新越靠后。

想手动还原最新的那一份（把 `$dir` 换成你的程序目录）：

```powershell
$dir = "D:\tools"                        # ← 改成你的程序所在目录
$latest = Get-ChildItem "$dir\backup\hosts-*.bak" | Sort-Object LastWriteTime | Select-Object -Last 1
Copy-Item $latest.FullName "C:\Windows\System32\drivers\etc\hosts" -Force    # 需要管理员
ipconfig /flushdns
```

## 注意

- **这是社区工具，与 SHIFT UP 官方无关。** 修改 hosts 绕过区域可用性在官方条款上不成立，
  可能触发风控，请自行判断是否使用。
- 只写入 `*.nikke-kr.com` 相关域名，不碰系统其它配置；操作前自动备份。
- 边缘 IP 会随时间失效，建议一到两周重测一次。

## License

[MIT](LICENSE)
