"""Manage only the proxy preference in existing, closed Chrome profiles."""
import json
import os
import sys
import tempfile
from pathlib import Path


def root():
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data"
    base = os.getenv("CHROME_CONFIG_HOME") or os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(os.getenv("CHROME_USER_DATA_DIR") or Path(base) / "google-chrome")


def profiles():
    state = root() / "Local State"
    if not state.exists():
        return {}
    cache = json.loads(state.read_text(encoding="utf-8"))["profile"]["info_cache"]
    return {key: (info.get("name") or key, info.get("user_name") or key)
            for key, info in cache.items()
            if key and Path(key).name == key and key != ".." and
            (root() / key / "Preferences").is_file()}


def is_chrome(path):
    return Path(path).name.lower() in {"chrome.exe", "chrome", "google-chrome-stable", "google-chrome"}


def require_closed():
    if sys.platform == "win32":
        import psutil
        busy = any(p.info["name"] and p.info["name"].lower() == "chrome.exe"
                   for p in psutil.process_iter(["name"]))
    else:
        busy = os.path.lexists(root() / "SingletonLock")
    if busy:
        raise ValueError("Exit Chrome completely using its menu, then try again. Your profile settings have not been changed.")


def write_json(path, data):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, allow_nan=False)
    try:
        os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)


def manifest():
    return root() / "Proxy Manager settings.json"


def managed():
    path = manifest()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def prepare(selected, host, port):
    previous = managed()
    if not previous and not selected:
        return lambda: None
    known = profiles()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    target = {"mode": "fixed_servers", "server": f"socks5://{host}:{port}"}
    updated = {}
    changes = {}
    for key in sorted(set(previous) | set(selected)):
        if key not in known:
            if key in selected:
                raise ValueError("Chrome profile missing. Refresh the application list.")
            continue
        path = root() / key / "Preferences"
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Chrome profile is a symbolic link. Cannot update it safely.")
        prefs = json.loads(path.read_text(encoding="utf-8"))
        before = {k: prefs[k] for k in ("proxy",) if k in prefs}
        original = previous[key]["original"] if key in previous else before
        if key in previous and before != {"proxy": previous[key]["applied"]} and before != original:
            raise ValueError(f"Chrome proxy settings changed outside Proxy Manager for {key}. Check Chrome settings.")
        if key in selected:
            updated[key] = {"original": original, "applied": target}
        after = {"proxy": target} if key in selected else original
        if before != after:
            changes[path] = (prefs, before, after)
    if changes:
        require_closed()

    def commit():
        if changes:
            require_closed()
        written = []
        try:
            for path, (prefs, before, after) in changes.items():
                current = json.loads(path.read_text(encoding="utf-8"))
                if current != prefs:
                    raise ValueError("Chrome preferences changed. Close Chrome and try again.")
                current.pop("proxy", None)
                current.update(after)
                write_json(path, current)
                written.append(path)
            if updated != previous:
                write_json(manifest(), updated)
        except Exception:
            for path in written:
                write_json(path, changes[path][0])
            raise
    return commit
