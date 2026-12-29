#!/usr/bin/env python3
"""Runda 8: xp0.dev /internal/electronics/index.json + szczegoly taskow 'chip'
(64-bit processor) + ew. zip z projektem. Wyniki do ./out9/."""
import json, pathlib, urllib.request

OUT = pathlib.Path(__file__).parent / "out9"
OUT.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
BASE = "https://xp0.dev/internal/electronics/"

HDRS = {
    "User-Agent": UA,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://xp0.dev/electronics/",
    "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin", "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}

def get(url, dest=None, timeout=120, binary=False, accept=None):
    h = dict(HDRS)
    if accept: h["Accept"] = accept
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        print(f"[ok] {url} -> {len(data)} B")
        if dest: (OUT / dest).write_bytes(data)
        return data if binary else data.decode("utf-8", "replace")
    except Exception as e:
        print(f"[err] {url}: {e}")
        if dest: (OUT / (dest + ".err")).write_text(f"{url}\n{type(e).__name__}: {e}\n")
        return None

idx = get(BASE + "index.json", "index.json", accept="application/json") or get(BASE + "index.json?x=1", "index2.json", accept="application/json")
if idx:
    try:
        j = json.loads(idx)
        tasks = j.get("tasks") or {}
        runs = j.get("runs") or {}
        print("tasks:", len(tasks), "runs:", len(runs))
        summary = []
        for tid, t in tasks.items():
            if isinstance(t, dict):
                summary.append({k: t.get(k) for k in ("id","name","area","bytes","description","title") if k in t})
        (OUT / "tasks_summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
        chip = [t for t in tasks.values() if isinstance(t, dict) and t.get("area") == "chip"]
        print("chip tasks:", [(t.get("id"), t.get("name"), t.get("bytes")) for t in chip])
        for t in chip:
            tid = t.get("id")
            for cand in (f"{tid}.json", f"tasks/{tid}.json", f"{tid}/index.json"):
                d = get(BASE + cand, f"task_{tid}_" + cand.replace("/", "_"))
                if d and d.strip().startswith("{"):
                    break
            # zip z projektem (projekt procesora!) - tylko male, bez wieszania
            z = get(BASE + f"{tid}.zip", f"{tid}.zip", timeout=45, binary=True)
            if z and len(z) < 5_000_000:
                print("zip saved", tid, len(z))
            elif z:
                print("zip za duzy, pomijam:", tid, len(z))
                (OUT / f"{tid}.zip").unlink(missing_ok=True)
        # runs (wyniki modeli)
        (OUT / "runs_raw.json").write_text(json.dumps(runs, indent=1, ensure_ascii=False)[:2_000_000])
    except Exception as e:
        (OUT / "index_parse.err").write_text(f"{type(e).__name__}: {e}\n{idx[:500]}")
print("done")
