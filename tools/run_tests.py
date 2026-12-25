"""Runs every test in parts at the same time and writes the result for the test page of the hub.

    python tools/run_tests.py                 -> data/tests/results.json and pictures of the screens
    python tools/run_tests.py --out folder
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)


LIMIT = 15 * 60               # seconds for everything together


def pytest(*args, **kw):
    """In a gentle way: the computer that runs the tests may also be the one that runs the hub."""
    kw |= {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == "nt" else {"start_new_session": True}
    return subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=ROOT, text=True, encoding="utf-8", errors="replace",
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)


def finish(proc, end):
    """What it printed. After the time limit it is stopped, with every browser and hub it has started."""
    try:
        return proc.communicate(timeout=max(1, end - time.time()))[0]
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        else:
            os.killpg(proc.pid, 9)
        return (proc.communicate()[0] or "") + f"\nStopped: the tests took longer than {LIMIT // 60} minutes."


def uses_browser(name):
    with open(os.path.join(ROOT, name.split("::")[0]), encoding="utf-8") as f:
        text = f.read()
    return "browser import" in text or "test_screens import" in text


def title(case):
    """test_night_ends[hub phone] -> Night ends (hub phone)"""
    m = re.fullmatch(r"test_(\w+?)(?:\[(.+)\])?", case) or [None, case, None]
    return (m[1].replace("_", " ").capitalize() + (f" ({m[2]})" if m[2] else "")).strip()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=os.path.join(ROOT, "data", "tests"))
    out = os.path.abspath(p.parse_args().out)
    os.makedirs(out, exist_ok=True)
    began, now_file = time.time(), os.path.join(out, "running.json")
    write(now_file, {"started": began})
    try:
        listing = pytest("--collect-only").communicate()[0]
        names = re.findall(r"^(tests[/\\][^\s:]+\.py::.+)$", listing, re.M)
        if not names:
            sys.exit("No tests were found:\n" + listing)
        heavy = {f: uses_browser(f) for f in {n.split("::")[0] for n in names}}
        slow = [n for n in names if heavy[n.split("::")[0]]]         # a browser needs a whole processor core, so two at a time
        quick = [n for n in names if n not in slow]
        cases, bad, shots = [], [], []
        with tempfile.TemporaryDirectory() as tmp:
            env, parts = dict(os.environ, HUB_SHOTS=tmp), []
            for group in [quick] + [slow[i::2] for i in range(2)]:
                if group:
                    xml = os.path.join(tmp, f"{len(parts)}.xml")
                    parts.append((pytest("--junitxml=" + xml, *group, env=env), xml))
            for proc, xml in parts:
                text = finish(proc, began + LIMIT)
                if proc.returncode > 1 or not os.path.exists(xml):
                    bad.append(text[-3000:])
                    continue
                for c in ET.parse(xml).getroot().iter("testcase"):
                    wrong = c.find("failure") if c.find("failure") is not None else c.find("error")
                    skipped = c.find("skipped")
                    cases.append({"id": c.get("name"), "name": title(c.get("name")), "ok": wrong is None, "skipped": skipped is not None, "time": round(float(c.get("time")), 2),
                                  "why": (wrong.text or wrong.get("message") or "")[-1500:] if wrong is not None else (skipped.get("message") or "")[:200] if skipped is not None else ""})
            for f in sorted(os.listdir(out)):
                if f.endswith(".jpg"):
                    os.remove(os.path.join(out, f))
            for f in sorted(os.listdir(tmp)):
                if f.endswith(".jpg"):
                    with open(os.path.join(tmp, f), "rb") as a, open(os.path.join(out, f), "wb") as b:
                        b.write(a.read())
                    shots.append(f[:-4])
        with open(os.path.join(ROOT, "tests", "features.json"), encoding="utf-8") as f:
            features = [{"name": n, "match": m, "tests": []} for n, m in json.load(f).items() if n[0] != "_"]
        for c in cases:
            home = next((x for x in features if re.search(x["match"], c["id"])), None)
            if not home:
                home = next((x for x in features if x["name"] == "Other"), None) or features.append({"name": "Other", "match": "", "tests": []}) or features[-1]
            home["tests"].append(c)
        features = [x for x in features if x["tests"] or x["name"] != "Other"]
        for x in features:
            del x["match"]
        missing = [x["name"] for x in features if not x["tests"]]
        failed = [c["name"] for c in cases if not c["ok"]]
        lost = len(names) - len(cases)
        try:
            version = subprocess.run(["git", "log", "-1", "--format=%h %s"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.strip()
        except OSError:
            version = ""
        good = not failed and not bad and not lost and not missing
        write(os.path.join(out, "results.json"), {"finished": time.time(), "took": round(time.time() - began, 1), "version": version, "good": good, "total": len(cases), "failed": len(failed),
                                                  "skipped": sum(c["skipped"] for c in cases), "lost": lost, "missing": missing, "trouble": bad, "features": features, "shots": shots})
    finally:
        os.remove(now_file)
    for c in cases:
        if not c["ok"]:
            print(f"FAILED {c['name']}\n{c['why']}\n")
    print(*bad, sep="\n")
    if missing:
        print("No test yet for: " + ", ".join(missing))
    print(f"{len(cases)} tests, {len(failed)} failed, {sum(c['skipped'] for c in cases)} skipped, {lost} did not run, {time.time() - began:.0f} s")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
