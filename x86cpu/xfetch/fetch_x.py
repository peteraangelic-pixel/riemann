#!/usr/bin/env python3
"""Pobieranie posta X i komentarzy z runnera GitHub Actions (ubuntu-latest).

Metody (wszystko laduje do ./out/):
  1. publish.twitter.com/oembed          -> JSON z trescia posta (bez logowania)
  2. cdn.syndication.twimg.com/tweet-result (z tokenem jak w embedach) -> JSON posta
  3. r.jina.ai reader                     -> markdown strony x.com (serwery jina)
  4. mirrory Nitter                       -> HTML z komentarzami
  5. Playwright + Chromium headless       -> pelna strona x.com, scroll = komentarze
"""
import json, math, pathlib, sys, urllib.request, urllib.error

STATUS_ID = "2137308001497186517"
SCREEN_NAME = "naumov_0"
X_URL = f"https://x.com/{SCREEN_NAME}/status/{STATUS_ID}"
OUT = pathlib.Path(__file__).parent / "out"
OUT.mkdir(exist_ok=True)

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

def http_get(url, timeout=40, headers=None):
    h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()

def save(name, data):
    if isinstance(data, str):
        data = data.encode("utf-8", "replace")
    (OUT / name).write_bytes(data)
    print(f"[ok] {name} ({len(data)} bajtow)")

def save_err(name, e):
    (OUT / name).write_text(f"{type(e).__name__}: {e}\n")
    print(f"[err] {name}: {e}")

def syndication_token(tweet_id: str) -> str:
    # znany algorytm tokena z embedow Twittera
    return ((int(tweet_id) / 1e15) * math.pi).__str__().replace("0", "").replace(".", "") if False else \
        str((int(tweet_id) / 1e15) * math.pi).replace("0", "").replace(".", "")

def main():
    results = {}

    # 1. oEmbed - oficjalny endpoint, daje tresc posta bez logowania
    try:
        st, data = http_get(f"https://publish.twitter.com/oembed?url={X_URL}&omit_script=true")
        save("01_oembed.json", data)
        j = json.loads(data)
        results["oembed_author"] = j.get("author_name")
        results["oembed_html"] = j.get("html", "")[:2000]
    except Exception as e:
        save_err("01_oembed.err", e); results["oembed"] = f"FAIL {e}"

    # 2. syndication tweet-result (jak w embedach)
    try:
        tok = syndication_token(STATUS_ID)
        url = f"https://cdn.syndication.twimg.com/tweet-result?id={STATUS_ID}&token={tok}&lang=en"
        st, data = http_get(url)
        save("02_syndication.json", data)
        j = json.loads(data)
        results["tweet_text"] = j.get("text")
        results["tweet_user"] = (j.get("user") or {}).get("screen_name")
        results["tweet_created"] = j.get("created_at")
    except Exception as e:
        save_err("02_syndication.err", e); results["syndication"] = f"FAIL {e}"

    # 3. jina.ai reader - markdown strony (potrafi zobaczyc tez czesc odpowiedzi)
    for base in ("https://r.jina.ai/", "https://r.jina.ai/http://r.jina.ai/"):
        try:
            st, data = http_get(base + X_URL, timeout=60)
            save("03_jina.md", data)
            results["jina_len"] = len(data)
            break
        except Exception as e:
            save_err("03_jina.err", e); results["jina"] = f"FAIL {e}"

    # 3b. fxtwitter / vxtwitter API (JSON z trescia posta)
    for name, url in (
        ("03b_fxtwitter.json", f"https://api.fxtwitter.com/{SCREEN_NAME}/status/{STATUS_ID}"),
        ("03c_vxtwitter.json", f"https://api.vxtwitter.com/Twitter/status/{STATUS_ID}"),
    ):
        try:
            st, data = http_get(url, timeout=30)
            save(name, data)
            j = json.loads(data)
            t = j.get("tweet") or j
            if isinstance(t, dict) and t.get("text"):
                results["api_text"] = t.get("text")
        except Exception as e:
            save_err(name.replace(".json", ".err"), e)

    # 4. mirrory Nitter (HTML z watkiem i komentarzami)
    mirrors = [
        "https://nitter.poast.org",
        "https://nitter.privacydev.net",
        "https://nitter.tiekoetter.com",
        "https://nitter.space",
        "https://lightbrd.com",
        "https://nitter.1d4.us",
        "https://nitter.kavin.rocks",
    ]
    for i, m in enumerate(mirrors):
        try:
            st, data = http_get(f"{m}/{SCREEN_NAME}/status/{STATUS_ID}", timeout=30)
            save(f"04_nitter_{i}_{m.split('//')[1].split('.')[1]}.html", data)
            results.setdefault("nitter_ok", []).append(m)
        except Exception as e:
            save_err(f"04_nitter_{i}_{m.split('//')[1].split('.')[1]}.err", e)

    # 5. Playwright + Chromium - pelna strona, scroll i ekstrakcja komentarzy
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
            ctx = browser.new_context(
                user_agent=UA, viewport={"width": 1280, "height": 2000},
                locale="en-US",
            )
            page = ctx.new_page()
            page.goto(X_URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(9000)
            # scrollujemy, zeby X doladowal odpowiedzi (replies)
            for i in range(25):
                page.mouse.wheel(0, 2500)
                page.wait_for_timeout(1200)
            page.wait_for_timeout(4000)
            save("05_x_page.html", page.content())
            save("05_x_page.txt", page.inner_text("body"))
            # ekstrakcja artykulow (post + replies)
            try:
                arts = page.query_selector_all("article[data-testid='tweet']")
                tweets = []
                for a in arts[:80]:
                    try:
                        tweets.append(a.inner_text())
                    except Exception:
                        pass
                save("06_x_tweets.txt", "\n\n----\n\n".join(tweets))
                results["x_articles"] = len(tweets)
            except Exception as e:
                save_err("06_x_tweets.err", e)
            save("07_x_title.txt", page.title())
            browser.close()
        results["playwright"] = "OK"
    except Exception as e:
        save_err("05_playwright.err", e); results["playwright"] = f"FAIL {e}"

    save("00_summary.json", json.dumps(results, indent=2, ensure_ascii=False))
    print("\n=== SUMMARY ===")
    print(json.dumps(results, indent=2, ensure_ascii=False)[:4000])

if __name__ == "__main__":
    sys.exit(main())
