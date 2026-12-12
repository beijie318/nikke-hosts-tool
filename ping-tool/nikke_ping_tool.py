# -*- coding: utf-8 -*-
"""
NIKKE 国际服 hosts 辅助工具
==========================
双击「启动.bat」即可运行，不需要命令行知识。

它做的事：
  1. 给每个游戏域名找一批候选 IP（系统解析 + 内置历史 IP）
  2. 测延迟（TCP 443 握手，多次取最好值）
  3. 查证书（确认这个 IP 真的是在提供该域名，避免选到别人的 IP）
  4. 对下载域名额外测真实下载速度
  5. 汇总成 hosts 清单，可选择直接写入系统（自动备份 + 自动提权）
"""
import ctypes
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time

if getattr(sys, "frozen", False):
    # 单文件 exe：脚本被解压到临时目录，配置/日志必须落在 exe 旁边
    BASE = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
HOSTS = os.environ.get("NIKKE_TOOL_HOSTS") or r"C:\Windows\System32\drivers\etc\hosts"
HOSTS_BAK_DIR = os.path.join(BASE, "backup")
RECOMMENDED = os.path.join(BASE, "hosts-recommended.txt")
LATENCY_ROUNDS = 4        # 计入统计的测量次数
LATENCY_WARMUP = 1        # 预热次数（不计入结果，排除冷启动）
LATENCY_TIMEOUT = 1.5
SPEED_BYTES = 2 * 1024 * 1024
SPEED_SAMPLES = 2
SPEED_TIME_CAP = 6

# 域名, 用途, 是否测吞吐
DOMAINS = [
    ("nikke-jp.com", "主域名", False),
    ("nikke-kr.com", "主域名", False),
    ("nikke-en.com", "主域名", False),
    ("cloud.nikke-kr.com", "资源下载", True),
    ("cos-dev.nikke-kr.com", "资源下载", True),
    ("jp-lobby.nikke-kr.com", "日服网关", False),
    ("jp-match.nikke-kr.com", "日服网关", False),
    ("kr-lobby.nikke-kr.com", "韩服网关", False),
    ("kr-match.nikke-kr.com", "韩服网关", False),
    ("global-lobby.nikke-kr.com", "国际服网关", False),
    ("global-match.nikke-kr.com", "国际服网关", False),
    ("sea-lobby.nikke-kr.com", "东南亚网关", False),
    ("sea-match.nikke-kr.com", "东南亚网关", False),
    ("hmt-lobby.nikke-kr.com", "港澳台网关", False),
    ("hmt-match.nikke-kr.com", "港澳台网关", False),
    ("us-lobby.nikke-kr.com", "北美网关", False),
    ("us-match.nikke-kr.com", "北美网关", False),
]

# 内置历史 IP（视频简介 / 评论区 / 之前验证过的），作为额外候选
SEEDS = {
    "nikke-jp.com": ["43.174.12.42", "43.132.85.192", "43.174.75.53", "175.99.198.179", "43.152.182.96"],
    "nikke-kr.com": ["43.174.12.42", "43.132.85.192", "43.174.12.42", "175.99.198.179", "43.152.182.96"],
    "nikke-en.com": ["43.174.12.42", "43.132.65.38", "43.132.85.192", "175.99.198.179"],
    "cloud.nikke-kr.com": ["108.156.144.16", "43.174.12.42", "18.65.214.31", "18.155.202.10", "18.65.216.36"],
    "cos-dev.nikke-kr.com": ["43.174.196.205", "43.152.186.225"],
    "jp-lobby.nikke-kr.com": ["43.174.250.69", "43.174.196.205", "18.65.214.31", "43.152.186.163"],
    "jp-match.nikke-kr.com": ["43.174.250.69", "43.174.196.205", "43.152.43.101"],
    "us-lobby.nikke-kr.com": ["43.174.196.205", "43.152.186.225", "43.174.250.69"],
    "us-match.nikke-kr.com": ["43.174.196.205", "43.152.186.225", "43.174.250.69"],
}
for _d, _, _ in DOMAINS:
    SEEDS.setdefault(_d, []).append("43.174.250.69")

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


# ---------- 基础工具 ----------

def hr(ch="─", n=64):
    print(ch * n)


def title(t):
    print()
    hr("═")
    print(" " + t)
    hr("═")


def ask(prompt, default=""):
    try:
        s = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)
    return s or default


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ---------- 网络测量 ----------

def system_ips(domain):
    try:
        return sorted({ai[4][0] for ai in socket.getaddrinfo(domain, 443, socket.AF_INET)})
    except Exception:
        return []


def tcp_ms(ip, port=443, rounds=LATENCY_ROUNDS, warmup=LATENCY_WARMUP):
    """测 TCP 443 建连耗时，返回最小值（毫秒）。

    先做 warmup 次预热并丢弃，再测 rounds 次取最优。
    预热的意义：第一次建连往往包含 DNS/路由缓存未命中的额外开销，
    实测会虚高 50%~100%，不排除会误导选 IP。
    """
    best = None
    total = warmup + rounds
    for i in range(total):
        s = None
        t0 = time.perf_counter()
        try:
            s = socket.create_connection((ip, port), timeout=LATENCY_TIMEOUT)
            dt = int((time.perf_counter() - t0) * 1000)
            if i >= warmup:                       # 预热轮不计入
                best = dt if best is None else min(best, dt)
        except Exception:
            pass
        finally:
            if s:
                s.close()
    return best


def cert_sans(ip, domain, attempts=2):
    """取证书里的域名。失败返回 None（表示没取到，不等于证书不符）。"""
    for i in range(attempts):
        s = None
        try:
            raw = socket.create_connection((ip, 443), timeout=5)
            s = ctx.wrap_socket(raw, server_hostname=domain)
            der = s.getpeercert(binary_form=True)
        except Exception:
            if i + 1 < attempts:
                time.sleep(0.25)
            continue
        finally:
            if s:
                s.close()
        try:
            pem = ssl.DER_cert_to_PEM_cert(der)
            fd, path = tempfile.mkstemp(suffix=".pem")
            os.write(fd, pem.encode())
            os.close(fd)
            info = ssl._ssl._test_decode_cert(path)
            os.unlink(path)
            names = [v for k, v in info.get("subjectAltName", ()) if k == "DNS"]
            if not names:
                for rdn in info.get("subject", ()):
                    for k, v in rdn:
                        if k == "commonName":
                            names.append(v)
            return names
        except Exception:
            return []
    return None


def cert_covers(names, domain):
    if not names:
        return False
    for n in names:
        if n == domain:
            return True
        if n.startswith("*.") and "." in domain and domain.split(".", 1)[1] == n[2:]:
            return True
    return False


def download_once(ip, domain, path):
    """抓 2MB 测一次，返回 KB/s；一次收不到也不轻易判死。
    拥塞链路上单次 recv 可能长时间阻塞，所以收到多少算多少。"""
    s = None
    body = 0
    capped = False
    try:
        raw = socket.create_connection((ip, 443), timeout=6)
        s = ctx.wrap_socket(raw, server_hostname=domain)
        s.settimeout(5)
        req = ("GET %s HTTP/1.1\r\nHost: %s\r\nRange: bytes=0-%d\r\n"
               "User-Agent: Mozilla/5.0\r\nAccept: */*\r\nConnection: close\r\n\r\n"
               % (path, domain, SPEED_BYTES - 1))
        s.sendall(req.encode())
        buf = b""
        t0 = time.perf_counter()
        while body < SPEED_BYTES:
            if time.perf_counter() - t0 > SPEED_TIME_CAP:
                capped = True
                break
            try:
                chunk = s.recv(65536)
            except socket.timeout:
                break
            if not chunk:
                break
            if b"\r\n\r\n" not in buf:
                buf += chunk
                if b"\r\n\r\n" in buf:
                    head, rest = buf.split(b"\r\n\r\n", 1)
                    line = head.split(b"\r\n")[0].decode("latin1", "replace")
                    if " 200" not in line and " 206" not in line:
                        return None
                    body += len(rest)
                continue
            body += len(chunk)
        dt = time.perf_counter() - t0
        if body <= 0 or dt <= 0:
            return None
        return int(body / dt / 1024)
    except Exception:
        return None
    finally:
        if s:
            s.close()


def download_kbps(ip, domain, path):
    """多次采样取最好值，避免一次瞬时卡顿把好 IP 判死。
    返回 (最好KB/s, 全部采样列表)。拿不到路径返回 (None, [])。"""
    if not path:
        return None, []
    samples = []
    for i in range(SPEED_SAMPLES):
        v = download_once(ip, domain, path)
        if v:
            samples.append(v)
        if i + 1 < SPEED_SAMPLES:
            time.sleep(0.25)
    return (max(samples) if samples else None), samples


SPEED_CACHE = os.path.join(BASE, "speed_path.txt")


def path_works(path, host="cloud.nikke-kr.com"):
    """用 Range 拿 1KB 验证路径是否还在（200/206 才算有效）。"""
    s = None
    try:
        ip = socket.gethostbyname(host)
        raw = socket.create_connection((ip, 443), timeout=6)
        s = ctx.wrap_socket(raw, server_hostname=host)
        s.settimeout(6)
        req = ("GET %s HTTP/1.1\r\nHost: %s\r\nRange: bytes=0-1023\r\n"
               "User-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n" % (path, host))
        s.sendall(req.encode())
        line = s.recv(200).split(b"\r\n")[0].decode("latin1", "replace")
        return (" 200" in line) or (" 206" in line)
    except Exception:
        return False
    finally:
        if s:
            s.close()


def read_cache():
    try:
        with open(SPEED_CACHE, "r", encoding="utf-8-sig") as f:
            p = f.read().strip()
        return p or None
    except Exception:
        return None


def write_cache(path):
    """缓存资源路径。只缓存「像大文件」的路径 —— 版本号 txt 之类写进去
    下次必然测速失败，反而污染缓存。"""
    if not is_big_file(path):
        return False
    try:
        with open(SPEED_CACHE, "w", encoding="utf-8") as f:
            f.write(path + "\n")
        return True
    except Exception:
        return False


def game_install_dir():
    """从启动器配置里读出游戏安装目录（用于扫它的日志）。"""
    cfg = os.path.join(os.environ.get("LOCALAPPDATA", ""), "nikke_Miniloader", "Local.xml")
    try:
        with open(cfg, "r", encoding="utf-8", errors="replace") as f:
            m = re.search(r"<SelectPath>([^<]+)</SelectPath>", f.read())
        if m and os.path.isdir(m.group(1)):
            return m.group(1)
    except Exception:
        pass
    return None


def scan_logs_for(pattern, extra_dirs=()):
    """在游戏日志里找形如 pattern 的链接，返回最后一个匹配。"""
    files = []
    logdir = os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "LocalLow", "com.proximabeta", "NIKKE")
    for name in ("Player.log", "Player-prev.log"):
        p = os.path.join(logdir, name)
        if os.path.exists(p):
            files.append(p)
    for d in extra_dirs:
        for dp, _, fn in os.walk(d):
            for f in fn:
                if f.lower().endswith(".log"):
                    files.append(os.path.join(dp, f))
    found = None
    for p in files:
        try:
            if os.path.getsize(p) > 30 * 1024 * 1024:
                continue
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
            hits = re.findall(pattern, text)
            if hits:
                found = hits[-1]
        except Exception:
            pass
    return found


def find_asset_url():
    """从日志里找当前正在使用的最大资源文件（判断资源走哪个 CDN）。
    返回 (size, host, path) 或 None。"""
    logdir = os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "LocalLow", "com.proximabeta", "NIKKE")
    best = None
    for name in ("Player.log", "Player-prev.log"):
        p = os.path.join(logdir, name)
        if not os.path.exists(p):
            continue
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except Exception:
            continue
        for m in re.finditer(r'\\?"size\\?":\s*(\d+)\s*,\s*\\?"url\\?":\s*\\?"(https?://[^"\\]+)', text):
            size, url = int(m.group(1)), m.group(2)
            mm = re.match(r"https://([^/]+)(/.+)$", url)
            if mm and (best is None or size > best[0]):
                best = (size, mm.group(1), mm.group(2))
    return best


def speed_target_asset():
    """测速目标：游戏当前真实的资源 CDN。
    返回 {"host","path","size","kind":"asset"} 或 None。
    这是首选 —— 游戏下什么，就测什么，永远是真实下载通道。"""
    asset = find_asset_url()
    if not asset:
        return None
    size, host, path = asset
    try:
        ip = socket.gethostbyname(host)
    except Exception:
        return None
    if not download_once(ip, host, path):
        return None
    return {"host": host, "path": path, "size": size, "kind": "asset"}


def speed_target_cloud():
    """测速目标：cloud.nikke-kr.com 的资源路径（缓存或日志）。
    返回 {"host","path","kind":"cloud"} 或 None。"""
    p = find_catalog_path()
    if p:
        return {"host": "cloud.nikke-kr.com", "path": p, "kind": "cloud"}
    return None


def show_target_info(kind, host, size=None, kbps=None):
    """打印当前测速通道的说明，让用户一眼知道程序在测什么。"""
    if kind == "asset":
        extra = ""
        if size:
            extra = "（样本 %.1f MB" % (size / 1048576)
            if kbps:
                extra += "，实测 %d KB/s，整包约 %d 秒" % (kbps, int(size / 1024 / max(kbps, 1)))
            extra += "）"
        print("  测速通道: 游戏实际 CDN  [%s]%s" % (host, extra))
        print("            ↑ 从游戏日志抓到的真实下载地址，最贴近你实际更新时的速度")
    else:
        print("  测速通道: cloud.nikke-kr.com  (备用通道)")
        print("            ↑ 游戏主通道抓不到时使用，路径: %s" % (host[:60] if len(host) > 60 else host))


def report_asset_speed():
    """没有 cloud 路径时，至少报一下游戏真实资源 CDN 现在有多快。"""
    asset = find_asset_url()
    if not asset:
        return
    size, host, path = asset
    try:
        ip = socket.gethostbyname(host)
    except Exception:
        return
    kbps = download_once(ip, host, path)
    if kbps:
        show_target_info("asset", host, size, kbps)
    else:
        print("  测速通道: 游戏实际 CDN  [%s]（速度没测出来）" % host)


def find_catalog_path():
    """找一个可用的 cloud.nikke-kr.com 资源路径：缓存 → 玩家日志 → 启动器日志。

    注意：日志里常见的只有 latest-6xx.txt 这类小版本号文件（几百字节），
    能证明 cloud 可用，但没法用来测速。所以这里会优先挑「看起来是大文件」的路径
    （catalog.ndb / .bundle / .pak 等），实在没有才退回 txt。"""
    cached = read_cache()
    if cached:
        if path_works(cached) and is_big_file(cached):
            print("  使用已缓存的资源路径（验证通过）：%s" % cached[:70])
            return cached
        # 缓存里是小文件或已失效，继续往下找
        print("  缓存的资源路径已失效或不适合测速（游戏可能更新了版本），继续找...")

    install = game_install_dir()
    extra = []
    if install:
        for sub in ("Launcher\\log", "Launcher\\Cache", "Launcher\\intl_service"):
            d = os.path.join(install, sub)
            if os.path.isdir(d):
                extra.append(d)

    # 收集所有出现过的 cloud 路径，按「像不像大文件」排序
    candidates = scan_logs_for_all(r"https://cloud\.nikke-kr\.com(/[^\s'\"]+)", extra)
    # 大文件优先
    candidates.sort(key=lambda p: (0 if is_big_file(p) else 1, -len(p)))
    for p in candidates:
        if path_works(p):
            if is_big_file(p):
                write_cache(p)
                print("  已从日志找到资源路径并缓存：%s" % p[:70])
            else:
                print("  从日志找到 cloud 路径（版本号文件，仅证明服务可用，不用于测速）：%s" % p[:60])
            return p
    return None


def is_big_file(path):
    """判断路径看起来是不是一个能用来测速的大文件。"""
    low = path.lower()
    for ext in (".ndb", ".bundle", ".pak", ".assetbundle", ".zip", ".bin", ".dat", ".pck"):
        if ext in low:
            return True
    # txt / json / xml 这类多半是清单或版本号，别用
    for ext in (".txt", ".json", ".xml", ".ini"):
        if low.endswith(ext):
            return False
    return False


def scan_logs_for_all(pattern, extra_dirs=()):
    """在日志里找所有匹配的路径，返回去重后的列表（按文件修改时间新的优先）。"""
    files = []
    logdir = os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "LocalLow", "com.proximabeta", "NIKKE")
    for name in ("Player.log", "Player-prev.log"):
        p = os.path.join(logdir, name)
        if os.path.exists(p):
            files.append(p)
    for d in extra_dirs:
        for dp, _, fn in os.walk(d):
            for f in fn:
                if f.lower().endswith(".log"):
                    files.append(os.path.join(dp, f))
    found = []
    for p in files:
        try:
            if os.path.getsize(p) > 30 * 1024 * 1024:
                continue
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
            found.extend(re.findall(pattern, text))
        except Exception:
            pass
    return list(dict.fromkeys(found))


def pick_speed_target():
    """决定下载测速怎么测。返回 {"cloud": {...}|None, "asset_info": {...}|None}

    重要背景（2026-12-12 实测确认）：
      - cloud.nikke-kr.com 是【启动必需】的。游戏第 4/7 步
        "Catalogue resources path upgrade" 要靠它拿资源清单，
        这条被注释掉就会卡 4/7 并弹「系统错误」。
      - 但它的清单是动态生成的，日志里只有 latest-6xx.txt 这种小版本号文件，
        没有可用来测速的大文件。
      - 资源本体（assetbundle）走的是 myqcloud 等 CDN，
        那部分由游戏自己解析，不在 hosts 里，改不动。

    所以：
      - cloud 这条【只能按延迟 + 证书选】，这是唯一可行的依据
      - 若用户手动提供了 cloud 大文件路径，则用来测速
      - 顺便报告游戏实际 CDN 是什么（纯参考）
    """
    result = {"cloud": None, "asset_info": None}
    print()

    # ---- 先自动找 cloud 路径（能拿到就用，拿不到不影响）----
    cloud_path = find_catalog_path()
    if cloud_path and is_big_file(cloud_path):
        try:
            k = download_once(socket.gethostbyname("cloud.nikke-kr.com"), "cloud.nikke-kr.com", cloud_path)
        except Exception:
            k = None
        if k:
            print("  测速路径: cloud.nikke-kr.com  [%s]" % cloud_path[:60])
            print("            实测 %d KB/s —— 会用它给 cloud 这条的候选 IP 排速度" % k)
            result["cloud"] = {"host": "cloud.nikke-kr.com", "path": cloud_path, "kind": "cloud"}
    elif cloud_path:
        # 只有版本号 txt：证明 cloud 存活，但无测速价值
        pass
    else:
        print("  cloud.nikke-kr.com 在日志里没找到任何路径")

    # ---- 报告游戏实际 CDN（纯参考）----
    asset = find_asset_url()
    if asset:
        size, host, path = asset
        try:
            k = download_once(socket.gethostbyname(host), host, path)
        except Exception:
            k = None
        if k:
            print()
            print("  参考信息: 游戏资源实际走 [%s]" % host)
            print("            实测 %d KB/s（样本 %.1f MB）—— 这条由游戏自己解析，改 hosts 影响不到"
                  % (k, size / 1048576))
            result["asset_info"] = {"host": host, "kbps": k, "size": size}

    print()
    print("  说明: cloud.nikke-kr.com 是启动必需（第 4/7 步要靠它拿资源清单），")
    print("        但它没有固定的大文件可供测速，所以这条按【延迟 + 证书】选。")

    if result["cloud"]:
        return result

    # ---- 手动兜底 ----
    print()
    print("  1) 继续检测（cloud 按延迟选）")
    print("  2) 手动提供一个 cloud.nikke-kr.com 的大文件路径，用于测速")
    print("  0) 直接退出")
    sel = ask("  请选择 [1]: ", "1").strip() or "1"
    if sel == "0":
        raise SystemExit(0)
    if sel == "2":
        print()
        print("  要粘的是 cloud.nikke-kr.com 上的【资源文件路径】，不是版本号 txt。")
        print("  例如：/prdenv/154-xxxxxxxx/StandaloneWindows64/pck/core/xxx/catalog.ndb")
        print("  提示：以 / 开头，包含 prdenv 和版本号目录。")
        raw = ask("  路径或完整URL: ").strip()
        m = re.search(r"cloud\.nikke-kr\.com(/[^\s\"']+)|^(/[^\s\"']+)$", raw)
        if m:
            p = m.group(1) or m.group(2)
            try:
                k = download_once(socket.gethostbyname("cloud.nikke-kr.com"), "cloud.nikke-kr.com", p)
                if k:
                    print("  有效！实测 %d KB/s，已用于测速。" % k)
                    write_cache(p)
                    result["cloud"] = {"host": "cloud.nikke-kr.com", "path": p, "kind": "cloud"}
                    return result
                print("  ! 路径能访问但没有数据返回（可能是很小的文件）")
            except Exception as e:
                print("  ! 测试失败：%s" % e)
        else:
            print("  ! 没认出格式 —— 需要以 / 开头的路径，或含 cloud.nikke-kr.com 的完整 URL")
        print("  → 继续检测，cloud 按延迟排")
    print("  → 继续检测...")
    return result


# ---------- 检测流程 ----------

def scan(domains, do_speed=False, targets=None):
    """targets: pick_speed_target() 的返回值。

    测速规则：
      - 只有 cloud.nikke-kr.com 这条适合按速度排（如果有可用路径）
      - 其它域名（主域名/网关/cos-dev）按延迟 + 证书选，
        因为资源的实际 CDN 由游戏自己解析，改 hosts 只能影响「连哪台边缘节点」，
        延迟才是可靠依据。
    """
    if targets is None:
        targets = {"cloud": None, "asset_info": None}
    detail = {}
    for idx, (domain, role, need_speed) in enumerate(domains, 1):
        print("\n[%d/%d] %s  (%s)" % (idx, len(domains), domain, role))

        # 只有 cloud 用测速；且必须用的是它自己的路径
        chan = None
        if do_speed and need_speed and domain.lower() == "cloud.nikke-kr.com":
            chan = targets.get("cloud")
            if not chan:
                print("      （没有 cloud 大文件路径，按延迟 + 证书选）")

        cands = list(dict.fromkeys(system_ips(domain) + SEEDS.get(domain, [])))
        rows = []
        for ip in cands:
            ms = tcp_ms(ip)
            marker = " ← 当前 DNS" if ip in system_ips(domain) else ""
            if ms is None:
                print("      %-16s 连接失败%s" % (ip, marker))
                rows.append({"ip": ip, "ms": None, "cert": "fail", "kbps": None})
                continue
            names = cert_sans(ip, domain)
            ok = cert_covers(names, domain)
            cert_note = ""
            if names is None:
                cert_txt, cert_state = "超时", "timeout"
            elif not ok:
                cert_txt, cert_state = "不符", "mismatch"
            else:
                chain, note = strict_tls_check(ip, domain)
                if chain == "OK":
                    cert_txt, cert_state = "OK", "ok"
                else:
                    cert_txt, cert_state = chain, "invalid"
                    cert_note = ("  ← %s" % note) if note else ""
                    ok = False
            line = "      %-16s %4dms  证书%s%s%s" % (ip, ms, cert_txt, cert_note, marker)
            kbps = None
            kbps_samples = []
            if chan and ok:
                kbps, kbps_samples = download_kbps(ip, chan["host"], chan["path"])
                if kbps:
                    line += "  下载 %d KB/s" % kbps
                    if len(kbps_samples) > 1:
                        line += " (采样 %s)" % "/".join(str(x) for x in kbps_samples)
            print(line)
            rows.append({"ip": ip, "ms": ms, "cert": cert_state,
                         "kbps": kbps, "samples": kbps_samples})
        # 选：证书对得上优先，其次有吞吐看吞吐，否则看延迟
        good = [r for r in rows if r["cert"] == "ok" and r["ms"] is not None]
        if do_speed and any(r["kbps"] for r in good):
            good.sort(key=lambda r: (-(r["kbps"] or 0), r["ms"]))
        else:
            good.sort(key=lambda r: r["ms"])
        if good:
            best = good[0]
            detail[domain] = {"role": role, "best": best["ip"], "rows": rows}
            print("      → 选中 %s" % best["ip"])
        else:
            detail[domain] = {"role": role, "best": None, "rows": rows}
            print("      → 没有可用 IP（证书全不符或连不上）")
    return detail


def show_summary(detail):
    title("结果汇总")
    print("%-28s %-12s %-16s %s" % ("域名", "用途", "推荐 IP", "延迟/速度"))
    hr()
    for domain, info in detail.items():
        b = info["best"]
        if not b:
            print("%-28s %-12s %-16s %s" % (domain, info["role"], "无", "-"))
            continue
        row = next((r for r in info["rows"] if r["ip"] == b), {})
        extra = "%dms" % row["ms"] if row.get("ms") else "-"
        if row.get("kbps"):
            extra += " / %dKB/s" % row["kbps"]
        print("%-28s %-12s %-16s %s" % (domain, info["role"], b, extra))


def write_recommended(detail):
    n = sum(1 for v in detail.values() if v["best"])
    lines = ["# NIKKE hosts 推荐配置  (生成于 %s)" % time.strftime("%Y-%m-%d %H:%M:%S"),
             "# 由 ping-tool 自动生成；写入时只改动本文件列出的域名",
             "# 本次共 %d 个域名（没列出的域名不会被改动）" % n, ""]
    for domain, info in detail.items():
        b = info["best"]
        if b:
            lines.append("%-16s %s" % (b, domain))
    text = "\n".join(lines) + "\n"
    with open(RECOMMENDED, "w", encoding="utf-8") as f:
        f.write(text)
    title("推荐 hosts 清单")
    print(text)
    print("已保存到: %s" % RECOMMENDED)
    return RECOMMENDED


# ---------- 写入 hosts ----------

def parse_mapping(path):
    out = {}
    with open(path, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^(\d{1,3}(?:\.\d{1,3}){3})\s+(\S+)$", line)
            if m:
                out[m.group(2).lower()] = m.group(1)
    return out


def apply_hosts(mapping):
    """在管理员实例里执行：备份 -> 替换/追加 -> 刷 DNS。结果同时写入 apply-log.txt。"""
    msgs = []

    def emit(s=""):
        print(s)
        msgs.append(s)

    def flush_log():
        try:
            with open(os.path.join(BASE, "apply-log.txt"), "a", encoding="utf-8") as f:
                f.write("\n=== %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
                f.write("\n".join(msgs) + "\n")
        except Exception:
            pass

    if not os.path.exists(HOSTS):
        emit("找不到 hosts 文件")
        flush_log()
        return
    os.makedirs(HOSTS_BAK_DIR, exist_ok=True)
    bak = os.path.join(HOSTS_BAK_DIR, "hosts-" + time.strftime("%Y%m%d-%H%M%S") + ".bak")
    shutil.copy2(HOSTS, bak)
    emit("已备份: %s" % bak)

    with open(HOSTS, "r", encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()

    changed, added = [], []
    for domain, ip in mapping.items():
        pat = re.compile(r"^(\s*)(\d{1,3}(?:\.\d{1,3}){3})(\s+)(" + re.escape(domain) +
                         r")(\s*(?:#.*)?)$", re.I)
        hit = False
        for i, line in enumerate(lines):
            m = pat.match(line)
            if m:
                hit = True
                if m.group(2) != ip:
                    lines[i] = m.group(1) + ip + m.group(3) + m.group(4) + m.group(5)
                    changed.append((domain, m.group(2), ip))
                break
        if not hit:
            lines.append("%s %s #UHE_" % (ip, domain))
            added.append((domain, ip))

    if not changed and not added:
        emit("没有需要修改的条目（当前 hosts 已与推荐一致）")
        flush_log()
        return

    with open(HOSTS, "w", encoding="ascii", errors="replace", newline="") as f:
        f.write("\r\n".join(lines).rstrip("\r\n") + "\r\n")

    emit("完成：修改 %d 条，新增 %d 条" % (len(changed), len(added)))
    for d, o, n in changed:
        emit("  改 %-28s %-16s -> %s" % (d, o, n))
    for d, n in added:
        emit("  加 %-28s %s" % (d, n))

    subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
    emit("已刷新 DNS 缓存")
    flush_log()


LOG_FILE = os.path.join(BASE, "apply-log.txt")


def run_elevated(args):
    """以管理员身份重新启动本程序执行 args，返回 ShellExecuteW 的返回码。
    >32 成功发起；5 = 被拒绝；1223 = 用户取消。"""
    cmdline = subprocess.list2cmdline([os.path.abspath(__file__)] + list(args))
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, cmdline, None, 1)


def wait_for_log(prev_size, seconds=25):
    end = time.time() + seconds
    while time.time() < end:
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > prev_size:
            return True
        time.sleep(0.4)
    return False


def tail_log(n=20):
    if not os.path.exists(LOG_FILE):
        return ""
    with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
        return "\n".join(f.read().splitlines()[-n:])


# 内置默认地址：别的电脑 hosts 里可能是空的，用它兜底。
# 顺序就是显示顺序；IP 是 2026-11-20 验证可用的值，只作起点，跑菜单 1 可以换更快的。
DEFAULT_TARGETS = [
    ("cloud.nikke-kr.com", "108.156.144.16"),
    ("nikke-en.com", "43.174.12.42"),
    ("nikke-jp.com", "43.174.12.42"),
    ("nikke-kr.com", "43.174.12.42"),
    ("jp-lobby.nikke-kr.com", "43.174.250.69"),
    ("jp-match.nikke-kr.com", "43.174.250.69"),
    ("kr-lobby.nikke-kr.com", "43.174.250.69"),
    ("kr-match.nikke-kr.com", "43.174.250.69"),
    ("global-lobby.nikke-kr.com", "43.174.250.69"),
    ("global-match.nikke-kr.com", "43.174.250.69"),
    ("sea-lobby.nikke-kr.com", "43.174.250.69"),
    ("sea-match.nikke-kr.com", "43.174.250.69"),
    ("hmt-lobby.nikke-kr.com", "43.174.250.69"),
    ("hmt-match.nikke-kr.com", "43.174.250.69"),
    ("us-match.nikke-kr.com", "43.174.196.205"),
    ("us-lobby.nikke-kr.com", "43.174.196.205"),
    ("cos-dev.nikke-kr.com", "43.174.196.205"),
]


def strict_tls_check(ip, domain):
    """严格校验证书链 + 域名 + 有效期。返回 (状态, 说明)。
    状态：'OK' / '过期' / '不受信' / '域名不符' / '失败'
    这是游戏实际会做的检查——只看 SAN 不够，证书过期了游戏照样拒绝。"""
    strict = ssl.create_default_context()
    strict.check_hostname = True
    strict.verify_mode = ssl.CERT_REQUIRED
    s = None
    try:
        raw = socket.create_connection((ip, 443), timeout=6)
        s = strict.wrap_socket(raw, server_hostname=domain)
        return "OK", ""
    except ssl.SSLCertVerificationError as e:
        msg = (getattr(e, "verify_message", "") or str(e)).lower()
        if "expired" in msg:
            return "过期", _cert_dates(ip, domain)
        if "hostname" in msg or "mismatch" in msg:
            return "域名不符", ""
        if "self" in msg or "unable to get" in msg or "not trusted" in msg:
            return "不受信", ""
        return "失败", str(e)[:40]
    except Exception as e:
        return "失败", type(e).__name__
    finally:
        if s:
            s.close()


def _cert_dates(ip, domain):
    """取证书的生效/过期时间，用于报错说明。"""
    ctx2 = ssl.create_default_context()
    ctx2.check_hostname = False
    ctx2.verify_mode = ssl.CERT_NONE
    s = None
    try:
        raw = socket.create_connection((ip, 443), timeout=6)
        s = ctx2.wrap_socket(raw, server_hostname=domain)
        pem = ssl.DER_cert_to_PEM_cert(s.getpeercert(binary_form=True))
        fd, p = tempfile.mkstemp(suffix=".pem")
        os.write(fd, pem.encode())
        os.close(fd)
        info = ssl._ssl._test_decode_cert(p)
        os.unlink(p)
        return "有效期 %s ~ %s" % (info.get("notBefore", "?"), info.get("notAfter", "?"))
    except Exception:
        return ""
    finally:
        if s:
            s.close()


def load_default_targets():
    """默认目标清单 = hosts 里现有的记录 + 内置默认（缺的补上）。
    返回 [(域名, IP, 来源)]，来源是 'hosts' 或 '内置'。"""
    in_hosts = {}
    if os.path.exists(HOSTS):
        with open(HOSTS, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.split("#", 1)[0].strip()
                m = re.match(r"^(\d{1,3}(?:\.\d{1,3}){3})\s+(\S+)$", s)
                if m and "nikke" in m.group(2).lower():
                    in_hosts[m.group(2).lower()] = m.group(1)

    targets = []
    for domain, ip in DEFAULT_TARGETS:
        if domain in in_hosts:
            targets.append((domain, in_hosts.pop(domain), "hosts"))
        else:
            targets.append((domain, ip, "内置"))
    # hosts 里还有内置清单没收录的域名，也一并带上
    for domain, ip in in_hosts.items():
        targets.append((domain, ip, "hosts"))
    return targets


def check_defaults(targets, speed_path=None):
    """逐条体检：延迟 + 证书 +（下载域名）速度。不依赖游戏日志。"""
    if not targets:
        print("\n没有可测的目标。")
        return
    n_builtin = sum(1 for _, _, src in targets if src == "内置")
    title("按默认地址检测（hosts 现有记录 + 内置默认，不读日志）")
    if n_builtin:
        print("其中 %d 条用的是内置默认地址（hosts 里没有）" % n_builtin)
    print("%-28s %-16s %6s %7s %7s %12s"
          % ("域名", "IP", "来源", "延迟", "证书", "下载速度"))
    hr()
    rows = []
    n_ok = n_bad = n_dead = n_timeout = 0
    for domain, ip, src in targets:
        ms = tcp_ms(ip)
        if ms is None:
            print("%-28s %-16s %6s %7s %7s %12s" % (domain, ip, src, "不通", "-", "-"))
            rows.append((domain, ip, src, None, "不通", None))
            n_dead += 1
            continue
        names = cert_sans(ip, domain)
        cert_note = ""
        if names is None:
            cert_txt = "超时"
        elif not cert_covers(names, domain):
            cert_txt = "不符"
        else:
            chain, note = strict_tls_check(ip, domain)
            if chain == "OK":
                cert_txt = "OK"
            else:
                cert_txt = chain
                cert_note = ("  ← %s" % note) if note else ""
        kbps = None
        # 体检语义：测这条记录自己 IP 上、对应该域名的速度
        # 下载类域名（cloud / cos-dev / 实际 CDN）才测，其它只测延迟
        is_download = (domain in ("cloud.nikke-kr.com", "cos-dev.nikke-kr.com")
                       or "myqcloud.com" in domain or "gamenative" in domain)
        if is_download and cert_txt == "OK" and speed_path:
            kbps = download_once(ip, domain, speed_path)
        print("%-28s %-16s %6s %5dms %7s %12s%s"
              % (domain, ip, src, ms, cert_txt, ("%d KB/s" % kbps) if kbps else "-", cert_note))
        rows.append((domain, ip, src, ms, cert_txt, kbps))
        if cert_txt == "OK":
            n_ok += 1
        elif cert_txt == "超时":
            n_timeout += 1
        else:
            n_bad += 1

    print()
    print("结论：可用 %d 条，证书有问题 %d 条，连不上 %d 条，取证书超时 %d 条"
          % (n_ok, n_bad, n_dead, n_timeout))

    missing = [r for r in rows if r[2] == "内置" and r[4] == "OK"]
    if n_bad or n_dead:
        print("建议：跑菜单 1 重新检测并写入，这些记录该换了。")
    elif not missing:
        print("这套默认地址目前都正常。")
    else:
        print("其中 %d 条 hosts 里没有（用内置默认测的），可以写入 hosts 后长期生效。" % len(missing))

    report = os.path.join(BASE, "default-check.txt")
    try:
        with open(report, "w", encoding="utf-8") as f:
            f.write("# 默认地址体检  %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            f.write("# 域名, IP, 来源, 延迟, 证书, 下载速度\n")
            for domain, ip, src, ms, cert, kbps in rows:
                f.write("%s, %s, %s, %s, %s, %s\n" % (
                    domain, ip, src, ("%dms" % ms) if ms else "不通", cert,
                    ("%dKB/s" % kbps) if kbps else "-"))
        print("报告已写入: %s" % report)
    except Exception:
        pass

    if missing:
        ans = ask("\n把上面这些「内置」记录写入 hosts 吗？(y/N): ").lower()
        if ans == "y":
            tmp = os.path.join(BASE, "_default_map.txt")
            with open(tmp, "w", encoding="utf-8") as f:
                for domain, ip, src, *_ in missing:
                    f.write("%s %s\n" % (ip, domain))
            do_apply(tmp)


def do_apply(file_path):
    """请求提权去写入 hosts，然后回读日志报告结果。"""
    payload = os.path.join(BASE, "_pending.json")
    with open(payload, "w", encoding="utf-8") as f:
        json.dump({"file": file_path}, f, ensure_ascii=False)
    prev = os.path.getsize(LOG_FILE) if os.path.exists(LOG_FILE) else 0
    print("\n即将弹出 Windows 的『用户账户控制』窗口，请点【是】。")
    ret = run_elevated(["--apply", payload])
    if ret == 1223:
        print("你取消了授权，没有写入。")
        return
    if ret == 5:
        print("系统拒绝了提权请求，没有写入。可以在 UAC 窗口出现时选择『是』后重试。")
        return
    if ret <= 32:
        print("发起提权失败（返回码 %s），没有写入。" % ret)
        return
    print("已发起提权，等待写入结果（最多 25 秒）...")
    if wait_for_log(prev):
        print("\n--- 写入结果 ---")
        print(tail_log())
    else:
        print("\n没等到写入结果，可能 UAC 窗口被取消或还没点确认。")
        print("可以用菜单 5 看看当前 hosts 有没有变化。")


def show_current_hosts():
    title("当前 hosts 里的 NIKKE 记录")
    if not os.path.exists(HOSTS):
        print("找不到 hosts")
        return
    with open(HOSTS, "r", encoding="utf-8", errors="replace") as f:
        rows = [l for l in f if "nikke" in l.lower()]
    if not rows:
        print("还没有任何 NIKKE 记录")
        return
    for l in rows:
        print("  " + l.rstrip())
    print("\n共 %d 条" % len(rows))


def restore_backup():
    title("从备份恢复 hosts")
    if not os.path.isdir(HOSTS_BAK_DIR):
        print("没有备份目录")
        return
    baks = sorted([f for f in os.listdir(HOSTS_BAK_DIR) if f.endswith(".bak")])
    if not baks:
        print("没有可用备份")
        return
    for i, b in enumerate(baks[-10:], 1):
        p = os.path.join(HOSTS_BAK_DIR, b)
        print("  %d) %s  (%s)" % (i, b, time.strftime("%Y-%m-%d %H:%M",
                                                     time.localtime(os.path.getmtime(p)))))
    print("  0) 取消")
    sel = ask("\n选一个编号: ")
    if not sel.isdigit() or not (1 <= int(sel) <= min(10, len(baks))):
        print("已取消")
        return
    src = os.path.join(HOSTS_BAK_DIR, baks[-10:][int(sel) - 1])
    payload = os.path.join(BASE, "_restore.json")
    with open(payload, "w", encoding="utf-8") as f:
        json.dump({"restore": src}, f, ensure_ascii=False)
    prev = os.path.getsize(LOG_FILE) if os.path.exists(LOG_FILE) else 0
    print("\n即将弹出『用户账户控制』窗口，请点【是】。")
    ok = True
    ret = run_elevated(["--restore", payload])
    if ret in (5, 1223):
        print("提权被拒绝或取消，没有恢复。")
        return
    if ret <= 32:
        print("发起提权失败（返回码 %s）。" % ret)
        return
    print("已发起提权，等待恢复结果（最多 25 秒）...")
    if wait_for_log(prev):
        print("\n--- 恢复结果 ---")
        print(tail_log())
    else:
        print("\n没等到结果，可能 UAC 被取消了。")


def do_restore(payload):
    with open(payload, "r", encoding="utf-8-sig") as f:
        src = json.load(f)["restore"]
    shutil.copy2(src, HOSTS)
    subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
    msg = "已恢复: %s\n已刷新 DNS 缓存" % src
    print(msg)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("\n=== %s ===\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


# ---------- 入口 ----------


def handle_choice(choice):
    if choice == "1":
        target = pick_speed_target()
        detail = scan(DOMAINS, do_speed=True, targets=target)
        show_summary(detail)
        write_recommended(detail)
        if ask("\n现在写入 hosts 吗？(y/N): ").lower() == "y":
            do_apply(RECOMMENDED)
    elif choice == "2":
        detail = scan(DOMAINS, do_speed=False)
        show_summary(detail)
        write_recommended(detail)
        if ask("\n现在写入 hosts 吗？(y/N): ").lower() == "y":
            do_apply(RECOMMENDED)
    elif choice == "3":
        print("\n可选域名：")
        for i, (d, role, sp) in enumerate(DOMAINS, 1):
            print("  %2d) %-28s %s%s" % (i, d, role, "  [会测下载速度]" if sp else ""))
        sel = ask("\n输入编号，多个用逗号隔开（如 1,4）: ")
        idxs = []
        for part in re.split(r"[,，\s]+", sel):
            if part.isdigit() and 1 <= int(part) <= len(DOMAINS):
                idxs.append(int(part) - 1)
        if not idxs:
            print("没有选中任何域名")
            return
        chosen = [DOMAINS[i] for i in idxs]
        target = pick_speed_target() if any(c[2] for c in chosen) else None
        detail = scan(chosen, do_speed=bool(target and target.get("cloud")), targets=target)
        show_summary(detail)
        write_recommended(detail)
        if ask("\n现在写入 hosts 吗？(y/N): ").lower() == "y":
            do_apply(RECOMMENDED)
    elif choice == "4":
        if not os.path.exists(RECOMMENDED):
            print("还没有生成过推荐配置，先跑一次 1 或 2。")
        else:
            print("\n将写入：")
            with open(RECOMMENDED, "r", encoding="utf-8") as f:
                print(f.read())
            if ask("确认写入？(y/N): ").lower() == "y":
                do_apply(RECOMMENDED)
    elif choice == "5":
        show_current_hosts()
    elif choice == "6":
        restore_backup()
    elif choice == "7":
        targets = load_default_targets()
        speed_path = None
        if any(d in ("cloud.nikke-kr.com", "cos-dev.nikke-kr.com") for d, _, _ in targets):
            # 体检模式下，测的是「记录自身 IP」上的下载速度，需要一个资源路径
            cached = read_cache()
            if cached and path_works(cached):
                speed_path = cached
                print("\n  下载域名会用缓存路径测速：%s" % cached[:60])
            else:
                print("\n  没有可用的资源路径，下载域名只测延迟（不影响其它结论）")
        check_defaults(targets, speed_path)
    else:
        print("没有这个选项。")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    # 提权后的子进程分支
    if "--apply" in sys.argv:
        with open(sys.argv[sys.argv.index("--apply") + 1], "r", encoding="utf-8-sig") as f:
            p = json.load(f)
        apply_hosts(parse_mapping(p["file"]))
        return
    if "--restore" in sys.argv:
        do_restore(sys.argv[sys.argv.index("--restore") + 1])
        return

    print("=" * 64)
    print(" NIKKE 国际服 hosts 辅助工具")
    print(" 测延迟 / 验证书 / 测下载速度 → 生成并写入 hosts")
    print("=" * 64)
    if getattr(sys, "frozen", False):
        print(" 运行方式: 打包 exe（内置运行环境，无需安装 Python）")
    else:
        bundled = os.path.dirname(sys.executable)
        tag = "自带" if os.path.basename(bundled).lower() == "python" else "系统"
        print(" 解释器: %s (%s Python %s)" % (sys.executable, tag, sys.version.split()[0]))

    while True:
        print("""
  1) 完整检测（延迟 + 证书 + 下载速度）   推荐，约 1 分钟
  2) 快速检测（只测延迟 + 证书）          约 30 秒
  3) 只测几个域名（自选，速度检测用）
  4) 写入上次生成的推荐配置（会弹 UAC）
  5) 查看当前 hosts 里的 NIKKE 记录
  6) 从备份恢复 hosts
  7) 按默认地址检测（hosts 现有 + 内置默认，不依赖日志）
  0) 退出
""")
        choice = ask("请选择: ").strip()
        if choice == "0":
            print("再见")
            break
        try:
            handle_choice(choice)
        except SystemExit:
            print("已退出。")
            break
        print()
        ans = ask("按 8 返回菜单，直接回车退出: ").strip()
        if ans != "8":
            break


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        pass
    except KeyboardInterrupt:
        print("\n已中断")
    except Exception as e:
        print("\n出错了: %s: %s" % (type(e).__name__, e))
    finally:
        try:
            input("\n按回车关闭... ")
        except Exception:
            pass
