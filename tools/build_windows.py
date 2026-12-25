"""Makes the Windows download: Home Hub together with the official Python, so nothing has to be installed.

    python tools/build_windows.py            -> dist/HomeHub-windows.zip
"""
import hashlib
import io
import pathlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile

PYTHON = "3.13.11"
SHA256 = "1ec066fb61ba5e8c73e29e048cd07c26850f74585e3a116005135b31b8004890"
ROOT = pathlib.Path(__file__).resolve().parent.parent
START = """@echo off
title Home Hub
cd /d "%~dp0"
echo.
echo   Home Hub is starting. It opens in your browser.
echo   Keep this window open: closing it stops the hub.
echo   If Windows asks, allow access on private networks, so that your phone can open the hub.
echo   If other devices get no answer, see point 4 in Read me.txt.
echo.
app\\python\\python.exe -m homehub --data-beside "%~dp0data" --open %*
pause
"""
README = """Home Hub

1. Double-click "Start Home Hub". Windows may warn about a file from the internet: choose More info, then Run anyway.
2. The hub opens in your browser. The Settings page shows the address for your other devices.
3. To update, close Home Hub, extract the new version and start it. Your photos, music and settings are not in this
   folder, so they stay, also when you delete it. They are in %LOCALAPPDATA%\\HomeHub: paste that into the address bar
   of a folder to see them.

   Coming from version 0.7.2 or older? There they are in a folder "data" next to the program. Do not delete the old version
   before you have started the new one: it finds that folder when both versions are side by side, or when you put the
   folder "data" next to the new "Start Home Hub". It makes a copy and leaves the original as it is.

4. The hub opens on this computer, but your phone or TV gets no answer? Most likely the Windows firewall is blocking it.
   Windows asks only once. If that question was closed or declined, it keeps blocking and does not ask again.
   - Open Windows Security > Firewall & network protection > Allow an app through firewall > Change settings.
     Find "Python" or "python.exe", tick it, and tick "Private" in the same row. If there are several, "Details" shows
     which one is in this folder. If it is not in the list, choose "Allow another app" and pick app\\python\\python.exe
     in this folder.
   - In Settings > Network & internet, open your connection and set it to "Private network".
   - Another security program may have its own firewall. Allow the same file there.
   A new version in a new folder may need this again, because Windows remembers the place of the program.

Guide: https://phoenixdatasolutions.github.io/HomeHub/
"""


def main():
    out = ROOT / "dist"
    top = out / "HomeHub"
    shutil.rmtree(top, ignore_errors=True)
    lib = top / "app" / "lib"
    lib.mkdir(parents=True)

    url = f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip"
    with urllib.request.urlopen(url, timeout=60) as r:
        data = r.read()
    found = hashlib.sha256(data).hexdigest()
    if found != SHA256:
        sys.exit(f"Python download is not the expected file: {found}")
    zipfile.ZipFile(io.BytesIO(data)).extractall(top / "app" / "python")
    short = "".join(PYTHON.split(".")[:2])
    (top / "app" / "python" / f"python{short}._pth").write_text(f"python{short}.zip\n.\n..\\lib\n")

    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(lib), "--platform", "win_amd64", "--python-version", short,
                    "--only-binary", ":all:", "--no-compile", "Pillow>=10", "segno>=1.6", "pi-heif>=1.0"], check=True)
    shutil.copytree(ROOT / "homehub", lib / "homehub", ignore=shutil.ignore_patterns("__pycache__"))
    (top / "Start Home Hub.bat").write_bytes(START.replace("\n", "\r\n").encode())
    (top / "Read me.txt").write_bytes(README.replace("\n", "\r\n").encode())
    shutil.copy(ROOT / "LICENSE", top / "LICENSE.txt")

    target = out / "HomeHub-windows.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(top.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(out))
    print(target, round(target.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
