"""Find local SOCKS5 endpoints from proxy listeners and common client ports."""
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

PORTS = (10808, 7890, 7891, 1080, 2080, 20808, 1086, 1089, 1081, 9050, 9150)
CLIENTS = ("xray", "v2ray", "sing-box", "mihomo", "clash", "nekoray", "hiddify",
           "nekobox", "shadowsocks", "ss-local", "sslocal", "tor", "naiveproxy", "gost")


def listeners():
    if sys.platform == "win32":
        import psutil
        names = {p.pid: p.info["name"] or "" for p in psutil.process_iter(["name"])}
        try:
            for conn in psutil.net_connections(kind="tcp"):
                if conn.status == psutil.CONN_LISTEN:
                    yield conn.laddr.ip, conn.laddr.port, names.get(conn.pid, "")
        except psutil.Error:
            return
    else:
        try:
            rows = subprocess.run(["ss", "-Hlnpt"], capture_output=True, text=True, timeout=2).stdout
        except (OSError, subprocess.TimeoutExpired):
            return
        for line in rows.splitlines():
            fields = line.split()
            if len(fields) >= 5:
                host, _, port = fields[3].rpartition(":")
                if port.isdecimal():
                    yield host.strip("[]"), int(port), line.partition('"')[2].partition('"')[0]


def verify(host, port, timeout=3):
    if not host:
        raise ValueError("Enter the proxy host.")
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.sendall(b"\x05\x01\x00")
        with sock.makefile("rb") as stream:
            if stream.read(2) != b"\x05\x00":
                raise ValueError("Expected SOCKS5 without authentication.")


def available(endpoint):
    try:
        verify(*endpoint, timeout=0.5)
        return True
    except (OSError, ValueError):
        return False


def find():
    candidates = {("127.0.0.1", port): "" for port in PORTS}
    for host, port, name in listeners():
        if port not in PORTS and not name.lower().startswith(CLIENTS):
            continue
        if host in ("::", "*", "0.0.0.0"):
            host = "::1" if host == "::" else "127.0.0.1"
        if host in ("127.0.0.1", "::1"):
            candidates[host, port] = name
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = pool.map(available, candidates)
        return {key: candidates[key] for key, ok in zip(candidates, results) if ok}
