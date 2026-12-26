"""Makes the downloads for Mac and Linux: Home Hub together with a Python of its own, so nothing has to be installed.

    python tools/build_unix.py            -> dist/HomeHub-mac-apple.dmg, HomeHub-mac-intel.dmg, HomeHub-linux-x64.tar.gz or HomeHub-linux-arm64.tar.gz

It makes the one for the computer it runs on. The Python is from https://github.com/astral-sh/python-build-standalone.
"""
import hashlib
import io
import os
import pathlib
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

PYTHON, BUILD = "3.13.18", "20261215"
PARTS = ["Pillow==13.0.0", "segno==1.6.6", "pi-heif==1.4.0", "certifi==2026.11.20"]
# name of the download, kind of Python, its SHA-256, and the oldest system the parts are made for
KINDS = {
    ("Darwin", "arm64"): ("mac-apple", "aarch64-apple-darwin", "d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8", ["macosx_11_0_arm64"]),
    ("Darwin", "x86_64"): ("mac-intel", "x86_64-apple-darwin", "f42a1c210e73a27dcbecb5bafc0ef6733b5d9f2606c73fc714ecef3e3428cfc0", ["macosx_10_15_x86_64"]),
    ("Linux", "x86_64"): ("linux-x64", "x86_64-unknown-linux-gnu", "ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7", ["manylinux_2_28_x86_64", "manylinux_2_27_x86_64"]),
    ("Linux", "aarch64"): ("linux-arm64", "aarch64-unknown-linux-gnu", "6ba18019c976442543df14609e3c8d32943a85dff417900cea3fc9290a61748d", ["manylinux_2_28_aarch64", "manylinux_2_26_aarch64"])}
ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = ROOT / "tools" / "desktop"
VERSION = re.search(r'__version__ = "([\d.]+)"', (ROOT / "homehub" / "__init__.py").read_text())[1]
UNUSED = ["include", "share", "lib/pkgconfig", "lib/tcl*", "lib/tk*", "lib/itcl*", "lib/thread*", "lib/libtcl*", "lib/libtk*", "lib/python3.13/idlelib", "lib/python3.13/tkinter", "lib/python3.13/turtledemo",
          "lib/python3.13/ensurepip", "lib/python3.13/test", "lib/python3.13/site-packages/pip*", "lib/python3.13/lib-dynload/_tkinter*", "bin/pip*", "bin/idle*", "bin/pydoc*", "bin/*-config"]
START = """#!/bin/sh
# Starts Home Hub. Your photos, music and settings are kept outside this folder, so a new version finds them again.
here=$(cd "$(dirname "$(readlink -f "$0")")" && pwd) || exit 1
unset PYTHONHOME
export PYTHONPATH="$here/app/lib" PYTHONUNBUFFERED=1
echo "Home Hub is starting. It opens in your browser. Keep this window open: closing it stops the hub."
exec "$here/app/python/bin/python3" -B -s "$here/app/run.py" --data "${HOMEHUB_DATA:-${XDG_DATA_HOME:-$HOME/.local/share}/HomeHub}" --open "$@"
"""
MENU = """#!/bin/sh
# Puts Home Hub into the menu of the desktop. Run it again after you moved this folder.
here=$(cd "$(dirname "$(readlink -f "$0")")" && pwd) || exit 1
to="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$to" && cat > "$to/homehub.desktop" <<END
[Desktop Entry]
Type=Application
Name=Home Hub
Comment=Photo frame, music and home screen
Exec="$here/start-home-hub"
Icon=$here/app/icon.png
Terminal=true
Categories=AudioVideo;Utility;
END
echo "Home Hub is in your menu now."
"""
LINUX = """Home Hub {version} for Linux

1. Extract the file. In a terminal, go into the folder HomeHub and run  ./start-home-hub
2. The hub opens in your browser. The Settings page shows the address for your other devices.
3. To have it in the menu of your desktop, run  ./add-to-menu  once.
4. To update, close Home Hub, extract the new version and start it. Your photos, music and settings are not in this folder,
   so they stay. They are in ~/.local/share/HomeHub

Did you start Home Hub with start.sh until now? Then they are in a folder "data" next to it. Stop the hub, then copy everything
inside "data" to ~/.local/share/HomeHub before you start this version the first time.

It needs a 64-bit system from 2019 or newer, for example Ubuntu 20.04, Debian 11 or Raspberry Pi OS (64-bit).
If your other devices get no answer, a firewall on this computer may be blocking port 8090.

Guide: https://phoenixdatasolutions.github.io/HomeHub/
"""
MAC = """Home Hub {version} for Mac

1. Drag Home Hub into the folder Applications and open it there.
2. The first time, macOS stops it, because the app is not registered with Apple. Choose Done, not Move to Trash. Then open
   System Settings > Privacy & Security, scroll down to Security, and choose Open Anyway. This is needed once for each version.
   Do this only when you have the app from https://github.com/phoenixDatasolutions/HomeHub
3. The hub opens in your browser, and a small window shows the address for your other devices. If macOS asks whether Home Hub
   may accept incoming connections, allow it. Otherwise your phone gets no answer.
4. To stop it, choose Quit Home Hub.
5. To update, quit Home Hub and replace the app with the new one. Your photos, music and settings are not in the app, so they
   stay. They are in your home folder, in Library/Application Support/HomeHub

Did you start Home Hub with start.sh until now? Then they are in a folder "data" next to it. Stop the hub, then copy everything
inside "data" to Library/Application Support/HomeHub before you open the app the first time.

It needs macOS 11 or newer.

Guide: https://phoenixdatasolutions.github.io/HomeHub/
"""


def run(*command):
    subprocess.run([str(c) for c in command], check=True)


def write(file, text, program=False):
    file.write_text(text, encoding="utf-8")
    file.chmod(0o755 if program else 0o644)


def fill(app, kind):
    """Python, the parts and the hub, the same on every system."""
    name, build, wanted, systems = kind
    url = f"https://github.com/astral-sh/python-build-standalone/releases/download/{BUILD}/cpython-{PYTHON}%2B{BUILD}-{build}-install_only_stripped.tar.gz"
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    found = hashlib.sha256(data).hexdigest()
    if found != wanted:
        sys.exit(f"Python download is not the expected file: {found}")
    app.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(app, **({"filter": "tar"} if hasattr(tarfile, "tar_filter") else {}))
    for part in UNUSED:
        for f in (app / "python").glob(part):
            shutil.rmtree(f) if f.is_dir() and not f.is_symlink() else f.unlink()
    where = [a for s in systems for a in ("--platform", s)]
    run(sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", "--target", app / "lib", *where, "--python-version", "3.13", "--only-binary", ":all:", "--no-compile", *PARTS)
    shutil.copytree(ROOT / "homehub", app / "lib" / "homehub", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(HERE / "run.py", app / "run.py")
    shutil.copy(ROOT / "LICENSE", app / "LICENSE.txt")


def linux(top, out, kind):
    fill(top / "app", kind)
    shutil.copy(ROOT / "homehub" / "web" / "icon-512.png", top / "app" / "icon.png")
    write(top / "start-home-hub", START, True)
    write(top / "add-to-menu", MENU, True)
    write(top / "Read me.txt", LINUX.format(version=VERSION))
    target = out / f"HomeHub-{kind[0]}.tar.gz"

    def nobody(i):
        i.uid = i.gid = 0
        i.uname = i.gname = ""
        return i
    with tarfile.open(target, "w:gz") as t:
        t.add(top, "HomeHub", filter=nobody)
    return target


def mac(top, out, kind):
    app = top / "Home Hub.app" / "Contents"
    fill(app / "Resources", kind)
    icons = out / "icon.iconset"
    shutil.rmtree(icons, ignore_errors=True)
    icons.mkdir()
    for size in (16, 32, 128, 256):
        for scale in (1, 2):
            run("sips", "-z", size * scale, size * scale, ROOT / "homehub" / "web" / "icon-512.png", "--out", icons / f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png")
    run("iconutil", "-c", "icns", icons, "-o", app / "Resources" / "icon.icns")
    (app / "MacOS").mkdir()
    machine = platform.machine()
    run("swiftc", "-O", "-swift-version", "5", "-target", f"{machine}-apple-macos11.0", HERE / "HomeHub.swift", "-o", app / "MacOS" / "HomeHub")
    (app / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleIdentifier": "io.github.phoenixdatasolutions.homehub", "CFBundleName": "Home Hub", "CFBundleDisplayName": "Home Hub", "CFBundleExecutable": "HomeHub", "CFBundleIconFile": "icon",
        "CFBundlePackageType": "APPL", "CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION, "LSMinimumSystemVersion": "11.0", "NSHighResolutionCapable": True,
        "LSApplicationCategoryType": "public.app-category.lifestyle", "NSLocalNetworkUsageDescription": "Home Hub answers your other devices at home, and talks to players and photo servers there."}))
    # Not registered with Apple. This only seals the app, which Macs with an Apple chip ask for.
    for f in sorted(p for p in (app / "Resources").rglob("*") if p.is_file() and not p.is_symlink()):
        with f.open("rb") as b:
            if b.read(4) in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
                run("codesign", "--force", "--sign", "-", f)
    run("codesign", "--force", "--sign", "-", app.parent)
    run("codesign", "--verify", "--deep", "--strict", app.parent)
    os.symlink("/Applications", top / "Applications")
    write(top / "Read me.txt", MAC.format(version=VERSION))
    target = out / f"HomeHub-{kind[0]}.dmg"
    target.unlink(missing_ok=True)
    for again in range(5):                              # macOS is sometimes still busy with the folder
        if subprocess.run(["hdiutil", "create", "-volname", "Home Hub", "-srcfolder", str(top), "-format", "UDZO", "-ov", str(target)]).returncode == 0:
            return target
        time.sleep(5)
    sys.exit("The disk image could not be made")


def main():
    kind = KINDS.get((platform.system(), platform.machine()))
    if not kind:
        sys.exit("Only for a Mac, or for Linux on a 64-bit Intel, AMD or ARM computer")
    out = ROOT / "dist"
    top = out / "HomeHub"
    shutil.rmtree(top, ignore_errors=True)
    top.mkdir(parents=True)
    target = (mac if sys.platform == "darwin" else linux)(top, out, kind)
    print(target, round(target.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
