"""Exercise the installed UI and route a fresh connection to a local SOCKS fixture."""
import os
import socket
import subprocess
import sys
import threading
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
    try:
        routing.apply("127.0.0.1", listener.getsockname()[1], [str(Path(sys.executable).resolve())])
        assert routing.state() == "active"
        child = subprocess.check_output([sys.executable, "-c",
            "import socket; s=socket.create_connection(('192.0.2.1',80),10); s.sendall(b'x'); print(s.recv(8).decode())"])
        assert child.strip() == b"proxy-ok"
    finally:
        routing.stop()
    assert routing.state() == "inactive"
