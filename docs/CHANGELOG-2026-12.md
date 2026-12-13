# NIKKE 国际服 hosts 变更记录（IPv6 / 双栈）

- 变更时间：2026-12-14
- 版本：0.4.1（自动测速路径；0.4.0 为全域名 IPv6 匹配）
- 变更范围：`ping-tool/nikke_ping_tool.py`、`tools/` 下的探测脚本、README / 使用说明
- 新增测试：`tests/test_ipv6_hosts.py`

## 一、背景

原来的工具只解析 A 记录、只按 IPv4 选节点，主机名在 hosts 里也只有一行 IPv4。
用户希望 hosts 支持 IPv6，因此这次把「IPv6 地址」做成一等候选，而不是只让解析器不报错。

先核实了一件事：用 `223.5.5.5`、`1.1.1.1`、`8.8.8.8` 和 AliDNS 的 IPv6 DNS
分别查这 17 个游戏域名的 AAAA，**DNS 里全部为空**。但 UsbEAm Hosts Editor 的
NIKKE 规则里有一批 `2600:9000::/28` 的 CloudFront IPv6 地址，实测可以直接用 SNI
连上 `cloud.nikke-kr.com`，证书 `*.nikke-kr.com` 严格校验通过。

进一步实测发现其余游戏域名大多走腾讯 EdgeOne，用云上其他 EdgeOne 域名的 AAAA
也能找到 IPv6 边缘；逐个用游戏域名证书验证后，`cos-dev`、`us-*`、各服
`-lobby` / `-match` 都能匹配到。因此 0.4.0 做成「每个域名都动态做 IPv6 匹配」，
不再只给 cloud 一条挂地址。

## 二、IPv6 候选来源

1. 动态 CloudFront（cloud）/ EdgeOne（其它域名）IPv6 匹配 + 内置兜底
2. 系统解析器的 A / AAAA；拿不到可用地址时用内置公共 IPv6 DNS 兜底
3. hosts 里已经存在的 IPv6 行（复测时自动带上）
4. `ping-tool/ipv6-seeds.txt`（菜单 9 → 2 添加，或手工编辑）

种子格式（域名在前在后都行，`#` 注释）：

```
240e:xxxx:xxxx::1   nikke-jp.com
nikke-kr.com        240e:xxxx:xxxx::1
```

只接受全局单播地址。`fe80::`（hosts 里无法可靠指定 zone ID，不同版本行为不一致）、
`fc00::`、`::1`、文档保留段（`2001:db8::`）都会被拒绝。解析结果会压缩成最短形式，
IPv4-mapped 地址还原成 IPv4。

### 动态 CloudFront / EdgeOne IPv6 匹配 + 内置兜底

每个域名每次检测都会走自己的动态匹配：

**cloud.nikke-kr.com（CloudFront）**

1. 查 `d1.awsstatic.com`、`aws.amazon.com`、`docs.aws.amazon.com` 的 AAAA
2. 拿到 AWS 当前 CloudFront 边缘地址（每个域名最多取前 3 条）
3. 用 `cloud.nikke-kr.com` 做严格 TLS 校验（链 + 域名 + 有效期）
4. 通过的按 TCP 443 延迟排序取最快 4 条
5. 结果缓存 5 分钟（`CLOUDFRONT_DISCOVERY_TTL`）

**其它域名（EdgeOne）**

1. 用内置的 Cloudflare/Google/Quad9 IPv6 DNS 查 `www.qq.com`、`edgeone.ai`、
   `www.tencent.com`、`cloud.tencent.com`、`dnspod.cn` 的 AAAA
   - 必须用境外/公共 DNS；本地 DNS 返回的 `240e:` 国内节点证书不匹配
2. 得到当前 EdgeOne IPv6 边缘地址池（`edgeone_v6_pool`）
3. 逐个用目标域名做严格 TLS 校验，按延迟取最快 4 条
4. 结果缓存 5 分钟（`EDGEONE_DISCOVERY_TTL`）

实测结果：

| 域名 | 结果 |
|---|---|
| `cloud.nikke-kr.com` | CloudFront，4 条 |
| `cos-dev` / `us-lobby` / `us-match` | EdgeOne `240d:c010:15c:1::158` |
| `jp` / `kr` / `global` / `sea` / `hmt` 的 `-lobby` / `-match` | EdgeOne `240d:c010:81:2:2c00::*` |
| `nikke-jp.com` / `nikke-kr.com` / `nikke-en.com` | 暂无证书匹配的 IPv6 地址 |

动态失败时的内置兜底：

- `cloud`：UsbEAm 的 10 条 CloudFront 地址
- `cos-dev` / `us-*`：`240d:c010:15c:1::158`
- 其它 `-lobby` / `-match`：`240d:c010:81:2:2c00::3c` / `::59`

地址会漂移，动态发现每次都会拿新的；失效地址不会进入候选。主域名目前只能继续用 IPv4。

### 内置 IPv6 DNS 备用解析

实测发现本机默认 DNS、`223.5.5.5`、`8.8.8.8` 对部分游戏域名返回
`127.0.0.1` / `0.0.0.1`，直接查 A 会拿不到真实边缘 IP。因此内置了一组公共 IPv6 DNS，
只在系统解析某个地址族没有可用结果时兜底，走 UDP 53：

| 服务 | IPv6 地址 |
|---|---|
| AliDNS | `2400:3200::1`、`2400:3200:baba::1` |
| DNSPod / 腾讯 | `2402:4e00::`、`2402:4e00:1::` |
| Cloudflare | `2606:4700:4700::1111`、`2606:4700:4700::1001` |
| Google | `2001:4860:4860::8888`、`2001:4860:4860::8844` |
| Quad9 | `2620:fe::fe`、`2620:fe::9` |

- 自带轻量 DNS 客户端（UDP + A/AAAA 解析，支持 CNAME 压缩指针）
- 查询结果按进程缓存；第一台可用服务器会被记住，失败的服务器本进程内不再试
- 没有 IPv6 出口时直接跳过，不影响 IPv4 检测
- 菜单 9 → 4 可逐台测试
- 不修改系统 DNS 设置；查询会发到对应第三方服务商

114DNS 目前只有 IPv4，百度原 IPv6 地址 `2400:da00::6666` 已停用，所以没有收录。

## 三、写入模式

新增 `config.json`（环境变量 `NIKKE_TOOL_IP_MODE` 可覆盖）：

| 模式 | 行为 |
|---|---|
| `auto`（默认） | 每个域名在 A / AAAA 里选实测最优的一个，只写一行 |
| `ipv4` | 只写 A |
| `ipv6` | 只写 AAAA；没有可用地址的域名跳过 |
| `both` | 同时写 A + AAAA 两行 |

自动模式在证书都通过的前提下，下载域名按吞吐排序，其它域名按 TCP 443 延迟排序；
v4 / v6 使用同一套指标，不人为偏向某一族。

## 四、写入逻辑的关键修改

`apply_hosts()` 原来用正则匹配「点分四段 IP + 单个域名」，无法处理 IPv6。
现在改为逐行解析 hosts：

- 支持 IPv4 / IPv6、任意空白、行尾 `#` 注释、一行多个域名
- 单域名行原地替换，保留缩进 / Tab / 行尾注释（如 `#UHE_`）
- 多域名行只摘掉需要改写的域名，其它域名不动
- 对映射里的每个域名，删除地址不在目标集合中的行，**包括另一地址族的旧行**
- 同一地址族的重复行会合并
- 映射文件里的非全局地址、把 IP 误写成域名的行会被拒绝，不会进入 hosts
- 方括号写法 `[240e::1]` 会被规范成 hosts 要求的裸地址
- 域名统一转小写并去掉尾点，避免 `nikke-jp.com.` 造成重复行
- hosts 按原始字节读回（保留 BOM / GBK 注释），写时先写临时文件再 `os.replace`，
  不会因为写一半失败把整份 hosts 截断
- 写入前备份（文件名带微秒），写入后刷新 DNS，并用 `getaddrinfo(AF_UNSPEC)` 复核

如果不做「另一地址族清理」，会出现很隐蔽的问题：旧的 AAAA 还在 hosts 里，
Windows 按 RFC 6724 优先走 IPv6，新写的 IPv4 看起来成功但根本不生效。

### 自动测速（不需要输入地址）

`find_catalog_path()` 现在按「缓存 → 玩家/启动器日志 → 内置历史 catalog 路径」自动查找，
每条都用 `path_works()` 验证；`pick_speed_target()` 不再弹「继续 / 手动提供路径」，
找不到可用大文件就自动按延迟 + 证书选，不会阻塞检测。

内置路径：`/prdenv/153-b264a06854/StandaloneWindows64/pck/core/153.6.p12/catalog.ndb`
（2026-12-14 实测仍返回数据；游戏更新后失效会自动跳过）。需要手动指定时，
菜单 9 → 5 可写入 `speed_path.txt`。

## 五、菜单与显示

- 菜单 9：切换写入模式、添加 IPv6 候选、查看候选文件、测试内置 IPv6 DNS、
  设置 cloud 测速路径（可选）
- 检测输出加 `v4` / `v6` 前缀，IP 列宽按最长地址自适应（IPv6 最长 39 字符）
- 菜单 5 统计生效的 IPv4 / IPv6 行数
- 菜单 7 会把 hosts 里的 A 和 AAAA 都列入体检
- 汇总与推荐清单按当前模式展开；双栈模式下同一域名两行

## 六、验证

1. 语法：`python -m py_compile ping-tool/nikke_ping_tool.py` 通过
2. 配置读写、IPv6 种子、hosts 行解析、映射解析、四种模式选择、
   单/双栈写入、旧 AAAA 清理、多域名行拆分、幂等性、BOM/GBK 注释保留、
   脏映射拒绝、方括号地址规范化、DNS 报文解析与兜底逻辑、CloudFront/EdgeOne
   动态发现与缓存、自动测速路径：42 个单元测试全部通过
3. 单元测试不联网、不写系统 hosts；每个用例在仓库下的临时目录里建独立 hosts
4. IPv6 的 TCP / TLS 路径用公网 IPv6 做过实测：
   `2400:3200::1`（`dns.alidns.com`）延迟 49ms，SAN 匹配，严格链校验 `OK`
5. 内置 IPv6 DNS 实测：AliDNS `2400:3200::1` 查 `dns.alidns.com` 的 AAAA
   返回 `2400:3200::1` / `2400:3200:baba::1`；查游戏域名 A 返回真实边缘
   `43.174.128.60` / `43.174.128.66`，AAAA 仍为空
6. CloudFront IPv6 动态发现实测：冷启动 1.7 秒拿到 4 条当前边缘地址，全部通过
   `cloud.nikke-kr.com` 严格证书校验；5 分钟缓存命中 0.0 秒
7. EdgeOne IPv6 动态发现实测：地址池 5 条（`240d:c010:15c:1::158` 和
   `240d:c010:81:2:2c00::3b/3c/3d/59`），`cos-dev` / `us-*` / 各服
   `-lobby` / `-match` 均能匹配到证书有效的地址；`nikke-jp/kr/en` 无匹配
8. 内置 IPv6 兜底地址首次逐条实测：TCP 443 均可连，证书 SAN = `*.nikke-kr.com` /
   `nikke-kr.com`，严格链校验 `OK`；后续复测出现过单条瞬时失败，属正常网络抖动，
   会自动跳过
9. DNS 本身没有 AAAA；动态 CloudFront/EdgeOne 发现和内置地址是例外。主域名
   `nikke-jp/kr/en` 仍没有可用的 IPv6 候选，需要手填或等 CDN 开通

```powershell
python -m unittest discover -s tests -v
```

## 七、已知限制

- DNS 里游戏域名没有 AAAA；`cloud` 有 CloudFront、其它 `*.nikke-kr.com` 有 EdgeOne
  动态候选，主域名 `nikke-jp/kr/en` 暂无 IPv6
- `fe80::` 链路本地地址无法写入 hosts（缺少 zone ID），工具会拒绝
- 双栈模式下 Windows 通常优先 IPv6；如果实测 IPv6 更慢，应使用自动或仅 IPv4
- 本机 IPv6 出口探测只用于提示，探测失败不会丢弃手动填写的候选地址

## 八、回滚

代码层面的回滚：恢复本次改动前的 `nikke_ping_tool.py` 即可，`config.json` 与
`ipv6-seeds.txt` 都是运行时文件，删除后回到默认「自动」模式与空候选。

hosts 层面的回滚仍使用菜单 6 的备份，或手动删掉对应行后 `ipconfig /flushdns`。
