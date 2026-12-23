"""Per-application Windows TUN routing for the bundled x64 desktop build."""
import base64
import ctypes
import ipaddress
import json
import os
import socket
import subprocess
import sys
import time
import winreg
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine" / "sing-box.exe"
RUNTIME = ROOT / "engine" / "state"
PROFILE = RUNTIME / "routing.json"
PID = RUNTIME / "process.json"
ERROR = RUNTIME / "last-error.txt"
LOG = RUNTIME / "routing.log"
LEGACY = {}


def native(filename):
    path = Path(filename)
    if path.suffix.lower() == ".exe" and path.is_file():
        return str(path.resolve())


def applications():
    found = {}
    registry = r"Software\Microsoft\Windows\CurrentVersion\App Paths"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, registry, 0, winreg.KEY_READ | view) as key:
                    for index in range(winreg.QueryInfoKey(key)[0]):
                        name = winreg.EnumKey(key, index)
                        try:
                            value = winreg.QueryValue(key, name)
                            path = native(os.path.expandvars(value.strip('"')))
                            if path:
                                found[path] = Path(path).stem
                        except (OSError, ValueError):
                            continue
            except OSError:
                continue
    for process in psutil.process_iter(["exe"]):
        try:
            path = native(process.info["exe"] or "")
            if path:
                found.setdefault(path, Path(path).stem)
        except (OSError, psutil.Error):
            continue
    return found


def engine_process():
    if not PID.exists():
        return None
    record = json.loads(PID.read_text())
    try:
        process = psutil.Process(record["pid"])
        if process.create_time() == record["created"] and Path(process.exe()) == ENGINE:
            return process
    except psutil.NoSuchProcess:
        pass
    return None


def state():
    try:
        return "active" if engine_process() else "inactive"
    except psutil.Error as error:
        raise OSError(str(error)) from error


def request(action, settings=None):
    payload = base64.b64encode(json.dumps(settings).encode()).decode()
    args = subprocess.list2cmdline([str(Path(__file__).resolve()), action, payload])
    if len(args) > 30000:
        raise ValueError("The selection is too large for a Windows launch request.")
    # Pass arguments directly to the installed interpreter via ShellExecuteEx.
    from ctypes import wintypes as w

    class ExecuteInfo(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("mask", w.ULONG), ("window", w.HWND),
                    ("verb", w.LPCWSTR), ("file", w.LPCWSTR), ("args", w.LPCWSTR),
                    ("directory", w.LPCWSTR), ("show", ctypes.c_int), ("instance", w.HINSTANCE),
                    ("id_list", w.LPVOID), ("class_name", w.LPCWSTR), ("class_key", w.HKEY),
                    ("hot_key", w.DWORD), ("icon", w.HANDLE), ("process", w.HANDLE)]

    info = ExecuteInfo()
    info.size = ctypes.sizeof(info)
    info.mask = 0x40  # SEE_MASK_NOCLOSEPROCESS
    info.verb, info.file, info.args = "runas", sys.executable, args
    info.directory = str(ROOT)
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)):
        raise ctypes.WinError()
    kernel = ctypes.windll.kernel32
    handle = w.HANDLE(info.process)
    try:
        kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
        code = w.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
            raise ctypes.WinError()
        if code.value:
            raise ValueError(ERROR.read_text(encoding="utf-8") if ERROR.exists() else "Routing command failed.")
    finally:
        kernel.CloseHandle(handle)


def stop():
    request("stop")


def apply(host, port, paths):
    if paths:
        address = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)[0][4][0]
        request("start", {"host": address, "port": port, "apps": list(paths)})
    else:
        stop()


def stop_engine():
    process = engine_process()
    if process:
        process.terminate()
        process.wait(10)
    PID.unlink(missing_ok=True)


def change_engine(action, settings):
    if action == "stop":
        stop_engine()
        return
    if action != "start":
        raise ValueError("Unknown routing command")
    address = str(ipaddress.ip_address(settings["host"]))
    port = int(settings["port"])
    paths = settings["apps"]
    if not 1 <= port <= 65535 or not isinstance(paths, list) or not paths:
        raise ValueError("Invalid endpoint or empty selection.")
    if not all(isinstance(p, str) and Path(p).is_absolute() and Path(p).suffix.lower() == ".exe" for p in paths):
        raise ValueError("Select executable paths on this computer.")
    config = {
        "inbounds": [{"type": "tun", "interface_name": "ProxyManager", "auto_route": True,
                      "address": ["172.29.255.1/30", "fd73:706d::1/126"], "stack": "system"}],
        "outbounds": [{"type": "direct", "tag": "direct"},
                      {"type": "socks", "tag": "proxy", "version": "5", "server": address, "server_port": port}],
        "route": {"auto_detect_interface": True, "final": "direct",
                  "rules": [{"process_path": paths, "action": "route", "outbound": "proxy"}]},
    }
    candidate = RUNTIME / "next.json"
    candidate.write_text(json.dumps(config), encoding="utf-8")
    check = subprocess.run([ENGINE, "check", "-c", candidate], cwd=ENGINE.parent,
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if check.returncode:
        raise ValueError(check.stderr.decode(errors="replace"))
    stop_engine()
    candidate.replace(PROFILE)
    with LOG.open("wb") as stream:
        process = subprocess.Popen([ENGINE, "run", "-c", PROFILE], cwd=ENGINE.parent,
                                   stdin=subprocess.DEVNULL, stdout=stream, stderr=stream,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        created = psutil.Process(process.pid).create_time()
        time.sleep(1)
        if process.poll() is not None:
            raise ValueError(LOG.read_text(encoding="utf-8", errors="replace")[-2000:])
        temp = PID.with_suffix(".tmp")
        temp.write_text(json.dumps({"pid": process.pid, "created": created}))
        temp.replace(PID)
    except Exception:
        if process.poll() is None:
            process.terminate()
        raise


if __name__ == "__main__":
    import msvcrt

    RUNTIME.mkdir(exist_ok=True)
    try:
        with (RUNTIME / "control.lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            change_engine(sys.argv[1], json.loads(base64.b64decode(sys.argv[2])))
    except Exception as error:
        ERROR.write_text(str(error), encoding="utf-8")
        sys.exit(1)
