#!/usr/bin/env python3
"""Runda 6: strona autora xp0.dev (link z posta: pelne dane benchmarku 64-bit processor).
Crawl ograniczony do domeny xp0.dev, max 25 stron. Wyniki do ./out7/."""
import json, pathlib, re, urllib.request, urllib.parse

OUT = pathlib.Path(__file__).parent / "out7"
OUT.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
seen = set()
queue = ["https://xp0.dev/", "https://xp0.dev/64-bit-processor"]

def get(url, dest=None, timeout=45):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            ct = r.headers.get("Content-Type", "")
        print(f"[ok] {url} -> {len(data)} B ({ct})")
        if dest: (OUT / dest).write_bytes(data)
        return data, ct
    except Exception as e:
        print(f"[err] {url}: {e}")
        if dest: (OUT / (dest + ".err")).write_text(f"{url}\n{type(e).__name__}: {e}\n")
        return None, ""

n = 0
while queue and n < 25:
    url = queue.pop(0)
    if url in seen: continue
    seen.add(url)
    path = re.sub(r"[^A-Za-z0-9._-]+", "_", urllib.parse.urlparse(url).path) or "index"
    data, ct = get(url, f"{n:02d}_{path}.bin")
    n += 1
    if not data or "html" not in ct: continue
    t = data.decode("utf-8", "replace")
    for href in re.findall(r'href=["\']([^"\']+)["\']', t):
        u = urllib.parse.urljoin(url, href)
        if u.startswith("https://xp0.dev") and u not in seen:
            queue.append(u)

(OUT / "00_pages.txt").write_text("\n".join(sorted(seen)))
print("pages:", len(seen))
