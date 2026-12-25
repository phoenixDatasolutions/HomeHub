"""Where the Windows download keeps your data: outside the program folder. So a new version, or deleting an old one,
never takes your photos along.

Up to version 0.7.2 the folder "data" was next to the program. It is copied once, and every file is compared.
The original is only ever read. Two sets of data are never mixed: you choose one, and the other stays under a name of its own.
"""
import datetime
import glob
import hashlib
import json
import os
import shutil
import sys
import time

CACHE = "cache"                         # small copies of photos, made again when needed
NOTE = "copied.json"                    # which folders were dealt with, so that nobody is asked twice
IGNORED = {"thumbs.db", "desktop.ini", ".ds_store", NOTE}
SPARE = 300 * 1024 ** 2                 # stays free on the disk


def home():
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "HomeHub")


def files(folder):
    """Every file with its size, by its path inside the folder. A part that cannot be read is an error, never a silent gap."""
    def stop(error):
        raise error
    out = {}
    for at, folders, names in os.walk(folder, onerror=stop, followlinks=True):
        if at == folder:
            folders[:] = [f for f in folders if f.lower() != CACHE]
        for n in names:
            if n.lower() not in IGNORED:
                path = os.path.join(at, n)
                out[os.path.relpath(path, folder)] = os.path.getsize(path)
    return out


def has_data(folder):
    for at, folders, names in os.walk(folder):
        if at == folder:
            folders[:] = [f for f in folders if f.lower() != CACHE]
        if any(n.lower() not in IGNORED for n in names):
            return True
    return False


def settings(folder):
    return sorted(glob.glob(os.path.join(glob.escape(folder), "*.json")))


def mark(folder):
    """The same for a copy as for its original."""
    h = hashlib.sha256()
    for name, size in sorted((n.replace(os.sep, "/"), s) for n, s in files(folder).items()):
        h.update(f"{name}:{size}\n".encode("utf-8", "surrogatepass"))
    for path in settings(folder):
        if os.path.basename(path) != NOTE:
            h.update(digest(path).encode())
    return h.hexdigest()


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while part := f.read(1024 ** 2):
            h.update(part)
    return h.hexdigest()


def changed(folder):
    return max([os.path.getmtime(p) for p in settings(folder)] or [os.path.getmtime(folder)])


def about(folder):
    """What people know a set of data by."""
    tops = [n.split(os.sep)[0] for n in files(folder)]
    photos, songs, day = tops.count("photos"), tops.count("music"), datetime.date.fromtimestamp(changed(folder))
    return f"{photos} photo{'s' * (photos != 1)}, {songs} song{'s' * (songs != 1)}, last changed on {day.day} {day:%B %Y}"


def noted(folder):
    try:
        with open(os.path.join(folder, NOTE), encoding="utf-8") as f:
            return set(json.load(f)["done"])
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def note(folder, *marks):
    path = os.path.join(folder, NOTE)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"done": sorted(noted(folder) | set(marks))}, f)
    os.replace(path + ".tmp", path)


def move(a, b):
    """Rename a folder. A virus scanner may hold on to it for a moment."""
    for last in (False,) * 20 + (True,):
        try:
            return os.rename(a, b)
        except PermissionError:
            if last:
                raise
            time.sleep(.25)


def aside(folder):
    """A free name next to it."""
    day = datetime.date.today().isoformat()
    names = [f"{folder} kept {day}"] + [f"{folder} kept {day} ({n})" for n in range(2, 1000)]
    return next(n for n in names if not os.path.exists(n))


def copy(source, target, say=print):
    """Copy a set of data to `target`, and compare every file. Only a complete copy gets that name."""
    todo, new = files(source), target + ".unfinished"
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if shutil.disk_usage(os.path.dirname(target)).free < sum(todo.values()) + SPARE:
        raise OSError("there is not enough space on the disk")
    if os.path.isdir(new):
        shutil.rmtree(new)              # half a copy, from a start that was cut off. Its original is still there
    os.makedirs(new)
    told = time.time()
    for i, name in enumerate(sorted(todo)):
        a, b = os.path.join(source, name), os.path.join(new, name)
        os.makedirs(os.path.dirname(b), exist_ok=True)
        shutil.copyfile(a, b)
        at = os.stat(a)
        os.utime(b, ns=(at.st_atime_ns, at.st_mtime_ns))
        if digest(a) != digest(b):
            raise OSError(f"{name} did not arrive as it was")
        if time.time() - told > 3:
            told = time.time()
            say(f"  {i + 1} of {len(todo)} files")
    if files(new) != files(source):
        raise OSError("the old folder changed during the copy")
    note(new, mark(source))
    old = aside(target) if os.path.isdir(target) else None
    if old:
        move(target, old)
    try:
        move(new, target)
    except OSError:
        if old:
            move(old, target)
        raise
    return old


def nearby(beside):
    """The data of an older version that was extracted close to this one, the last used first."""
    top = os.path.dirname(os.path.abspath(beside))
    up = os.path.dirname(top)
    found = glob.glob(os.path.join(glob.escape(up), "*", "data")) + glob.glob(os.path.join(glob.escape(os.path.dirname(up)), "*", "*", "data"))
    good = []
    for f in {os.path.normcase(f): f for f in found}.values():
        try:
            if os.path.normcase(f) != os.path.normcase(os.path.abspath(beside)) and os.path.isfile(os.path.join(os.path.dirname(f), "Start Home Hub.bat")) and settings(f) and has_data(f):
                good.append(f)
        except OSError:
            pass                        # not ours to read
    return sorted(good, key=changed, reverse=True)


def left_behind(folder, program):
    """Folders in the settings that lie inside the old program folder, but outside its data. They were not copied."""
    out, program = [], os.path.normcase(os.path.abspath(program)) + os.sep

    def look(value):
        for v in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
            look(v)
        if isinstance(value, str) and os.path.isabs(value) and os.path.normcase(os.path.abspath(value)).startswith(program):
            out.append(value)
    for path in settings(folder):
        try:
            with open(path, encoding="utf-8") as f:
                look(json.load(f))
        except (OSError, ValueError):
            pass
    return out


def choose(target, beside, ask, say):
    say("\n  Two sets of data were found. They are never mixed, and neither gets deleted.\n")
    say(f"  1  The one this computer uses now: {about(target)}\n     {target}")
    say(f"  2  The one next to this program:   {about(beside)}\n     {beside}\n")
    while True:
        try:
            answer = ask("  Which one do you want to use? Type 1 or 2, then press Enter: ").strip()
        except EOFError:
            return 0
        if answer in ("1", "2"):
            return int(answer)


def place(beside, ask=None, say=print):
    """The folder to use. `beside` is where versions up to 0.7.2 kept the data: next to the program.
    `ask` is a function like input(), or None when nobody can answer."""
    target, beside = home(), os.path.abspath(beside)
    source = beside if has_data(beside) else None
    if has_data(target):
        try:
            new = bool(source) and mark(source) not in noted(target)
        except OSError:                 # a part of it cannot be read
            new = True
        if new:
            try:
                answer = choose(target, source, ask, say) if ask else 0
            except OSError:
                answer = 0
            if not answer:
                say(f"  There is also a folder with data next to this program: {source}\n  It is not used and not changed. Start Home Hub by hand to choose.")
            if answer < 2:
                if answer:
                    note(target, mark(source))
                return target
        else:
            return target
    source = source or next(iter(nearby(beside)), None)
    if not source:
        return target
    say(f"\n  Copying your photos, music and settings to a safe place.\n  From  {source}\n  To    {target}")
    try:
        old = copy(source, target, say)
    except OSError as e:
        say(f"\n  This did not work: {e}\n  Home Hub now uses the old folder where it is. Please do not delete it:\n  {source}\n")
        return source
    say(f"  Done: {about(target)}. Every file was compared, and the old folder stays as it is.")
    if old:
        say(f"  The data used until now is kept in {old}")
    for folder in left_behind(target, os.path.dirname(source)):
        say(f"  Please note: {folder}\n  is in your settings and lies inside the old program folder. Do not delete that folder before you have moved it.")
    return target


def hold():
    """One hub at a time for this data, because two would undo each other's changes. False when another one has it."""
    if os.name != "nt":
        return True
    import msvcrt
    os.makedirs(os.path.dirname(home()), exist_ok=True)
    held = open(home() + ".lock", "w")
    try:
        msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        held.close()
        return False
    hold.file = held                    # open until the program ends, then Windows lets go of it
    return True


def pick(beside):
    """For the start of the program, with a window or without."""
    return place(beside, input if sys.stdin and sys.stdin.isatty() else None, lambda text: print(text, flush=True))
