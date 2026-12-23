# Proxy Manager

Choose which desktop programs use a local SOCKS5 proxy. Keep v2rayN connected with its TUN disabled and the system proxy cleared. Select applications, then turn routing on. New connections from other applications use the direct outbound.

## Windows 10/11 x64

Download **Proxy-Manager-Setup-x64.exe** from Releases. Setup installs the English desktop application, bundled Python/Qt runtime, sing-box and Wintun, and creates Start menu and desktop shortcuts. Windows requests administrator approval for installation and routing changes. The UI runs as your normal user. Settings are saved in Local AppData. Uninstall through Installed apps.

The Windows TUN is machine-wide. Rules match executable paths across users. The app discovers running executables and registered App Paths every 30 seconds. Use **Add executable** for an unlisted app. Applications with a separate networking helper may require selecting that executable too.

## Arch Linux

Install python-pyside6, sing-box, curl and desktop-file-utils, then run `./launchers/install-linux.sh` from your checkout and open Proxy Manager from the applications menu. The checkout must remain in place. The systemd service matches selected executable paths for the current user.

## Windows installer build

The NSIS build script runs on Linux. Place the archives named in `packaging/windows/build.py` in a cache directory, plus Microsoft's x64 Visual C++ redistributable named `vc_redist.x64.exe`. Use the CPython embeddable distribution, PyPI Windows wheels, SagerNet sing-box release, official Wintun release and Microsoft redistributable. Run `python packaging/windows/build.py CACHE` with NSIS 3 on PATH. The installer is written to `dist/`. The third-party components keep their upstream licenses.
