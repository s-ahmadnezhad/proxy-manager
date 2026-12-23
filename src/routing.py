import configparser
import json
import os
import shlex
import shutil
import socket
import subprocess
from pathlib import Path

UNIT = f"proxy-manager-{os.getuid()}.service"
LEGACY = {"chrome": "/opt/google/chrome/chrome", "antigravity": "/usr/bin/antigravity",
          "chatgpt": "/usr/lib/chatgpt/ChatGPT", "telegram": "/usr/bin/Telegram"}
WRAPPERS = {"google-chrome-stable": "/opt/google/chrome/chrome",
            "google-chrome": "/opt/google/chrome/chrome",
            "code": "/usr/share/code/code", "chatgpt": "/usr/lib/chatgpt/ChatGPT", "firefox": "/usr/lib/firefox/firefox"}


def native(path):
    try:
        path = Path(path).resolve(strict=True)
        if path.is_file() and os.access(path, os.X_OK):
            with path.open("rb") as stream:
                if stream.read(4) == b"\x7fELF":
                    return str(path)
    except (OSError, RuntimeError):
        pass


def applications():
    apps = {}
    roots = [os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share",
             *(os.getenv("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
    for root in reversed(roots):
        for entry in (Path(root) / "applications").glob("*.desktop"):
            if entry.name == "proxy-manager.desktop":
                continue
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                parser.read(entry, encoding="utf-8")
                group = parser["Desktop Entry"]
                if group.get("Type") != "Application" or group.getboolean("NoDisplay", False) or group.getboolean("Hidden", False):
                    continue
                command = shlex.split(group["Exec"])[0]
                path = native(WRAPPERS.get(Path(command).name) or shutil.which(command) or command)
                if path:
                    apps[path] = group["Name"]
            except (KeyError, ValueError, IndexError, OSError, configparser.Error):
                continue
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid == os.getuid():
                path = native(proc / "exe")
                if path:
                    apps.setdefault(path, Path(path).name)
        except OSError:
            continue
    return apps


def profiles(host, port, paths):
    address = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)[0][4][0]
    return {
        "inbounds": [{"type": "tun", "interface_name": "pm-tun0",
                      "address": ["172.29.255.1/30", "fd73:706d::1/126"],
                      "auto_route": True, "stack": "system"}],
        "outbounds": [{"type": "direct", "tag": "direct"},
                      {"type": "socks", "tag": "selected", "server": address,
                       "server_port": port, "version": "5"}],
        "route": {"auto_detect_interface": True, "final": "direct",
                  "rules": [{"process_path": sorted(paths), "user_id": [os.getuid()],
                             "action": "route", "outbound": "selected"}] if paths else []}
    }


def run(args, **kwargs):
    result = subprocess.run(args, text=True, capture_output=True, **kwargs)
    if result.returncode:
        raise ValueError(result.stderr.strip() or result.stdout.strip() or "Command failed")
    return result.stdout.strip()


def state():
    return run(["systemctl", "show", UNIT, "--property=ActiveState", "--value"])


def stop():
    if state() != "inactive":
        run(["systemctl", "stop", UNIT])


def apply(host, port, paths):
    if not paths:
        stop()
        return
    binary = "/usr/bin/sing-box"
    if not Path(binary).is_file():
        raise ValueError("Install the routing backend: sudo pacman -S sing-box")
    config = json.dumps(profiles(host, port, paths))
    run([binary, "check", "-c", "/dev/stdin"], input=config)
    credential = config.replace("\\", "\\\\")
    stop()
    run(["systemd-run", "--collect", "--unit", UNIT, "--service-type=exec",
         "-p", "SetCredential=route.json:" + credential,
         binary, "run", "-c", "${CREDENTIALS_DIRECTORY}/route.json"])
