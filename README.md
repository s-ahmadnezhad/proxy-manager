# Proxy Manager

Choose which desktop programs use a local SOCKS5 proxy. Keep your proxy client connected with its TUN disabled and the system proxy cleared. Select applications, then turn routing on. New connections from other applications use the direct outbound.

**Auto-detect local SOCKS5** checks the saved loopback address first, then common proxy ports and local listeners owned by recognized proxy clients. **Detect now** lists verified endpoints. Choose one and save to update active rules. Editing the host or port switches to manual mode. VPNs that expose only a tunnel need a local SOCKS5 endpoint for this feature.

## Windows 10/11 x64

Download [Proxy-Manager-Setup-x64.exe](https://github.com/s-ahmadnezhad/proxy-manager/releases/latest/download/Proxy-Manager-Setup-x64.exe). Setup installs the English desktop application, bundled Python/Qt runtime, sing-box and Wintun, and creates Start menu and desktop shortcuts. Windows requests administrator approval for installation and routing changes. The UI runs as your normal user. Settings are saved in Local AppData. Uninstall through Installed apps.

The Windows TUN is machine-wide. Rules match executable paths across users. The app discovers running executables and registered App Paths every 30 seconds. Use **Add executable** for an unlisted app. Applications with a separate networking helper may require selecting that executable too.

## Arch Linux

Install python-pyside6, sing-box, curl and desktop-file-utils, then run `./launchers/install-linux.sh` from your checkout and open Proxy Manager from the applications menu. The checkout must remain in place. The systemd service matches selected executable paths for the current user.

## Windows installer build

The NSIS build script runs on Linux. Place the archives named in `packaging/windows/build.py` in a cache directory, plus Microsoft's x64 Visual C++ redistributable named `vc_redist.x64.exe`. Use the CPython embeddable distribution, PyPI Windows wheels, SagerNet sing-box release, official Wintun release and Microsoft redistributable. Run `python packaging/windows/build.py CACHE` with NSIS 3 on PATH. The installer is written to `dist/`. The third-party components keep their upstream licenses.

## Chrome profiles

Search Applications by email or profile name. Choose individual Chrome rows or All profiles. Exit Chrome before applying changes, then reopen your existing profiles normally. If routing is off, use Turn routing on. Turning routing off restores each managed profile's previous proxy preference. Each rule covers all tabs in that profile, including any additional Google accounts. Browser policies and extensions may override Chrome preferences. Turn routing off before uninstalling.
