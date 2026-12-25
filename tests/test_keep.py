"""An update never loses or changes anything of yours."""
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

from homehub import keep


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A made-up computer: a fixed place for the data, and a folder with downloads."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return tmp_path


def version(pc, name, data=None):
    """An extracted version, with a set of data next to the program or without. Returns where its data would be."""
    top = pc / "Downloads" / name / "HomeHub"
    top.mkdir(parents=True)
    (top / "Start Home Hub.bat").write_text("rem")
    if data:
        fill(top / "data", data)
    return top / "data"


def fill(folder, name, photos=3):
    for path, text in {"hub.json": json.dumps({"settings": {"home": name}}), "addon-lists.json": json.dumps({"of": name}), "backups/2026-01-01_000000.zip": name,
                       "addons/mine.py": "# " + name, "music/Größe – नमस्ते.mp3": name * 9, "cache/photos/small.jpg": "x", **{f"photos/{i}.jpg": f"{name} {i}" for i in range(photos)}}.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8")
    old = time.time() - 1e6
    os.utime(folder / "photos" / "0.jpg", (old, old))


def everything(folder):
    return {p.relative_to(folder).as_posix(): (p.read_bytes(), round(p.stat().st_mtime)) for p in folder.rglob("*") if p.is_file() and p.name != keep.NOTE}


def own(folder):
    return {n: v for n, v in everything(folder).items() if not n.startswith("cache/")}


def place(beside, answers=(), said=None):
    left = list(answers)
    where = keep.place(str(beside), (lambda q: left.pop(0)) if answers else None, (said if said is not None else []).append)
    assert not left, "a question less than expected"
    return where


def test_a_first_start_uses_the_fixed_place(pc):
    assert place(version(pc, "new")) == keep.home() == str(pc / "Local" / "HomeHub")


@pytest.mark.parametrize("where", ["next to the program", "in the old version"])
def test_an_update_brings_everything_along(pc, where):
    old = version(pc, "old", "Smith")
    new = version(pc, "new")
    if where == "next to the program":
        shutil.copytree(old, new)
    before = everything(old)
    said = []
    assert place(new, said=said) == keep.home()
    home = pc / "Local" / "HomeHub"
    assert own(home) == own(old) and "cache/photos/small.jpg" not in everything(home)
    assert everything(old) == before, "the original is only read"
    assert "3 photos, 1 song" in " ".join(said)
    (home / "photos" / "new.jpg").write_text("added later")
    said.clear()
    assert place(new, said=said) == keep.home() and (home / "photos" / "new.jpg").exists() and not said, "once is enough, and nobody is asked"
    shutil.rmtree(pc / "Downloads")
    assert place(version(pc, "newer")) == keep.home() and len(list((home / "photos").iterdir())) == 4


def test_the_last_used_old_version_counts(pc):
    a, b = version(pc, "a", "First"), version(pc, "b", "Second")
    for f in a.glob("*.json"):
        os.utime(f, (time.time() - 9e6,) * 2)
    place(version(pc, "new"))
    assert json.loads((pc / "Local/HomeHub/addon-lists.json").read_text())["of"] == "Second"
    assert everything(a) and everything(b)


@pytest.mark.parametrize("answer", ["1", "2"])
def test_two_sets_are_never_mixed(pc, answer):
    home = pc / "Local" / "HomeHub"
    fill(home, "Now", photos=2)
    beside = version(pc, "new", "Old")
    now, old, said = own(home), everything(beside), []
    assert place(beside, ["what?", answer], said) == str(home)
    assert "2 photos" in " ".join(said) and "3 photos" in " ".join(said)
    assert everything(beside) == old
    kept = [p for p in home.parent.iterdir() if p.name.startswith("HomeHub kept ")]
    if answer == "1":
        assert own(home) == now and not kept
    else:
        assert own(home) == own(beside) and len(kept) == 1 and own(kept[0]) == now
    assert place(beside) == str(home), "not asked again"


def test_two_sets_and_nobody_to_ask(pc):
    fill(pc / "Local" / "HomeHub", "Now")
    beside, said = version(pc, "new", "Old"), []
    now, old = own(pc / "Local" / "HomeHub"), everything(beside)
    assert place(beside, said=said) == keep.home() and str(beside) in " ".join(said)
    assert own(pc / "Local" / "HomeHub") == now and everything(beside) == old


@pytest.mark.parametrize("trouble", ["damaged", "full", "unreadable"])
def test_a_copy_that_fails_changes_nothing(pc, monkeypatch, trouble):
    beside = version(pc, "new", "Smith")
    before, said, real = everything(beside), [], shutil.copyfile
    if trouble == "damaged":
        monkeypatch.setattr(keep.shutil, "copyfile", lambda a, b: open(b, "wb").close())
    elif trouble == "full":
        monkeypatch.setattr(keep.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(1, 1, 0))
    else:
        def no(a, b):
            if a.endswith("2.jpg"):
                raise PermissionError("no access")
            return real(a, b)
        monkeypatch.setattr(keep.shutil, "copyfile", no)
    assert place(beside, said=said) == str(beside), "the hub goes on with the original"
    assert everything(beside) == before and not (pc / "Local" / "HomeHub").exists() and "do not delete" in " ".join(said)
    monkeypatch.undo()
    monkeypatch.setenv("LOCALAPPDATA", str(pc / "Local"))
    assert place(beside) == keep.home() and own(pc / "Local" / "HomeHub") == own(beside), "the next start tries again"
    assert not (pc / "Local" / "HomeHub.unfinished").exists()


def test_a_folder_inside_the_old_program_is_named(pc):
    old = version(pc, "old", "Smith")
    (old / "hub.json").write_text(json.dumps({"addons": {"photos": {"settings": {"folder": str(old.parent / "Holiday")}}}}))
    said = []
    place(version(pc, "new"), said=said)
    assert "Holiday" in said[-1] and "Do not delete" in said[-1]


@pytest.mark.skipif(os.name != "nt", reason="only the Windows download works this way")
def test_one_hub_at_a_time(pc):
    go = [sys.executable, "-c", "from homehub import keep; print(keep.hold())"]
    assert keep.hold()
    try:
        assert subprocess.run(go, capture_output=True, text=True, timeout=30).stdout.strip() == "False"
    finally:
        keep.hold.file.close()
    assert subprocess.run(go, capture_output=True, text=True, timeout=30).stdout.strip() == "True"
