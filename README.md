# NIKKE hosts 工具

> 给《NIKKE：胜利女神》国际服找一个**自己网络下最快的 CDN 边缘 IP**，写进 hosts，不用加速器也能连。
> 支持 IPv4 / IPv6 双栈：有 AAAA 就一起测，没有也能手填 IPv6 候选。

[![Platform](https://img.shields.io/badge/platform-Windows-blue)]()
[![Python](https://img.shields.io/badge/python-3.8%2B-yellow)]()
[![IPv6](https://img.shields.io/badge/IPv6-supported-blueviolet)]()
[![build](https://github.com/irisuare/nikke-hosts-tool/actions/workflows/build.yml/badge.svg)](https://github.com/irisuare/nikke-hosts-tool/actions/workflows/build.yml)
[![License](https://img.shields.io/badge/license-MIT-green)]()

---

## 文档

- [使用说明](docs/使用说明.txt)：普通用户操作步骤
- [变更记录](docs/CHANGELOG.md)：0.3.0 ~ 0.6.1 功能变化
- [文档索引](docs/README.md)：全部文档与历史归档
- 当前发布：[0.6.1](https://github.com/irisuare/nikke-hosts-tool/releases/tag/0.6.1)

## 这个工具解决什么问题

NIKKE 国际服的客户端连的是 `*.nikke-kr.com` 这类固定域名。有些地区直连 DNS 分到的节点很慢，
手动改 hosts 把域名指向更快的边缘 IP 就能显著改善。但**选哪个 IP 有坑**——本工具把踩过的坑都自动化了：

| 只看 ping 会怎样 | 本工具的做法 |
|---|---|
| 选到延迟低但**根本不是游戏服务器**的 IP（证书已属于别的业务） | 校验证书 SAN，不匹配的直接排除 |
| 选到证书**已过期 3 年**的 IP（SAN 能对上，但游戏拒绝登录） | 用系统根证书做完整链校验，过期单独标出 |
| 下载域名按延迟选，结果**下资源只有 27 KB/s** | 下载域名单独测真实吞吐 |
| 测一次就定论，撞上瞬间卡顿误判 | 延迟多次取优；下载测速分单线程 / 4 线程，分别排名 |
| 只测 IPv4，漏掉更快的 IPv6 边缘 | A / AAAA 一起测，按实测结果选一种写入（也可强制双栈） |

## 快速开始

### 下载直接跑（推荐）

去 [Releases](https://github.com/irisuare/nikke-hosts-tool/releases/latest) 下载 `nikke-hosts-tool.exe`，**双击即可**，无需安装 Python。

```
菜单 → 选 7（按默认地址检测）→ 结束时输 y 写入 hosts
```

写入会弹 UAC，点【是】。程序会自动备份原 hosts，用菜单 6 可随时恢复。

> **exe 必须放在可写目录**（桌面、D 盘、U 盘），不要放 `C:\Program Files`——
> 单文件 exe 要在自己旁边解压运行时文件，那个目录需要管理员权限，会启动失败。

### 从源码跑

```powershell
git clone https://github.com/irisuare/nikke-hosts-tool.git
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
| 9 | IP 版本 / IPv6 设置：自动 / 仅 IPv4 / 仅 IPv6 / 双栈，添加 IPv6 候选，测内置 IPv6/IPv4 DNS，设置测速路径（可选） | 立刻 |
| 10 | 资源包 CDN 诊断（只读）：测当前补包分片 + 7 个当前 catalog + 最多 10 个日志资源域名的多个 A 记录，不写 hosts | 约 20~60 秒 |
| 0 | 退出 | — |

## 检测结果的读法

每个 IP 会同时给三项判断，前面会标 `v4` 或 `v6`：

```
域名                           IP                   来源      延迟      证书         下载速度
cloud.nikke-kr.com           v4 108.156.144.16     内置   191ms      OK            -
nikke-jp.com                 v4 43.174.12.42       内置    68ms      OK            -
jp-lobby.nikke-kr.com        v4 43.174.250.69      hosts   179ms      OK            -
```

- **延迟**：TCP 443 握手，预热 1 次后测 4 次取最好值（IPv4 / IPv6 用同一套标准）
- **证书**：四种状态
  | 状态 | 含义 | 能不能用 |
  |---|---|---|
  | `OK` | 链完整、域名匹配、未过期 | ✅ |
  | `不符` | 证书属于别人（如 `*.cdn.myqcloud.com`） | ❌ |
  | `过期` | SAN 对但已过期，游戏会拒绝登录 | ❌ |
  | `超时` | 没抓到证书，多为链路拥塞 | 重测一次 |
- **速度**：只对下载域名测，2MB 采样两次取最好

## IPv6 / 双栈

### 现状：DNS 没有 AAAA，但 CloudFront / EdgeOne 有 IPv6 边缘

2026-12-13 用系统 DNS、`223.5.5.5`、`1.1.1.1`、`8.8.8.8` 和 AliDNS 的 IPv6 DNS
分别查过，17 个游戏域名在 DNS 里**都没有 AAAA**（部分公共 DNS 还会返回 `127.0.0.1` / `0.0.0.1`）。
但 `cloud.nikke-kr.com` 走 CloudFront，其余大部分走腾讯 EdgeOne；这两家都有 IPv6 边缘，
用 SNI 可以直接连上游戏域名，证书是 `*.nikke-kr.com`。UsbEAm 测到的就是这类地址。

工具现在会对**每个域名**做动态 IPv6 匹配：

- `cloud.nikke-kr.com`：查 CloudFront 探针域名的 AAAA
- 其它域名：查 EdgeOne 探针域名的 AAAA
- 每条地址都用**目标域名**做严格 TLS 校验（链 + 域名 + 有效期），通过的才进入候选
- 每个域名取最快 4 条；结果缓存 5 分钟；失败时用内置地址兜底

实测能匹配到的域名：

| 域名 | IPv6 来源 | 结果 |
|---|---|---|
| `cloud.nikke-kr.com` | CloudFront | ✅ 有 |
| `cos-dev.nikke-kr.com` | EdgeOne | ✅ `240d:c010:15c:1::158` |
| `us-lobby` / `us-match` | EdgeOne | ✅ `240d:c010:15c:1::158` |
| `jp` / `kr` / `global` / `sea` / `hmt` 的 `-lobby` / `-match` | EdgeOne | ✅ `240d:c010:81:2:2c00::*` |
| `nikke-jp.com` / `nikke-kr.com` / `nikke-en.com` | EdgeOne | ❌ 暂无证书匹配的 IPv6 地址 |

主域名目前只能继续走 IPv4；如果以后找到可用的 IPv6 地址，菜单 9 → 2 手填即可。

### IPv6 候选的来源

1. **动态 CloudFront / EdgeOne IPv6 匹配**：每次检测都查当前边缘地址，逐个用目标证书
   验证后取最快几条。CloudFront 还会用 AWS 域名的 A 记录补充 IPv4 候选；动态失败时用内置兜底。
2. **系统 DNS + 全部内置公共 DNS + 腾讯 DoH**：系统解析先跑，再把内置的 IPv4 / IPv6 DNS
   和 `https://doh.pub/dns-query` 全部并行查一遍，合并 A / AAAA；本地 DNS 返回
   `127.0.0.1` / `0.0.0.1` 时也能拿到真实边缘。
3. **hosts 里已有的 IPv6 行**：菜单 1 / 2 / 3 会把它当候选重新测，不用担心手写的地址被忽略。
4. **`ping-tool/ipv6-seeds.txt`**：菜单 9 → 2 添加，或手动编辑。格式：

```
# 每行一条，域名在前在后都行
240e:xxxx:xxxx::1   nikke-jp.com
nikke-kr.com        240e:xxxx:xxxx::1
```

只接受**全局单播**地址。`fe80::` 链路本地（hosts 里无法可靠指定 zone ID）、`fc00::` 内网、
`::1` 回环都会被拒绝；文档保留段（如 `2001:db8::`）也不会当成真地址。

### 动态 IPv6 匹配（覆盖所有域名）

**CloudFront 探针**（只用于 `cloud.nikke-kr.com`）：

```
d1.awsstatic.com
aws.amazon.com
docs.aws.amazon.com
```

**EdgeOne 探针**（用于其余域名）：

```
www.qq.com
edgeone.ai
www.tencent.com
cloud.tencent.com
dnspod.cn
```

EdgeOne 的 AAAA 必须用**境外/公共 DNS** 查询（程序用内置的 Cloudflare/Google/Quad9
IPv6 DNS）。本地 DNS 会返回 `240e:` 段的国内节点，那些节点对游戏证书不匹配。

每条探针地址都要通过目标域名的严格 TLS 校验，再按 TCP 443 延迟取最快 4 条；
结果缓存 5 分钟。动态发现失败时退回内置地址：

- `cloud.nikke-kr.com`：10 条 CloudFront 地址
- `cos-dev` / `us-lobby` / `us-match`：EdgeOne `240d:c010:15c:1::158`
- 其它 `-lobby` / `-match`：EdgeOne `240d:c010:81:2:2c00::3c` / `::59`

菜单 9 → 3 可以查看所有内置和手填候选。内置地址同样会漂移，长期使用请以每次
检测的动态结果为准。

> 用 zip / exe 运行时，`config.json` 和 `ipv6-seeds.txt` 就在程序所在目录，
> 与 `apply-log.txt`、`hosts-recommended.txt` 同级；源码运行时在 `ping-tool/` 下。

### 内置公共 DNS（IPv4 + IPv6 并行聚合）

程序内置了二十多台公共 DNS，走 UDP 53：

- **国内**：AliDNS、DNSPod / 腾讯、114DNS、百度、CNNIC、Quad101
- **海外**：Google、Cloudflare、Quad9、OpenDNS、AdGuard、ControlD、
  DNS.SB、NextDNS、UncensoredDNS
- **DoH**：腾讯云 DNSPod `https://doh.pub/dns-query`

AWS 没有公开递归 DNS（Route 53 Resolver 的 `169.254.169.253` 只在 VPC 内），
腾讯云 COS 本身也不是 DNS，所以没有硬加这两个“DNS 服务器”；AWS CloudFront 的 A
记录改为作为 cloud 的额外 IPv4 候选来源。

每次解析都会把这些服务器**全部并行查一遍**（IPv6 DNS 需要本机有 IPv6 出口），
把不同 DNS 视角下的 A / AAAA 合并去重，而不是只问系统 DNS。失败的服务器本进程内
自动跳过，结果按域名缓存。

为了避免候选太多导致延迟/证书检测太慢，每个地址族只取前 20 个候选
（系统解析和国内 DNS 的结果在前）。这不影响「所有 DNS 都参与查询」。

菜单 9 → 4 / 6 可以分别测试内置 IPv6 / IPv4 DNS 的连通性。DNS 返回的地址仍要过
延迟 + 证书校验，所以就算 DNS 被投毒，也不会直接把错误节点写进 hosts。

重要：内置 DNS 本身**不会凭空生成游戏域名的 AAAA**。`cloud.nikke-kr.com` 的 IPv6
来自 CloudFront 动态发现，其它 `*.nikke-kr.com` 的 IPv6 来自 EdgeOne 动态发现或内置地址；
主域名 `nikke-jp/kr/en` 仍然没有 AAAA，只能等 CDN 开通或手填。

### 检测速度优化

候选变多后，程序不会把每一条都完整测一遍：

- 0.8 秒 TCP 预检（12 路并发），死地址直接跳过
- 每个地址族只对预检最快的 8 条做证书校验（8 路并发，TLS 超时 3 秒）
- 完整 5 次延迟只测证书通过的前 6 条，其余用预检值
- 下载测速先 256KB 粗测（每个地址族前 5 条），再对总榜前 8 条 + 每个地址族各 1 条 + 已知种子做：
  - **单线程** 2MB×2，代表普通 HTTP 下载
  - **4 线程** 每线程 512KB Range，代表启动器/下载器并发拉取
  - 两者分开排名；最终按多线程聚合吞吐选，单线程作次关键字
- 延迟 / 证书按 IP、域名缓存，多个域名共用同一批边缘时不重复测
- DNS 和 IPv6 动态发现按 4 路并发预取

> 测速地址优先用**实际补包分片**：从本地 `core\chunk\ranges\*.pak_*` 提取当前 hash，
> 按当前 154.8.b19 的 `/chunk/<hash>.pak` 规则拼出地址（实测 1.07GB，支持 Range），
> 验证通过后用它给 cloud 候选排速度——这样测的就是 29.8GB 补包的真实通道。
> 分片拿不到时，才依次回退到当前 `catalog.ndb` / EpinelPS 的 `StaticData.pack`；
> 最后才是 153 历史路径（只显示、不参与排序）。
> GitHub 配置按 `gh-proxy.com` → `xsadwsd.kdns.fr` → `github.ednovas.xyz` →
> `tvv.tw` → `ghproxy.imciel.com` → `fastgit.cc` → `raw.githubusercontent.com`
> 的顺序尝试，前一个失败自动换下一个。菜单 9 → 5 也可以手动填当前路径。

所以地址虽然多了，检测时间不会线性膨胀。

### 资源包 CDN 诊断（菜单 10）

现在优先测**当前实际补包分片**，不再只测旧的 `sg-gamenative` 样本：

1. 当前补包分片 `cloud.nikke-kr.com/.../chunk/<hash>.pak`（约 1.07GB）
2. 当前 7 个 `catalog.ndb`（core / dp / en / ja / saus / ko / fd）
3. 最多 **10 个** `Player.log` 里的 `sg-gamenative*.file.myqcloud.com` 资源域名

每个目标对同一域名的多个 A 记录做 512KB 抽样下载，比较：

- 系统 DNS 当前给的 IP
- hosts 里已经写死的 IP
- 其它 DNS 发现的 IP

只有某个 IP 比当前快 20% 以上才提示“可以手动写 hosts 试试”，工具**不会自动写**。
这是抽样诊断，不代表 28GB 全程；腾讯云调度通常已经选就近节点，换 IP 收益不稳定。

### 写入模式（菜单 9 → 1）

| 模式 | 行为 |
|---|---|
| **自动**（默认） | 每个域名同时测 A / AAAA，选实测延迟最低（下载域名则吞吐最高）的**一个**地址 |
| 仅 IPv4 | 只写 A 行 |
| 仅 IPv6 | 只写 AAAA 行；没有可用 IPv6 的域名跳过 |
| 双栈 | 同时写 A + AAAA 两行 |

> **为什么默认不双写**：Windows 在 A 和 AAAA 同时存在时通常优先走 IPv6（RFC 6724），
> 即使实测 IPv4 更快。自动模式只写实际测赢的那一个族；想留两行兜底才用双栈。

> 选「仅 IPv4 / 仅 IPv6」时，如果某个域名在该族里一个可用地址都没有（比如现在所有域名
> 都没有 AAAA），这个域名会**保持原样**，汇总里标「当前模式跳过」，不会为了强制单栈
> 把唯一可用的记录删掉。

### 写入时会清理旧记录

对清单里的每个域名，程序会删掉地址不在新清单中的行，**包括另一地址族的旧行**。
否则旧 AAAA 会继续排在新写的 IPv4 前面，hosts 看起来改了、实际却走了旧节点。
映射里没有的域名一律不碰，写入前仍然自动备份，菜单 6 可恢复。

### 验证

```powershell
Resolve-DnsName nikke-jp.com -Type AAAA
# 或看某个域名现在解析出什么
python -c "import socket;print(socket.getaddrinfo('nikke-jp.com',443,socket.AF_UNSPEC))"
```

Windows 的 hosts 文件支持 IPv6 字面量（系统默认模板里就有一行 `::1 localhost`），
但只对全局地址可靠；链路本地地址在 hosts 里无法可靠指定 zone ID（不同 Windows 版本
行为不一致），所以本工具直接拒绝。

## 几个关键结论

这些是实测出来的，不是猜的：

1. **SAN 匹配 ≠ 证书可用。** 一批 `18.65.x` 的 AWS 节点证书有效期是 `2022-07-18 ~ 2023-07-19`，
   早过期了。选它们游戏会在 TLS 握手阶段直接抛
   `UNITYTLS_X509VERIFY_FLAG_NOT_TRUSTED`，表现为**能启动、能选服务器、但登录失败**。
2. **`cloud.nikke-kr.com` 是启动必需的，不能删。** 游戏启动第 4/7 步
   「Catalogue resources path upgrade」要靠它拿资源清单，这条被注释掉就会卡在 4/7
   并弹「系统错误」。**删 hosts 里的其它任何一条都比删这条安全。**
3. **`cloud.nikke-kr.com` 的路径可以自动找。** 游戏日志通常只暴露 `latest-6xx.txt`
   这类版本号文件；工具会按「缓存 → 日志 → 内置历史 catalog 路径」自动找，
   验证通过后测吞吐，**不需要输入地址**。内置路径随游戏更新失效时，自动退回按
   **延迟 + 证书**选。
4. **资源本体走的是另一套 CDN，改 hosts 影响不到。** 实测游戏资源全部来自
   `sg-gamenative001-*.file.myqcloud.com`（腾讯云），这个域名由游戏自己解析，
   不在 hosts 里。工具会显示它的实时速度作为参考，但无法优化。
5. **延迟低 ≠ 下载快。** `43.174.12.42` 延迟 60ms 但下载只有 819 KB/s；
   `108.156.144.16` 延迟 170ms 却有 6.7 MB/s。
6. **网关类域名优先选 `43.174.x` 段。** 这批证书正常续期（到 2027 年），`18.x` 那批不再续。
7. **延迟测量要预热。** 首次 TCP 建连含 DNS/路由缓存未命中开销，实测虚高
   50%~100%（`43.174.12.42` 冷启动 128ms、预热后 64ms）。工具会先预热 1 次
   再测 4 次取最优。
8. **DNS 没有 AAAA ≠ 没有 IPv6 节点。** 游戏域名的 DNS 只有 A，但 CloudFront
   （`cloud`）和 EdgeOne（其它 `*.nikke-kr.com`）的 IPv6 边缘用 SNI 可以正常握手，
   证书也匹配 `*.nikke-kr.com`。工具会动态查这两家的探针域名来发现当前地址。

## 目录结构

```
nikke-hosts-tool/
├── ping-tool/                主程序（单文件，无第三方依赖）
│   ├── nikke_ping_tool.py    全部逻辑（IPv4 / IPv6 双栈）
│   ├── 启动.bat              启动器
│   ├── config.json           写入模式等配置（运行时生成，gitignore 排除）
│   ├── ipv6-seeds.txt        手填 IPv6 候选（菜单 9 维护，gitignore 排除）
│   └── python/               内嵌 Python 运行时（gitignore 排除）
├── tools/                    独立探测脚本，排查问题时用
│   ├── probe_hosts.py        候选收集（A + AAAA）+ 延迟 + 证书
│   ├── cross_test.py         域名 × IP 交叉矩阵（含手填 IPv6）
│   ├── verify_http.py        真实 HTTPS 请求验证
│   ├── speed_test.py         单轮吞吐测试
│   ├── speed_multi.py        多轮交错取中位数
│   ├── apply_hosts.py        按映射表改 hosts（支持 IPv6）
│   └── legacy/               早期的 PowerShell 实现（已废弃，仅留档）
├── tests/
│   └── test_ipv6_hosts.py    hosts 解析/写入/双栈选择单元测试（不联网）
├── assets/
│   ├── app.ico               应用图标（7 个尺寸，16~256）
│   └── icon-source.png       图标源素材
├── scripts/
│   ├── hooks/pre-commit      提交前检查（密钥/大文件/语法）
│   └── install-hooks.ps1     一键安装钩子到 .git/hooks/
├── docs/
│   ├── README.md             文档索引
│   ├── 使用说明.txt           给普通用户的图文说明
│   ├── CHANGELOG.md          版本功能摘要（0.3.0 ~ 0.6.1）
│   ├── archive/
│   │   ├── CHANGELOG-2026-11.md  排查与变更详细记录
│   │   └── CHANGELOG-2026-12.md  IPv6 / 双栈详细记录
│   ├── logs/                 历史探测输出
│   ├── results/              历史机器可读结果（JSON/CSV）
│   └── frames/               历史教程视频的关键帧
├── build.ps1                 一键打包 exe + zip
├── .github/workflows/
│   └── build.yml             云端测试 + 打包 + 发 Release
├── .gitattributes            换行符与可执行位规则
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

> **不进仓库的部分**（`.gitignore` 排除）：
> - `release/` — 发布产物 19 MB，走 GitHub Releases 分发
> - `ping-tool/python/` — 内嵌运行时 21 MB，`build.ps1` 首次构建时自动下载
> - `ping-tool/config.json`、`ping-tool/ipv6-seeds.txt` — 每台机器的选择和手填地址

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

### 跑测试

IPv6 的解析、hosts 写入、双栈选择都有单元测试，不联网、不改系统 hosts：

```powershell
python -m unittest discover -s tests -v
```

## 自行构建

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

会做三件事：

1. `pip install pyinstaller`（若未安装）
2. 用 `--runtime-tmpdir .` 打单文件 exe（解压到自己目录，绕开受限的 `%TEMP%`）
3. 下载官方嵌入式 Python，打包成开箱即用的 zip

### 云端打包（GitHub Actions）

工作流在 `.github/workflows/build.yml`，用 Windows runner：

- **push / PR**：先跑 61 个单元测试，再打包 exe + zip
- **手动**：仓库 Actions → `build` → `Run workflow`
- **打 tag**：任意 tag（`0.3.0` 或 `v0.3.0` 都行）都会额外创建 GitHub Release，
  自动附上 exe、zip 和 `SHA256SUMS.txt`
- 每次构建的产物也能在该次 Actions 运行的 Artifacts 里下载（保留 14 天）

发版：

```powershell
git tag 0.3.0
git push origin 0.3.0
```

推送 tag 后，Actions 会跑测试 → 打包 → 自动发 Release。Release 里的文件名固定为
`nikke-hosts-tool.exe` 和 `nikke-hosts-tool.zip`，README 顶部的下载链接不用改。

## 恢复 / 卸载

### 方式一：用程序（推荐）

菜单 **6 → 从备份恢复**，会列出可用的备份让你选，自动完成覆盖和刷新 DNS。

### 方式二：手动

**第 1 步：删掉 hosts 里对应的行**

用管理员身份打开记事本，编辑：

```
C:\Windows\System32\drivers\etc\hosts
```

把这 17 行（或其中改动过的部分）删掉，或者在行首加 `#` 注释掉。
如果开了双栈，一个域名会有两行（一行 IPv4、一行 IPv6），两行都要删：

```
43.174.12.42    nikke-jp.com
240e:xxxx:xxxx::1  nikke-jp.com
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
<程序所在目录>\backup\hosts-YYYYMMDD-HHMMSS-ffffff.bak
```

例如 exe 放在 `D:\tools\`，备份就在 `D:\tools\backup\`；用 zip 版解压到 `D:\nikke-hosts\`，
备份就在 `D:\nikke-hosts\backup\`。文件按时间戳命名（`ffffff` 是微秒，避免同一秒内两次写入
互相覆盖），越新越靠后。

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
- 只写入 NIKKE 相关域名（`*.nikke-kr.com`、`nikke-jp.com` 等），不碰系统其它配置；操作前自动备份。
- 边缘 IP 会随时间失效，建议一到两周重测一次。
- **IPv6 需要本机真的有 IPv6 出口。** 写入之前先用菜单 1/2 实测；连不上的 AAAA 只会让登录变慢。
  自动模式不会写入连不上的地址；双栈模式也只会在 AAAA 通过延迟 + 证书验证时才写第二行。
- **Windows 优先选 IPv6。** 双栈模式下即使 IPv4 实测更快，系统也可能先走 AAAA。
  如果游戏变慢，先用菜单 9 切回「自动」或「仅 IPv4」。程序会清掉**本次检测选中了 IPv4
  的域名**的旧 IPv6 行；如果某个域名没有可用的 IPv4 地址，它会保持原样（避免误删唯一记录）。

## License

[MIT](LICENSE)
