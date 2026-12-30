"""Makes docs/versions.html, the page with every version, from CHANGELOG.md.   usage: python tools/versions_page.py"""
import html
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "https://github.com/phoenixDatasolutions/HomeHub"
SITE = "https://homehub.smitchandarana.com/"
TEST_APP = "0.7.2"                      # the only version that had a test version of the Android app


def computers(n, files):
    """Mac and Linux have downloads of their own since 1.2.0. Before, they started from the source."""
    if tuple(map(int, n.split("."))) < (1, 2, 0):
        return f'<a class="button quiet" href="{REPO}/archive/refs/tags/v{n}.zip">Mac and Linux</a>'
    return "".join(f'<a class="button" href="{files}/HomeHub-{f}">{name}</a>' for f, name in (
        ("mac-apple.dmg", "Mac, Apple chip"), ("mac-intel.dmg", "Mac, Intel chip"), ("linux-x64.tar.gz", "Linux, PC"), ("linux-arm64.tar.gz", "Linux, ARM")))


def text(s):
    """The little Markdown of the changelog as HTML."""
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: '<a href="%s">%s</a>' % (m[2] if "://" in m[2] else f"{REPO}/blob/main/{m[2]}", m[1]), s)


def versions():
    """[(number, date, [(heading, [lines])])], the newest first."""
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        parts = re.split(r"^## (\d+\.\d+\.\d+), (.+)$", f.read(), flags=re.M)[1:]
    return [(n, day, [(h, re.findall(r"^- (.+)$", b, re.M)) for h, b in zip(*[iter(re.split(r"^### (.+)$", body, flags=re.M)[1:])] * 2)]) for n, day, body in zip(*[iter(parts)] * 3)]


def page():
    every, out = [v for v in versions() if re.fullmatch(r"\d{1,2} \w+ \d{4}", v[1])], []         # one without a date is not published yet
    for i, (n, day, groups) in enumerate(every):
        files, app = f"{REPO}/releases/download/v{n}", n == TEST_APP or tuple(map(int, n.split("."))) > tuple(map(int, TEST_APP.split(".")))
        changes = "".join(f"<h3>{h}</h3><ul>{''.join(f'<li>{text(x)}</li>' for x in lines)}</ul>" for h, lines in groups if lines)
        out.append(f'''<section class="version" id="v{n}">
<h2>{n}{' <small>newest</small>' if not i else ''}</h2>
<p class="soft">{day}</p>
<p class="files"><a class="button" href="{files}/HomeHub-windows.zip">Windows</a>{f'<a class="button" href="{files}/HomeHub-android{"-test" * (n == TEST_APP)}.apk">Android{", test version" * (n == TEST_APP)}</a>' if app else ''}{computers(n, files)}<a class="button quiet" href="{REPO}/releases/tag/v{n}">Release page</a></p>
<details{' open' if not i else ''}><summary>What is new in {n}</summary>{changes}</details>
</section>''')
    about = "Every version of Home Hub to download: the Android app, the Windows program and the files for Mac and Linux, with what changed in each."
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>All versions and the Android app to download | Home Hub</title>
<meta name="description" content="{about}">
<meta name="robots" content="max-image-preview:large">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; style-src 'self'; base-uri 'none'; form-action 'none'">
<link rel="canonical" href="{SITE}versions.html">
<link rel="icon" href="icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="guide.css">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Home Hub by Phoenix Solutions">
<meta property="og:title" content="All versions of Home Hub">
<meta property="og:description" content="{about}">
<meta property="og:url" content="{SITE}versions.html">
<meta property="og:image" content="{SITE}frame.jpg">
<meta name="twitter:card" content="summary_large_image">
</head>
<body>
<nav aria-label="Main"><a href="./">Home Hub</a><a href="how-to-use.html">How to use it</a><a href="./#download">Download</a><a href="{REPO}">GitHub</a></nav>
<main>
<h1>All versions</h1>
<p>Take the newest one: the older ones lack later repairs. Everything is free. Each release page has checksums, so you can check a file.</p>
<p>The Android app is for Android 7 and newer. Open the file on the phone and allow your browser to install apps for this once. From 1.0.0 on, each version installs over the one before and keeps your photos and settings. The test version 0.7.2 is an app of its own: remove it when you have the new one.</p>
<p>On Windows, keep the old version until you have started the new one: 1.0.0 and later find your photos and settings and copy them. On a Mac, on Linux or with Docker, follow <a href="{REPO}#get-it">the guide</a>.</p>
{chr(10).join(out)}
</main>
{SIGN}
</body>
</html>
'''


SIGN = ('<footer><p class="by"><img src="icon.svg" width="40" height="40" alt=""><span>Made with <span class="heart" role="img" aria-label="love">&#9829;</span> by Smit<small>&copy; 2026 Smit</small></span></p>'
        f'<span>Home Hub by Phoenix Solutions, MIT licence</span><a href="versions.html">All versions</a><a href="{REPO}">Source code</a><a href="{REPO}/issues">Report a problem</a><a href="privacy.html">Privacy</a></footer>')

if __name__ == "__main__":
    with open(os.path.join(ROOT, "docs", "versions.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page())
