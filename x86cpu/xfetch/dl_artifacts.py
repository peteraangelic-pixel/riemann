#!/usr/bin/env python3
"""Pobiera artefakty z wczesniejszych runow workflow 'browse-x-status'
(runner ma pelny internet, wiec redirect do Azure blob storage dziala).
Zapisuje rozpakowane pliki do ./out5/."""
import io, json, os, pathlib, urllib.request, zipfile

REPO = "peteraangelic-pixel/riemann"
RUN_IDS = [52445307661, 52444430601, 52444526774, 52444730376, 52444882972, 52445051540]
OUT = pathlib.Path(__file__).parent / "out5"
OUT.mkdir(exist_ok=True)
TOKEN = os.environ["GH_TOKEN"]

def api(url):
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "xfetch",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

for run in RUN_IDS:
    try:
        arts = json.loads(api(f"https://api.github.com/repos/{REPO}/actions/runs/{run}/artifacts"))
        for a in arts.get("artifacts", []):
            name = a["name"]
            print(f"run {run}: artefakt {name} ({a['size_in_bytes']} B)")
            data = api(a["archive_download_url"])  # redirect do Azure -> runner go pobiera
            z = zipfile.ZipFile(io.BytesIO(data))
            d = OUT / f"run{run}_{name}"
            z.extractall(d)
            for p in sorted(d.rglob("*")):
                if p.is_file():
                    print("  ", p.relative_to(d), p.stat().st_size)
    except Exception as e:
        print(f"run {run}: FAIL {type(e).__name__}: {e}")
        (OUT / f"run{run}.err").write_text(f"{type(e).__name__}: {e}")
print("done")
