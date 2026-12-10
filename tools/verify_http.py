# -*- coding: utf-8 -*-
"""对候选 (域名, IP) 做真实 HTTPS 请求验证：TLS 握手 + GET /，打印状态码与证书 SAN。
避免"TCP 能连但根本不是这个服务"的误判。
"""
import socket
import ssl
import time
import tempfile
import os

PAIRS = [
    ("nikke-jp.com", "43.174.12.42"),
    ("nikke-kr.com", "43.174.12.42"),
    ("nikke-en.com", "43.174.12.42"),
    ("cloud.nikke-kr.com", "43.174.12.42"),
    ("nikke-jp.com", "43.132.85.192"),
    ("cloud.nikke-kr.com", "18.65.214.31"),
    ("jp-lobby.nikke-kr.com", "43.174.250.69"),
    ("jp-match.nikke-kr.com", "43.174.250.69"),
    ("cos-dev.nikke-kr.com", "43.174.196.205"),
    ("us-lobby.nikke-kr.com", "43.174.196.205"),
    ("us-lobby.nikke-kr.com", "43.152.186.225"),
]

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def sans(der):
    pem = ssl.DER_cert_to_PEM_cert(der)
    fd, path = tempfile.mkstemp(suffix=".pem")
    os.write(fd, pem.encode())
    os.close(fd)
    info = ssl._ssl._test_decode_cert(path)
    os.unlink(path)
    return [v for k, v in info.get("subjectAltName", ()) if k == "DNS"]


def probe(domain, ip):
    result = {"domain": domain, "ip": ip}
    s = None
    try:
        t0 = time.perf_counter()
        raw = socket.create_connection((ip, 443), timeout=4)
        s = ctx.wrap_socket(raw, server_hostname=domain)
        result["tls_ms"] = int((time.perf_counter() - t0) * 1000)
        result["sans"] = sans(s.getpeercert(binary_form=True))
        req = f"GET / HTTP/1.1\r\nHost: {domain}\r\nUser-Agent: nikke-hosts-probe\r\nConnection: close\r\n\r\n"
        t1 = time.perf_counter()
        s.sendall(req.encode())
        data = s.recv(600)
        result["http_ms"] = int((time.perf_counter() - t1) * 1000)
        head = data.split(b"\r\n\r\n")[0].decode("latin1")
        result["status"] = head.split("\r\n")[0]
        result["headers"] = [l for l in head.split("\r\n")[1:] if l.lower().startswith(("server:", "content-type:"))][:2]
    except Exception as e:
        result["error"] = f"{type(e).__name__}: {e}"
    finally:
        if s:
            s.close()
    return result


for d, ip in PAIRS:
    r = probe(d, ip)
    print(f"\n{d} @ {ip}")
    if "error" in r:
        print("   ERROR:", r["error"])
        continue
    print(f"   TLS {r['tls_ms']}ms 首包 {r['http_ms']}ms")
    print("   状态:", r.get("status"))
    print("   头:", r.get("headers"))
    print("   SAN:", r.get("sans"))
