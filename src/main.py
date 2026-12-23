import json
import os
import socket
import sqlite3
import subprocess

import gmail
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QProcess
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFrame, QApplication, QFileDialog, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

ROOT = Path(__file__).resolve().parents[1]
if sys.platform == "win32":
    import windows_routing as routing
    CONFIG = Path(os.environ["LOCALAPPDATA"]) / "Proxy Manager/settings.json"
    CURL = str(Path(os.environ["SystemRoot"]) / "System32/curl.exe")
else:
    import routing
    CONFIG = ROOT / "config/settings.json"
    CURL = "/usr/bin/curl"
CHECKED = Qt.CheckState.Checked
PATH = Qt.ItemDataRole.UserRole


class ProxyManager(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Proxy Manager")
        self.resize(760, 720)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setWindowIcon(QIcon(str(ROOT / "assets/proxy-icon.png")))
        root = QWidget()
        root.setObjectName("page")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        header = QHBoxLayout()
        title = QLabel("Proxy Manager")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()
        self.status = QLabel()
        self.status.setObjectName("status")
        header.addWidget(self.status)
        layout.addLayout(header)

        def card():
            frame = QFrame()
            frame.setObjectName("card")
            body = QVBoxLayout(frame)
            body.setContentsMargins(16, 14, 16, 14)
            body.setSpacing(10)
            layout.addWidget(frame)
            return body

        try:
            settings = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
            if not isinstance(settings, dict):
                raise ValueError("Expected a settings object")
            self.host = QLineEdit(str(settings.get("host", "127.0.0.1")))
            self.port = QSpinBox()
            self.port.setRange(1, 65535)
            self.port.setValue(int(settings.get("port", 10808)))
            selected = {str(Path(routing.LEGACY.get(key, key)).resolve())
                        for key, enabled in settings.get("apps", {}).items() if enabled}
        except (ValueError, TypeError, AttributeError, OSError) as error:
            QMessageBox.warning(self, "Settings could not be loaded", f"Starting with default settings.\n{error}")
            self.host = QLineEdit("127.0.0.1")
            self.port = QSpinBox()
            self.port.setRange(1, 65535)
            self.port.setValue(10808)
            selected = set()

        connection = card()
        heading = QLabel("Local proxy")
        heading.setObjectName("section")
        connection.addWidget(heading)
        note = QLabel("Keep v2rayN connected with TUN off and the system proxy cleared.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        connection.addWidget(note)
        endpoint = QHBoxLayout()
        self.host.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        endpoint.addWidget(QLabel("Host"))
        endpoint.addWidget(self.host, 1)
        endpoint.addWidget(QLabel("Port"))
        endpoint.addWidget(self.port)
        endpoint.addWidget(self.button("Test connection", self.test))
        self.speed_button = self.button("Test speed", self.test_speed)
        self.speed_button.setToolTip("Download 5 MB from Cloudflare through the configured SOCKS5 proxy.")
        endpoint.addWidget(self.speed_button)
        self.speed = QProcess(self)
        self.speed.finished.connect(self.speed_finished)
        self.speed.errorOccurred.connect(self.speed_error)
        connection.addLayout(endpoint)
        self.speed_result = QLabel()
        self.speed_result.setWordWrap(True)
        self.speed_result.hide()
        connection.addWidget(self.speed_result)

        accounts_row = QHBoxLayout()
        accounts_title = QLabel("Gmail accounts")
        accounts_title.setObjectName("section")
        accounts_row.addWidget(accounts_title)
        accounts_row.addStretch()
        accounts_row.addWidget(self.button("Open an account…", self.open_account))
        layout.addLayout(accounts_row)

        apps = card()
        layout.setStretchFactor(apps.parentWidget(), 1)
        row = QHBoxLayout()
        heading = QLabel("Applications")
        heading.setObjectName("section")
        row.addWidget(heading)
        self.count = QLabel()
        self.count.setObjectName("muted")
        row.addWidget(self.count)
        row.addStretch()
        row.addWidget(self.button("Add executable…", self.choose))
        row.addWidget(self.button("Refresh", self.refresh))
        apps.addLayout(row)
        search = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setClearButtonEnabled(True)
        self.filter.setPlaceholderText("Search by name or executable path…")
        search.addWidget(self.filter, 1)
        self.only_selected = QCheckBox("Selected only")
        search.addWidget(self.only_selected)
        apps.addLayout(search)
        self.apps = QListWidget()
        self.apps.setAlternatingRowColors(True)
        self.apps.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        apps.addWidget(self.apps)
        self.empty = QLabel("No matching applications.")
        apps.addWidget(self.empty)
        self.items = {}
        self.refresh()
        for path in selected:
            self.add(path).setCheckState(CHECKED)
        self.filter.textChanged.connect(self.filter_list)
        self.only_selected.toggled.connect(self.filter_list)
        self.apps.itemChanged.connect(self.filter_list)
        self.filter_list()

        actions = QHBoxLayout()
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        actions.addWidget(self.feedback, 1)
        self.power = self.button("Turn routing on", self.toggle_power)
        header.addWidget(self.power)
        apply = self.button("Save selection", self.apply)
        apply.setObjectName("primary")
        actions.addWidget(apply)
        layout.addLayout(actions)
        self.update_status()

        self.discovery = QTimer(self)
        self.discovery.timeout.connect(self.refresh)
        self.discovery.start(30000)

    def toggle_power(self):
        if self.running:
            self.stop()
        else:
            self.apply(start=True)

    def open_account(self):
        try:
            saved = gmail.accounts()
        except (OSError, sqlite3.Error) as error:
            self.error("Could not load Gmail accounts", "Check access to your application data folder.", error)
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Gmail accounts")
        dialog.setMinimumWidth(410)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Choose an email or enter a new one"))
        email = QComboBox()
        email.setEditable(True)
        email.addItems(saved)
        email.lineEdit().setPlaceholderText("name@gmail.com")
        layout.addWidget(email)
        proxy = QCheckBox("Use the local proxy for this account")
        email.currentTextChanged.connect(lambda value: proxy.setChecked(bool(saved.get(value.strip().casefold(), True))))
        proxy.setChecked(bool(saved.get(email.currentText(), True)))
        layout.addWidget(proxy)
        note = QLabel("Sign in with this email the first time. Every tab opened in its Chrome window uses the same connection. Keep v2rayN connected for proxied accounts.")
        note.setWordWrap(True)
        layout.addWidget(note)

        def launch():
            address = email.currentText().strip().casefold()
            try:
                use_proxy = proxy.isChecked()
                args = gmail.command(address, use_proxy, self.host.text(), self.port.value())
                if not use_proxy and routing.state() == "active":
                    settings = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
                    if any(gmail.is_browser(p) and enabled for p, enabled in settings.get("apps", {}).items()):
                        raise ValueError("Uncheck Chrome in Applications and click Save selection before opening a direct account.")
                if use_proxy:
                    self.verify()
                gmail.remember(address, use_proxy)
                subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except (OSError, ValueError, sqlite3.Error) as error:
                QMessageBox.warning(dialog, "Could not open Gmail", str(error))
                return
            dialog.accept()

        layout.addWidget(self.button("Open Gmail", launch))
        dialog.exec()

    def test_speed(self):
        host = self.host.text().strip()
        if not host or any(c in host for c in "/?#@"):
            self.error("Invalid proxy host", "Enter a hostname or IP address.", host)
            return
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        self.speed_button.setEnabled(False)
        self.speed_result.show()
        self.speed_result.setText("Measuring proxy download speed…")
        self.speed.start(CURL, [
            "--disable", "--silent", "--show-error", "--fail", "--max-time", "45",
            "--connect-timeout", "8", "--noproxy", "", "--proxy",
            f"socks5h://{host}:{self.port.value()}", "--output", os.devnull,
            "--write-out", "%{size_download} %{speed_download}",
            "https://speed.cloudflare.com/__down?bytes=5000000",
        ])

    def speed_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.speed_result.setText("Speed test unavailable. Install curl and try again.")
            self.speed_button.setEnabled(True)

    def speed_finished(self, code, status):
        self.speed_button.setEnabled(True)
        try:
            size, rate = map(float, bytes(self.speed.readAllStandardOutput()).split())
            if code or size != 5_000_000:
                raise ValueError
        except ValueError:
            detail = bytes(self.speed.readAllStandardError()).decode(errors="replace").strip()
            self.speed_result.setText("Download failed. " + (detail or "Cloudflare did not return the full test file."))
            return
        self.speed_result.setText(f"Proxy download: {rate * 8 / 1_000_000:.2f} Mbps  ·  5 MB")

    def closeEvent(self, event):
        if self.speed.state() != QProcess.ProcessState.NotRunning:
            self.speed.kill()
            self.speed.waitForFinished(1000)
        super().closeEvent(event)

    def button(self, label, callback):
        button = QPushButton(label)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(callback)
        return button

    def error(self, title, advice, error):
        details = str(error)
        if "sing-box" in details and "pacman" in details:
            advice = "Install the routing service with sudo pacman -S sing-box."
        elif any(word in details.lower() for word in ("access denied", "not authorized", "authentication")):
            advice = "Try again and approve the system authorization prompt."
        self.feedback.setText(title)
        box = QMessageBox(QMessageBox.Icon.Warning, title, advice, parent=self)
        box.setDetailedText(details)
        box.exec()

    def add(self, path, name=None):
        if path not in self.items:
            item = QListWidgetItem(f"{name or Path(path).name}\n{path}", self.apps)
            item.setData(PATH, path)
            item.setToolTip(path)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.items[path] = item
        return self.items[path]

    def refresh(self):
        discovered = routing.applications()
        for path in list(self.items):
            if path not in discovered and not Path(path).exists() and self.items[path].checkState() != CHECKED:
                self.apps.takeItem(self.apps.row(self.items.pop(path)))
        for path, name in discovered.items():
            self.add(path, name)
        self.apps.sortItems()
        self.filter_list()

    def filter_list(self):
        selected = 0
        visible = 0
        for item in self.items.values():
            checked = item.checkState() == CHECKED
            selected += checked
            show = (checked or not self.only_selected.isChecked()) and self.filter.text().casefold() in item.text().casefold()
            item.setHidden(not show)
            visible += show
        self.count.setText(f"{selected} selected")
        self.empty.setVisible(visible == 0)

    def choose(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Select an application executable")
        if filename:
            path = routing.native(filename)
            if path:
                self.filter.clear()
                item = self.add(path)
                item.setCheckState(CHECKED)
                self.apps.scrollToItem(item)
            else:
                QMessageBox.warning(self, "Unsupported file", "Select the native executable used by the application.")

    def verify(self):
        if not self.host.text().strip():
            raise ValueError("Enter the proxy host.")
        with socket.create_connection((self.host.text().strip(), self.port.value()), timeout=3) as sock:
            sock.sendall(b"\x05\x01\x00")
            with sock.makefile("rb") as stream:
                if stream.read(2) != b"\x05\x00":
                    raise ValueError("Expected a SOCKS5 listener without authentication.")

    def test(self):
        try:
            self.verify()
            self.feedback.setText("SOCKS5 connection successful.")
        except (ValueError, OSError) as error:
            self.error("Could not connect to the proxy", "Check that v2rayN is running and verify the SOCKS5 host and port.", error)

    def apply(self, checked=False, *, start=False):
        host, port = self.host.text().strip(), self.port.value()
        paths = sorted(p for p, item in self.items.items() if item.checkState() == CHECKED)
        if any(gmail.is_browser(p) for p in paths):
            try:
                if any(not proxied for proxied in gmail.accounts().values()):
                    self.feedback.setText("Uncheck Chrome to keep your direct Gmail accounts direct. Use Open an account to change their connection.")
                    return
            except (OSError, sqlite3.Error) as error:
                self.error("Could not read Gmail settings", "Check the account data folder.", error)
                return
        if start and not paths:
            self.feedback.setText("Select at least one application to turn routing on.")
            return
        try:
            if paths and (start or self.running):
                try:
                    self.verify()
                except (ValueError, OSError) as error:
                    self.error("Could not connect to the proxy", "Check the local host and port shown in v2rayN.", error)
                    return
            if start or self.running:
                routing.apply(host, port, paths)
        except (ValueError, OSError) as error:
            self.error("Could not start routing", "Open Details to see the service error.", error)
            self.update_status()
            return
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", dir=CONFIG.parent, delete=False) as out:
                json.dump({"host": host, "port": port, "apps": dict.fromkeys(paths, True)}, out, indent=2)
            os.replace(out.name, CONFIG)
        except (ValueError, OSError) as error:
            self.error("Could not save your selection", "Check write access to the config directory.", error)
        else:
            self.feedback.setText("Selection saved.")
        self.update_status()
        QTimer.singleShot(1500, self.update_status)

    def stop(self):
        try:
            routing.stop()
            self.feedback.setText("Routing stopped.")
        except (ValueError, OSError) as error:
            self.error("Could not stop routing", "Open Details to see the system error.", error)
        self.update_status()

    def update_status(self):
        try:
            state = routing.state()
            labels = {"active": "Routing on", "inactive": "Routing off", "failed": "Service failed",
                      "activating": "Starting…", "deactivating": "Stopping…"}
            self.status.setText(labels.get(state, state))
            self.status.setToolTip(str(routing.LOG) if sys.platform == "win32" else f"journalctl -u {routing.UNIT}")
        except (ValueError, OSError) as error:
            state = "unknown"
            self.status.setText("Status unavailable")
            self.status.setToolTip(str(error))
        self.running = state == "active"
        self.power.setText("Turn routing off" if self.running else "Turn routing on")
        self.power.setEnabled(state in {"active", "inactive", "failed"})
        self.status.setProperty("active", state == "active")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setDesktopFileName("proxy-manager")
    app.setStyle("Fusion")
    app.setStyleSheet((ROOT / "assets/style.qss").read_text())
    window = ProxyManager()
    window.show()
    sys.exit(app.exec())
