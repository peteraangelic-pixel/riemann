#!/usr/bin/env python3
"""Runda 5: kolejne proby komentarzy - translate.goog proxy, wiecej Nitter,
site: wyszukiwarki, RSSHub. Wyniki do ./out6/."""
import pathlib, urllib.request, json

STATUS_ID = "2137308001497186517"
SCREEN_NAME = "naumov_0"
X_URL = f"https://x.com/{SCREEN_NAME}/status/{STATUS_ID}"
OUT = pathlib.Path(__file__).parent / "out6"
OUT.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

def get(url, dest=None, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        print(f"[ok] {url[:100]} -> {len(data)} B")
        if dest: (OUT / dest).write_bytes(data)
        return data
    except Exception as e:
        print(f"[err] {url[:100]}: {e}")
        if dest: (OUT / (dest + ".err")).write_text(f"{url}\n{type(e).__name__}: {e}\n")
        return None

# 1. Google Translate proxy (renderuje strone po stronie Google)
get(f"https://x-com.translate.goog/{SCREEN_NAME}/status/{STATUS_ID}?_x_tr_sl=en&_x_tr_tl=pl&_x_tr_hl=en",
    "A1_translate_goog.html", timeout=90)
get(f"https://x-com.translate.goog/{SCREEN_NAME}/status/{STATUS_ID}/with_replies?_x_tr_sl=en&_x_tr_tl=pl",
    "A2_translate_goog_replies.html", timeout=90)

# 2. duza lista instancji Nitter
instances = [
    "nitter.private.coffee", "nitter.dark.engineer", "nitter.foobar.vip",
    "nitter.mstdn.social", "nitter.tedomum.net", "nitter.owacon.moe",
    "nitter.vxempire.xyz", "nitter.pussthecat.org", "nitter.drgnz.club",
    "nitter.eastyang.top", "nitter.in.projectsegfau.lt", "nitter.oisan.ca",
    "nitter.haider.name", "nitter.sergiocarlos.net", "nitter.namazso.eu",
    "nitter.hyperreal.coffee", "nitter.baczek.me", "nitter.lunar.icu",
    "nitter.metaljoint.com", "nitter.sneed.cafe", "nitter.privacydev.net",
]
ok = []
for i, inst in enumerate(instances):
    d = get(f"https://{inst}/{SCREEN_NAME}/status/{STATUS_ID}", f"A3_nitter_{i}_{inst}.html", timeout=25)
    if d and len(d) > 5000 and b"tweet-content" in d:
        ok.append(inst)
print("nitter_ok:", ok)

# 3. wyszukiwarki site:
get("https://www.bing.com/search?q=site%3Ax.com+%222137308001497186517%22&count=50",
    "B1_bing_site.html")
get("https://html.duckduckgo.com/html/?q=site%3Atwitter.com+naumov_0+%22processor%22",
    "B2_ddg_site.html")
get(f"https://www.bing.com/search?q=%22naumov_0%22+processor+%22CVA6%22+OR+%22Astra%22+OR+%22Opus%22",
    "B3_bing_naumov.html")

# 4. RSSHub (publiczne instancje)
for i, base in enumerate(["https://rsshub.app", "https://rsshub.rssforever.com", "https://rsshub.ktachibana.party"]):
    get(f"{base}/twitter/status/{STATUS_ID}", f"C{i}_rsshub.json", timeout=40)

(OUT / "00_summary.json").write_text(json.dumps({"nitter_ok": ok}, indent=2))
