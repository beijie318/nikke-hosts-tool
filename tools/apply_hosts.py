# -*- coding: utf-8 -*-
"""按选定的 IP 更新系统 hosts 中的 NIKKE 记录。
- 自动请求管理员权限（UAC）
- 先备份到 hosts.bak-<时间戳>
- 只替换域名对应那一行的 IP，保留行尾注释（如 #UHE_）
- 缺失的记录追加到末尾
- 刷新 DNS 缓存
"""
import ctypes
import os
import re
import shutil
import subprocess
import sys
import time

HOSTS = r"C:\Windows\System32\drivers\etc\hosts"
BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, "apply-hosts.log")

# 域名 -> 新 IP（均为实测证书匹配 + 延迟最低的选项）
MAPPING = [
    ("nikke-jp.com",            "43.174.12.42"),
    ("nikke-kr.com",            "43.174.12.42"),
    ("nikke-en.com",            "43.174.12.42"),
    ("cloud.nikke-kr.com",      "108.156.144.16"),
    ("cos-dev.nikke-kr.com",    "43.174.196.205"),
    ("jp-lobby.nikke-kr.com",   "43.174.250.69"),
    ("jp-match.nikke-kr.com",   "43.174.250.69"),
    ("kr-lobby.nikke-kr.com",   "43.174.250.69"),
    ("kr-match.nikke-kr.com",   "43.174.250.69"),
    ("global-lobby.nikke-kr.com", "43.174.250.69"),
    ("global-match.nikke-kr.com", "43.174.250.69"),
    ("sea-lobby.nikke-kr.com",  "43.174.250.69"),
    ("sea-match.nikke-kr.com",  "43.174.250.69"),
    ("hmt-lobby.nikke-kr.com",  "43.174.250.69"),
    ("hmt-match.nikke-kr.com",  "43.174.250.69"),
    ("us-lobby.nikke-kr.com",   "43.174.196.205"),
    ("us-match.nikke-kr.com",   "43.174.196.205"),
]

logs = []


def log(msg):
    logs.append(msg)
    print(msg)


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevate():
    """以管理员身份重新运行自己，等待结束后返回。"""
    if getattr(sys, "frozen", False):
        exe, args = sys.executable, []
    else:
        exe = sys.executable
        args = [os.path.abspath(__file__)]
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, subprocess.list2cmdline(args), None, 1)
    if r == 1223:  # 用户在 UAC 点了取消
        return False
    return r > 32


def main():
    log("admin: %s" % is_admin())
    if not os.path.exists(HOSTS):
        log("hosts 不存在")
        return
    with open(HOSTS, "r", encoding="utf-8", errors="replace") as f:
        raw = f.read()

    bak = HOSTS + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(HOSTS, bak)
    log("备份: %s" % bak)

    lines = raw.splitlines()
    changed, added = [], []

    def norm(s):
        return re.sub(r"\s+", " ", s.strip().lower())

    for domain, ip in MAPPING:
        pat = re.compile(r"^(\s*)(\d{1,3}(?:\.\d{1,3}){3})(\s+)(" + re.escape(domain) + r")(\s*(?:#.*)?)$", re.I)
        hit = False
        for i, line in enumerate(lines):
            m = pat.match(line)
            if not m:
                continue
            hit = True
            old = m.group(2)
            if old != ip:
                lines[i] = m.group(1) + ip + m.group(3) + m.group(4) + m.group(5)
                changed.append((domain, old, ip))
            break
        # 同日期的其它写法（IP 与域名间用 Tab 等）由上面的 \s+ 覆盖
        if not hit:
            # 兜底：整行里出现该域名但不是标准格式
            for i, line in enumerate(lines):
                if domain in line.lower() and not line.strip().startswith("#"):
                    lines[i] = "%s %s #UHE_" % (ip, domain)
                    changed.append((domain, "(重写)", ip))
                    hit = True
                    break
        if not hit:
            lines.append("%s %s #UHE_" % (ip, domain))
            added.append((domain, ip))

    if not changed and not added:
        log("没有需要改的条目")
        return

    out = "\r\n".join(lines).rstrip("\r\n") + "\r\n"
    with open(HOSTS, "w", encoding="ascii", errors="replace", newline="") as f:
        f.write(out)
    log("写入成功，修改 %d 条，新增 %d 条" % (len(changed), len(added)))
    for d, o, n in changed:
        log("  改 %-26s %-16s -> %s" % (d, o, n))
    for d, n in added:
        log("  加 %-26s %s" % (d, n))

    subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
    log("已刷新 DNS 缓存")

    log("--- 复核（走 hosts 解析）---")
    for domain, ip in MAPPING:
        try:
            import socket
            got = sorted({ai[4][0] for ai in socket.getaddrinfo(domain, 443, socket.AF_INET)})
            log("  %-26s -> %s  %s" % (domain, got, "OK" if ip in got else "不一致!"))
        except Exception as e:
            log("  %-26s 解析失败 %s" % (domain, e))


if __name__ == "__main__":
    if not is_admin():
        log("权限不足，尝试以管理员身份重新启动（会弹 UAC）...")
        if not elevate():
            log("提权被拒绝，未做任何修改")
            sys.exit(1)
        sys.exit(0)
    main()
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("\n".join(logs) + "\n")
