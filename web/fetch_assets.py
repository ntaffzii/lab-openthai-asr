"""Build-time download of the UI assets pinned in assets.lock.json (URL + hash); extracts only what the app serves.

  python fetch_assets.py <assets.lock.json> <out dir>
Fails on any hash mismatch. Output: <out>/tailwindcss (binary), <out>/basecoat/ (CSS for the compile step),
<out>/vendor/ (chart.js, fonts, icons, licences) which is copied to static/vendor.
"""

import base64
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import urllib.request

ICONS = (
    "upload mic play pause rotate-ccw rotate-cw search pencil download moon file-audio circle-check loader-circle clock git-compare".split()
)


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "lab-build"}), timeout=600) as r:
        return r.read()


def package(pin: dict) -> dict:
    blob = fetch(pin["url"])
    alg, want = pin["integrity"].split("-", 1)
    if hashlib.new(alg, blob).digest() != base64.b64decode(want):
        sys.exit(f"integrity mismatch: {pin['url']}")
    tar = tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz")
    return {m.name.removeprefix("package/"): tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}


def write(path: str, data: bytes):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def main(lock: str, out: str):
    pins = json.load(open(lock, encoding="utf-8"))
    tw = fetch(pins["tailwindcss"]["url"])
    if hashlib.sha256(tw).hexdigest() != pins["tailwindcss"]["sha256"]:
        sys.exit("sha256 mismatch: tailwindcss")
    write(f"{out}/tailwindcss", tw)
    os.chmod(f"{out}/tailwindcss", 0o755)

    base = package(pins["basecoat-css"])
    for name, data in base.items():
        if name.startswith("dist/") and name.endswith(".css"):
            write(f"{out}/basecoat/{name.removeprefix('dist/')}", data)
        if name in ("LICENSE", "LICENSE.md"):
            write(f"{out}/vendor/licenses/basecoat.txt", data)

    chart = package(pins["chart.js"])
    write(f"{out}/vendor/chart.umd.min.js", chart["dist/chart.umd.min.js"])
    write(f"{out}/vendor/licenses/chartjs.txt", chart["LICENSE.md"])

    icons = package(pins["lucide-static"])
    for n in ICONS:
        write(f"{out}/vendor/icons/{n}.svg", icons[f"icons/{n}.svg"])
    write(f"{out}/vendor/licenses/lucide.txt", icons["LICENSE"])

    for key, folder in (("@fontsource/ibm-plex-sans-thai", "plex-thai"), ("@fontsource/ibm-plex-mono", "plex-mono")):
        font = package(pins[key])
        for css in ("400.css", "600.css"):
            write(f"{out}/vendor/{folder}/{css}", font[css])
            for ref in re.findall(rb"url\(\./(files/[^)]+?\.woff2)\)", font[css]):
                write(f"{out}/vendor/{folder}/{ref.decode()}", font[ref.decode()])
        write(f"{out}/vendor/licenses/{folder}.txt", font["LICENSE"])
    print("assets ok")


if __name__ == "__main__":
    main(*sys.argv[1:3])
