"""Exercise the installed UI and route a fresh connection to a local SOCKS fixture."""
import os
import socket
import subprocess
import sys
import threading
import tempfile
from unittest.mock import patch
import chrome_profiles as chrome
import discovery
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from main import QApplication, ProxyManager
import windows_routing as routing

app = QApplication([])
window = ProxyManager()
window.show()
app.processEvents()
assert window.isVisible() and not window.windowIcon().isNull()
window.close()

with tempfile.TemporaryDirectory() as temp, patch.object(chrome, "root", return_value=Path(temp)), patch.object(chrome, "require_closed"):
    chrome.write_json(Path(temp) / "Local State", {"profile": {"info_cache": {"Default": {}, "Profile 1": {}}}})
    for key in ("Default", "Profile 1"):
        (Path(temp) / key).mkdir()
        chrome.write_json(Path(temp) / key / "Preferences", {"test": 1})
    chrome.prepare(["Default"], "127.0.0.1", 10808)()
    assert "Default" in chrome.managed()
    assert "proxy" not in (Path(temp) / "Profile 1/Preferences").read_text()
    chrome.prepare([], "", 0)()
    assert not chrome.managed()


def accept_test_connection(server):
    with server.accept()[0] as client, client.makefile("rb") as stream:
        client.settimeout(15)
        assert stream.read(1) == b"\x05"
        stream.read(stream.read(1)[0])
        client.sendall(b"\x05\x00")
        assert stream.read(4) == bytes([5, 1, 0, 1])
        assert socket.inet_ntoa(stream.read(4)) == "192.0.2.1"
        stream.read(2)
        client.sendall(bytes([5, 0, 0, 1, 0, 0, 0, 0, 0, 0]) + b"proxy-ok")


with socket.socket() as listener:
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    listener.settimeout(20)
    server = threading.Thread(target=accept_test_connection, args=(listener,), daemon=True)
    server.start()
    with patch.object(discovery, "listeners", return_value=[("127.0.0.1", listener.getsockname()[1], "xray.exe")]), patch.object(discovery, "available", return_value=True):
        assert listener.getsockname() in discovery.find()
    try:
        routing.apply("127.0.0.1", listener.getsockname()[1], [str(Path(sys.executable).resolve())])
        assert routing.state() == "active"
        child = subprocess.check_output([sys.executable, "-c",
            "import socket; s=socket.create_connection(('192.0.2.1',80),10); s.sendall(b'x'); print(s.recv(8).decode())"])
        assert child.strip() == b"proxy-ok"
    finally:
        routing.stop()
    assert routing.state() == "inactive"
