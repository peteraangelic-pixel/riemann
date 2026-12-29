#!/usr/bin/env python3
"""Runda 7: xp0.dev - main chunk + chunki tras + endpointy danych. Wyniki do ./out8/."""
import pathlib, re, urllib.request

OUT = pathlib.Path(__file__).parent / "out8"
OUT.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

def get(url, dest=None, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        print(f"[ok] {url} -> {len(data)} B")
        if dest: (OUT / dest).write_bytes(data)
        return data.decode("utf-8", "replace")
    except Exception as e:
        print(f"[err] {url}: {e}")
        if dest: (OUT / (dest + ".err")).write_text(f"{url}\n{type(e).__name__}: {e}\n")
        return None

main = get("https://xp0.dev/assets/main-dJLjky3n.js", "main.js")
if main:
    chunks = sorted(set(re.findall(r'import\("\./([A-Za-z0-9._-]+\.js)"\)', main)))
    chunks += sorted(set(re.findall(r'"\./(assets/[A-Za-z0-9._-]+\.js)"', main)))
    print("chunks:", chunks[:20])
    for c in chunks[:30]:
        u = c if c.startswith("assets/") else "assets/" + c
        get(f"https://xp0.dev/{u}", "chunk_" + c.replace("/", "_"))
    # zbierz wszystkie podejrzane endpointy ze wszystkich chunkow
    eps = set()
    for pat in (r'"(/[a-zA-Z0-9_./-]{3,80})"', r'`(/[^`]{3,80})`'):
        for m in re.finditer(pat, main):
            p = m.group(1)
            if any(k in p.lower() for k in ("api", "data", ".json", "sample", "trajector", "run", "electronics", "task")):
                eps.add(p)
    print("endpoints:", sorted(eps)[:40])
    for i, e in enumerate(sorted(eps)[:40]):
        get("https://xp0.dev" + e, f"ep{i}_" + e.strip("/").replace("/", "_")[:80])
