import json
import os
import discovery
import chrome_profiles as chrome
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QProcess
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QInputDialog, QFrame, QApplication, QFileDialog, QHBoxLayout,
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
            self.saved_profiles = set(settings.get("chrome_profiles", []))
            selected = {str(Path(routing.LEGACY.get(key, key)).resolve())
                        for key, enabled in settings.get("apps", {}).items() if enabled}
        except (ValueError, TypeError, AttributeError, OSError) as error:
            QMessageBox.warning(self, "Settings could not be loaded", f"Starting with default settings.\n{error}")
            self.host = QLineEdit("127.0.0.1")
            self.port = QSpinBox()
            self.port.setRange(1, 65535)
            self.port.setValue(10808)
            settings = {}
            selected = set()
            self.saved_profiles = set()

        connection = card()
        heading = QLabel("Local proxy")
        heading.setObjectName("section")
        connection.addWidget(heading)
        note = QLabel("Connect a SOCKS5 or mixed proxy client. Disable its TUN and system proxy.")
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
        detection = QHBoxLayout()
        self.auto = QCheckBox("Auto-detect local SOCKS5")
        self.auto.setChecked(settings.get("auto_detect", self.host.text() in ("127.0.0.1", "localhost", "::1")))
        self.host.textEdited.connect(lambda: self.auto.setChecked(False))
        self.port.valueChanged.connect(lambda: self.auto.setChecked(False))
        detection.addWidget(self.auto)
        detection.addStretch()
        detection.addWidget(self.button("Detect now", lambda: self.detect(prompt=True)))
        connection.addLayout(detection)
        self.speed_result = QLabel()
        self.speed_result.setWordWrap(True)
        self.speed_result.hide()
        connection.addWidget(self.speed_result)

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
        hint = QLabel("Search Chrome or an email. Exit Chrome before changing profile routing.")
        hint.setObjectName("muted")
        apps.addWidget(hint)
        self.apps = QListWidget()
        self.apps.setAlternatingRowColors(True)
        self.apps.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        apps.addWidget(self.apps)
        self.empty = QLabel("No matching applications.")
        apps.addWidget(self.empty)
        self.items = {}
        self.profile_items = {}
        self.refresh()
        for path in selected:
            self.add(path).setCheckState(CHECKED)
        self.filter.textChanged.connect(self.filter_list)
        self.only_selected.toggled.connect(self.filter_list)
        self.apps.itemChanged.connect(self.selection_changed)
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
        if self.auto.isChecked():
            QTimer.singleShot(100, self.detect)

    def toggle_power(self):
        if self.running:
            self.stop()
        else:
            self.apply(start=True)

    def test_speed(self):
        if self.auto.isChecked() and not self.detect():
            return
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

    def selection_changed(self, item):
        key = item.data(PATH)
        if item.checkState() == CHECKED and key:
            if key.startswith("profile:"):
                for path, row in self.items.items():
                    if chrome.is_chrome(path):
                        row.setCheckState(Qt.CheckState.Unchecked)
            elif chrome.is_chrome(key):
                for row in self.profile_items.values():
                    row.setCheckState(Qt.CheckState.Unchecked)
        self.filter_list()

    def refresh(self):
        try:
            profiles = chrome.profiles()
        except (OSError, ValueError, KeyError, TypeError):
            profiles = None
        if profiles is not None:
            self.apps.blockSignals(True)
            for key in self.profile_items.keys() - profiles.keys():
                self.apps.takeItem(self.apps.row(self.profile_items.pop(key)))
            for key, (name, email) in profiles.items():
                if key not in self.profile_items:
                    row = QListWidgetItem(self.apps)
                    row.setData(PATH, "profile:" + key)
                    row.setCheckState(CHECKED if key in self.saved_profiles else Qt.CheckState.Unchecked)
                    self.profile_items[key] = row
                row = self.profile_items[key]
                row.setText(f"Google Chrome  ·  {name}  ({key})\n{email}")
                row.setToolTip("Exit Chrome before changing this profile. Open it normally after saving.")
            self.apps.blockSignals(False)
        discovered = routing.applications()
        for path in list(self.items):
            if path not in discovered and not Path(path).exists() and self.items[path].checkState() != CHECKED:
                self.apps.takeItem(self.apps.row(self.items.pop(path)))
        for path, name in discovered.items():
            self.add(path, "Google Chrome  ·  All profiles" if chrome.is_chrome(path) else name)
        self.apps.sortItems()
        self.filter_list()

    def filter_list(self):
        selected = 0
        visible = 0
        for item in [*self.items.values(), *self.profile_items.values()]:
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

    def detect(self, prompt=False):
        if not prompt and not self.auto.isChecked():
            return False
        current = (self.host.text().strip(), self.port.value())
        if not prompt and current[0] in ("localhost", "127.0.0.1", "::1") and discovery.available(current):
            self.feedback.setText(f"SOCKS5 available at {current[0]}:{current[1]}")
            return True
        found = discovery.find()
        if not found:
            self.feedback.setText("No local SOCKS5 found. Connect a proxy client or enter its port.")
            return False
        choices = {f"{name or 'SOCKS5'}  ·  {host}  ·  port {port}": (host, port)
                   for (host, port), name in found.items()}
        if len(choices) > 1:
            label, ok = QInputDialog.getItem(self, "Local proxies", "Choose a SOCKS5 endpoint", list(choices), 0, False)
            if not ok:
                return False
            host, port = choices[label]
        else:
            host, port = next(iter(found))
        self.host.setText(host)
        self.port.setValue(port)
        self.auto.setChecked(True)
        self.feedback.setText(f"Found {host}:{port}. Save selection to apply.")
        return True

    def verify(self):
        if self.auto.isChecked():
            if not self.detect():
                raise ValueError("Select an available local SOCKS5 proxy or enter its address manually.")
        else:
            discovery.verify(self.host.text().strip(), self.port.value())

    def test(self):
        try:
            self.verify()
            self.feedback.setText("SOCKS5 connection successful.")
        except (ValueError, OSError) as error:
            self.error("Could not connect to the proxy", "Connect your proxy client and check its SOCKS5 port.", error)

    def apply(self, checked=False, *, start=False):
        host, port = self.host.text().strip(), self.port.value()
        paths = sorted(p for p, item in self.items.items() if item.checkState() == CHECKED)
        profiles = sorted(key for key, row in self.profile_items.items() if row.checkState() == CHECKED)
        if profiles and any(chrome.is_chrome(path) for path in paths):
            self.feedback.setText("Choose individual Chrome profiles or All profiles.")
            return
        if start and not paths and not profiles:
            self.feedback.setText("Select at least one application to turn routing on.")
            return
        try:
            if (paths or profiles) and (start or self.running):
                try:
                    self.verify()
                    host, port = self.host.text().strip(), self.port.value()
                except (ValueError, OSError) as error:
                    self.error("Could not connect to the proxy", "Check the local SOCKS5 or mixed port in your proxy client.", error)
                    return
            if start or self.running:
                commit = chrome.prepare(profiles, host, port)
                if paths or routing.state() == "active":
                    routing.apply(host, port, paths)
                commit()
        except (ValueError, OSError) as error:
            self.error("Could not apply routing", str(error), error)
            self.update_status()
            return
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", dir=CONFIG.parent, delete=False) as out:
                json.dump({"auto_detect": self.auto.isChecked(), "host": host, "port": port, "apps": dict.fromkeys(paths, True), "chrome_profiles": profiles}, out, indent=2)
            os.replace(out.name, CONFIG)
        except (ValueError, OSError) as error:
            self.error("Could not save your selection", "Check write access to the config directory.", error)
        else:
            self.saved_profiles = set(profiles)
            self.feedback.setText("Selection saved." if self.running or start else "Saved. Turn routing on to connect.")
        self.update_status()
        QTimer.singleShot(1500, self.update_status)

    def stop(self):
        try:
            commit = chrome.prepare([], "", 0)
            if routing.state() == "active":
                routing.stop()
            commit()
            self.feedback.setText("Routing stopped.")
        except (ValueError, OSError) as error:
            self.error("Could not stop routing", str(error), error)
        self.update_status()

    def update_status(self):
        try:
            state = "active" if chrome.managed() else routing.state()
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
