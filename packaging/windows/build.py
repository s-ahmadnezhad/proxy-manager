"""Assemble the x64 installer from official archives in a local dependency cache."""
import argparse
import hashlib
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCHIVES = {
    "python-3.12.10-embed-amd64.zip": "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3",
    "sing-box-1.12.12-windows-amd64.zip": "352c69526b76cd199539c0e02b4042d1acc109cde3a0a671a40af4e24290faa4",
    "wintun-0.14.1.zip": "07c256185d6ee3652e09fa55c0b673e2624b565e02c4b9091c79ca7d2f24ef51",
    "PySide6_Essentials-6.8.3-cp39-abi3-win_amd64.whl": "3c0fae5550aff69f2166f46476c36e0ef56ce73d84829eac4559770b0c034b07",
    "psutil-7.0.0-cp37-abi3-win_amd64.whl": "4cf3d4eb1aa9b348dec30105c55cd9b7d4629285735a102beb4441e38db90553",
    "shiboken6-6.8.3-cp39-abi3-win_amd64.whl": "bca3a94513ce9242f7d4bbdca902072a1631888e0aa3a8711a52cc5dbe93588f",
}


def build(cache, compiler, stage):
    app = stage / "app"
    engine = app / "engine"
    engine.mkdir(parents=True)
    for name, digest in ARCHIVES.items():
        path = cache / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected digest for {name}")
        with zipfile.ZipFile(path) as archive:
            if name.startswith(("sing-box", "wintun")):
                for entry in archive.namelist():
                    filename = Path(entry).name
                    if filename == "sing-box.exe" or entry.endswith("/amd64/wintun.dll"):
                        (engine / filename).write_bytes(archive.read(entry))
                    elif filename.startswith("LICENSE"):
                        (engine / (name.split("-")[0] + "-LICENSE.txt")).write_bytes(archive.read(entry))
            else:
                archive.extractall(app / "runtime")
    (app / "runtime/python312._pth").write_text("python312.zip\n.\n../src\n", encoding="ascii")
    (app / "src").mkdir()
    for name in ("main.py", "discovery.py", "chrome_profiles.py", "windows_routing.py"):
        shutil.copy2(ROOT / "src" / name, app / "src")
    shutil.copytree(ROOT / "assets", app / "assets")
    shutil.copy2(cache / "vc_redist.x64.exe", stage)
    output = ROOT / "dist/Proxy-Manager-Setup-x64.exe"
    output.parent.mkdir(exist_ok=True)
    subprocess.run([compiler, "-V2", f"-DPAYLOAD={stage}", f"-DOUTPUT={output}",
                    str(ROOT / "packaging/windows/setup.nsi")], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    parser.add_argument("--makensis", default="makensis")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        build(args.cache, args.makensis, Path(temp))
