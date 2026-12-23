"""Launch isolated Chrome sessions for user-labelled Gmail accounts."""
from contextlib import closing
import hashlib
import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path


def data_root():
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "Proxy Manager" / "gmail"
    return Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "proxy-manager/gmail"


def accounts():
    db = data_root() / "accounts.sqlite"
    if not db.exists():
        return {}
    with closing(sqlite3.connect(db)) as conn:
        return dict(conn.execute("SELECT email, proxy FROM accounts ORDER BY email"))


def remember(email, proxy):
    root = data_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(root / "accounts.sqlite")) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS accounts (email TEXT PRIMARY KEY, proxy INTEGER NOT NULL)")
        conn.execute("INSERT OR REPLACE INTO accounts VALUES (?, ?)", (email, int(proxy)))


def profile(email):
    if not re.fullmatch(r"[^\s@/]+@[^\s@/]+\.[^\s@/]+", email):
        raise ValueError("Enter the email address you will sign in with.")
    return data_root() / hashlib.sha256(email.encode()).hexdigest()


def browser():
    if sys.platform == "win32":
        candidates = [Path(os.environ[key]) / "Google/Chrome/Application/chrome.exe"
                      for key in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)") if key in os.environ]
    else:
        candidates = [shutil.which(name) for name in ("google-chrome-stable", "google-chrome", "chromium")]
    for path in candidates:
        if path and Path(path).is_file():
            return str(path)
    raise ValueError("Install Google Chrome to open a Gmail account.")


def is_browser(path):
    return Path(path).name.lower() in {"chrome.exe", "chrome", "google-chrome-stable", "google-chrome", "chromium"}


def browser_args():
    if sys.platform == "win32":
        import psutil
        for proc in psutil.process_iter(["name", "cmdline"]):
            if is_browser(proc.info["name"] or ""):
                yield proc.info["cmdline"] or []
    else:
        for proc in Path("/proc").glob("[0-9]*"):
            try:
                if proc.stat().st_uid == os.getuid() and is_browser((proc / "exe").readlink()):
                    yield os.fsdecode((proc / "cmdline").read_bytes()).split("\0")
            except OSError:
                continue


def command(email, proxy, host, port):
    folder = profile(email)
    flag = "--no-proxy-server"
    if proxy:
        host = host.strip().strip("[]")
        if not host or any(c.isspace() or c in "/?#@," for c in host):
            raise ValueError("Enter a valid SOCKS5 host in Local proxy.")
        if ":" in host:
            host = f"[{host}]"
        flag = f"--proxy-server=socks5://{host}:{port}"
    args = [browser(), f"--user-data-dir={folder}", flag, "--disable-background-mode", "--no-first-run"]
    for existing in browser_args():
        if args[1] in existing and not any(arg.startswith("--type=") for arg in existing) and flag not in existing:
            raise ValueError("Close all Chrome windows for this email, then open it again to change its connection.")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return args + ["https://mail.google.com/"]
