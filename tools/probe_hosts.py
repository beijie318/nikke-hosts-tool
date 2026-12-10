# -*- coding: utf-8 -*-
"""测量 NIKKE 各域名的候选 IP 延迟，挑出最优，生成 hosts 片段。
候选来源：系统解析器 + 多个公共 DoH + 视频简介/评论里的历史 IP。
指标：TCP 443 握手耗时（3 次取最小）；并对最优 IP 做 TLS SNI 证书匹配校验。
"""
import json
import socket
import ssl
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

TIMEOUT = 1.5
ATTEMPTS = 3

DOMAINS = [
    "nikke-jp.com", "nikke-kr.com", "nikke-en.com",
    "cloud.nikke-kr.com", "cos-dev.nikke-kr.com",
    "jp-lobby.nikke-kr.com", "jp-match.nikke-kr.com",
    "kr-lobby.nikke-kr.com", "kr-match.nikke-kr.com",
    "global-lobby.nikke-kr.com", "global-match.nikke-kr.com",
    "sea-lobby.nikke-kr.com", "sea-match.nikke-kr.com",
    "hmt-lobby.nikke-kr.com", "hmt-match.nikke-kr.com",
    "us-lobby.nikke-kr.com", "us-match.nikke-kr.com",
]

# 视频简介 / 评论区出现过的历史 IP，作为额外候选项
SEEDS = {
    "cloud.nikke-kr.com": ["18.155.202.10", "108.156.144.16", "18.65.216.36"],
    "nikke-jp.com": ["175.99.198.179", "43.174.75.53", "43.152.182.96"],
    "nikke-kr.com": ["175.99.198.179", "43.174.12.42", "43.152.182.96"],
    "nikke-en.com": ["175.99.198.179", "43.132.65.38", "43.152.182.96"],
    "cos-dev.nikke-kr.com": ["43.174.196.205"],
    "jp-lobby.nikke-kr.com": ["43.175.163.11", "43.152.186.163"],
    "jp-match.nikke-kr.com": ["43.175.163.11", "43.152.43.101"],
    "us-lobby.nikke-kr.com": ["43.152.186.225"],
    "us-match.nikke-kr.com": ["43.152.186.225"],
}
for d in DOMAINS:
    SEEDS.setdefault(d, []).append("43.175.163.11")

DOH = [
    ("alidns", "https://dns.alidns.com/resolve?name={}&type=1"),
    ("dnspod", "https://doh.pub/dns-query?name={}&type=A"),
    ("google", "https://dns.google/resolve?name={}&type=A"),
]

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def system_ips(domain):
    try:
        return sorted({ai[4][0] for ai in socket.getaddrinfo(domain, 443, socket.AF_INET)})
    except Exception:
        return []


def doh_ips(domain):
    out = []
    for name, tpl in DOH:
        try:
            req = urllib.request.Request(tpl.format(domain), headers={"Accept": "application/dns-json"})
            raw = urllib.request.urlopen(req, timeout=6, context=ctx).read()
            data = json.loads(raw)
            for ans in data.get("Answer", []):
                ip = ans.get("data", "")
                if ans.get("type") in (1, "1") and ip.count(".") == 3:
                    out.append((name, ip))
        except Exception:
            continue
    return out


def tcp_ms(ip, port=443):
    best = None
    for _ in range(ATTEMPTS):
        s = None
        t0 = time.perf_counter()
        try:
            s = socket.create_connection((ip, port), timeout=TIMEOUT)
            dt = int((time.perf_counter() - t0) * 1000)
            if best is None or dt < best:
                best = dt
        except Exception:
            pass
        finally:
            if s:
                s.close()
    return best


def cert_names(ip, domain):
    """TLS 握手并返回证书里的域名列表（不校验证书链）。"""
    s = None
    try:
        raw = socket.create_connection((ip, 443), timeout=3)
        s = ctx.wrap_socket(raw, server_hostname=domain)
        der = s.getpeercert(binary_form=True)
    except Exception:
        return None
    finally:
        if s:
            s.close()
    try:
        pem = ssl.DER_cert_to_PEM_cert(der)
        import tempfile, os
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


def match(names, domain):
    if not names:
        return "no-tls"
    for n in names:
        if n == domain:
            return "match"
        if n.startswith("*.") and domain.split(".", 1)[1] == n[2:]:
            return "match"
    return "MISMATCH"


def main():
    print("== 收集候选 IP ==")
    cands = {}
    for d in DOMAINS:
        sysips = system_ips(d)
        doh = doh_ips(d)
        ips = list(dict.fromkeys(sysips + [ip for _, ip in doh] + SEEDS.get(d, [])))
        cands[d] = {"system": sysips, "doh": doh, "all": ips}
        print(f"  {d:28s} system={sysips} doh={[f'{n}:{i}' for n, i in doh]} seeds={SEEDS.get(d, [])}")

    print("\n== 测延迟 (TCP 443, 3 次取最小) ==")
    jobs = [(d, ip) for d, v in cands.items() for ip in v["all"]]
    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = {ex.submit(tcp_ms, ip): (d, ip) for d, ip in jobs}
        res = {}
        for f in futs:
            d, ip = futs[f]
            res[(d, ip)] = f.result()

    for d in DOMAINS:
        rows = sorted(((ms, ip) for (dd, ip), ms in res.items() if dd == d),
                      key=lambda x: (x[0] is None, x[0] if x[0] is not None else 99999))
        print(f"  {d}")
        for ms, ip in rows:
            tag = ""
            if ip in cands[d]["system"]:
                tag = " (当前DNS)"
            print(f"     {ip:16s} {('%4dms' % ms) if ms is not None else '  fail'}  {tag}")

    print("\n== 校验最优项的证书 ==")
    picks = []
    for d in DOMAINS:
        rows = [(ms, ip) for (dd, ip), ms in res.items() if dd == d and ms is not None]
        rows.sort()
        chosen = None
        for ms, ip in rows[:4]:
            names = cert_names(ip, d)
            m = match(names, d)
            print(f"  {d:28s} {ip:16s} {ms:4d}ms  {m}  {names[:3]}")
            if m == "match" and chosen is None:
                chosen = {"domain": d, "ip": ip, "ms": ms, "cert": m,
                          "same_as_dns": ip in cands[d]["system"]}
        if chosen is None and rows:
            ms, ip = rows[0]
            chosen = {"domain": d, "ip": ip, "ms": ms, "cert": "unverified", "same_as_dns": ip in cands[d]["system"]}
            print(f"  {d:28s} -> 无证书匹配项，退回最低延迟 {ip}")
        picks.append(chosen)

    out = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "picks": picks,
           "details": {f"{d}|{ip}": ms for (d, ip), ms in res.items()}}
    import os
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "nikke-result.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    print("\n== 结论 ==")
    for p in picks:
        if p:
            print(f"  {p['domain']:28s} {p['ip']:16s} {p['ms']:4d}ms  {p['cert']}  同DNS={p['same_as_dns']}")


if __name__ == "__main__":
    main()
