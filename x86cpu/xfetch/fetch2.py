#!/usr/bin/env python3
"""Runda 2: komentarze + wideo z posta X (runner Actions ma pelny internet).

  1. syndication API z poprawnym tokenem base36
  2. mirrory pokazujace odpowiedzi: sotwe, twstalker, xcancel, threadreader
  3. Playwright (poprawione wywolanie python -m pip / python)
  4. wideo: pobierz mp4 + miniaturka, ffmpeg -> klatki jpg, faster-whisper -> transkrypcja
Wyniki do ./out2/ (commituje je workflow).
"""
import json, math, os, re, pathlib, subprocess, sys, urllib.request

STATUS_ID = "2137308001497186517"
SCREEN_NAME = "naumov_0"
X_URL = f"https://x.com/{SCREEN_NAME}/status/{STATUS_ID}"
OUT = pathlib.Path(__file__).parent / "out2"
OUT.mkdir(exist_ok=True)

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

def http_get(url, timeout=45, headers=None, dest=None):
    h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    if headers: h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        print(f"[ok] {url[:90]} -> {len(data)} B")
        if dest: (OUT / dest).write_bytes(data)
        return data

def try_get(url, dest, **kw):
    try: return http_get(url, dest=dest, **kw)
    except Exception as e:
        (OUT / dest.replace(".", ".err.", 1) if dest else "err.txt").write_text(f"{url}\n{type(e).__name__}: {e}\n")
        print(f"[err] {url[:90]}: {e}")
        return None

def to36(x):
    chars = "0123456789abcdefghijklmnopqrstuvwxyz"
    i, f = int(x), x - int(x)
    s, n = "", i
    while n: s = chars[n % 36] + s; n //= 36
    if not s: s = "0"
    if f > 0:
        s += "."
        for _ in range(12):
            f *= 36; d = int(f); s += chars[d]; f -= d
    return s

def main():
    summary = {}

    # 1. syndication z tokenem base36 (algorytm z embedow Twittera)
    tok = re.sub(r"0+|\.", "", to36((int(STATUS_ID) / 1e15) * math.pi))
    for url in (
        f"https://cdn.syndication.twimg.com/tweet-result?id={STATUS_ID}&token={tok}&lang=en",
        f"https://cdn.syndication.twimg.com/tweet-result?id={STATUS_ID}&lang=en",
    ):
        d = try_get(url, "10_syndication.json")
        if d:
            try:
                j = json.loads(d)
                summary["syndication_text"] = j.get("text")
                summary["syndication_keys"] = list(j.keys())
            except Exception: pass
            break

    # 2. mirrory z odpowiedziami
    mirrors = {
        "20_sotwe.html": f"https://www.sotwe.com/twitter/{SCREEN_NAME}/status/{STATUS_ID}",
        "21_twstalker.html": f"https://www.twstalker.com/{SCREEN_NAME}/status/{STATUS_ID}",
        "22_xcancel.html": f"https://xcancel.com/{SCREEN_NAME}/status/{STATUS_ID}",
        "23_threadreader.html": f"https://threadreaderapp.com/thread/{STATUS_ID}.html",
        "24_fxtwitter_web.html": f"https://fxtwitter.com/{SCREEN_NAME}/status/{STATUS_ID}",
        "25_syndication_timeline.json": f"https://cdn.syndication.twimg.com/timeline/profile?screen_name={SCREEN_NAME}",
    }
    for dest, url in mirrors.items():
        try_get(url, dest)

    # API fxtwitter: czy istnieja endpointy na replies/quotes?
    for dest, url in {
        "26_fxt_replies.json": f"https://api.fxtwitter.com/{SCREEN_NAME}/status/{STATUS_ID}/replies",
        "27_fxt_quotes.json": f"https://api.fxtwitter.com/{SCREEN_NAME}/status/{STATUS_ID}/quotes",
        "28_fxt_status.json": f"https://api.fxtwitter.com/status/{STATUS_ID}",
    }.items():
        try_get(url, dest)

    # 3. Playwright (naprawione: python -m pip install, uruchomienie przez python)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            ctx = browser.new_context(user_agent=UA, viewport={"width": 1280, "height": 2400}, locale="en-US")
            page = ctx.new_page()
            try:
                page.goto(X_URL, wait_until="domcontentloaded", timeout=60000)
            except Exception as e:
                print("[warn] goto:", e)
            page.wait_for_timeout(10000)
            for _ in range(30):
                page.mouse.wheel(0, 3000); page.wait_for_timeout(1000)
            page.wait_for_timeout(5000)
            (OUT / "30_x_page.html").write_bytes(page.content().encode())
            (OUT / "31_x_page.txt").write_text(page.inner_text("body"))
            arts = page.query_selector_all("article")
            texts = []
            for a in arts[:120]:
                try: texts.append(a.inner_text())
                except Exception: pass
            (OUT / "32_x_articles.txt").write_text("\n\n----\n\n".join(texts))
            summary["x_articles"] = len(texts)
            browser.close()
        summary["playwright"] = "OK"
    except Exception as e:
        (OUT / "30_playwright.err").write_text(f"{type(e).__name__}: {e}")
        summary["playwright"] = f"FAIL {e}"

    # 4. wideo: mp4 (720x900) + miniaturka + klatki + transkrypcja
    try:
        vid = "https://video.twimg.com/amplify_video/2137307517302579200/vid/avc1/720x900/dkGcSa1iXqVbhImD.mp4?tag=29"
        http_get(vid, dest="40_video_720p.mp4", timeout=120)
        http_get("https://pbs.twimg.com/amplify_video_thumb/2137307517302579200/img/MllcqxQeTLQOtHpy.jpg",
                 dest="41_thumb.jpg", timeout=60)
        frames = OUT / "frames"; frames.mkdir(exist_ok=True)
        r = subprocess.run(["ffmpeg", "-y", "-i", str(OUT / "40_video_720p.mp4"),
                            "-vf", "fps=1/4,scale=720:-1", str(frames / "f_%02d.jpg")],
                           capture_output=True, text=True, timeout=300)
        summary["ffmpeg_rc"] = r.returncode
        n = len(list(frames.glob("*.jpg")))
        summary["frames"] = n
        # audio -> transkrypcja
        r2 = subprocess.run(["ffmpeg", "-y", "-i", str(OUT / "40_video_720p.mp4"),
                             "-vn", "-ac", "1", "-ar", "16000", str(OUT / "42_audio.wav")],
                            capture_output=True, text=True, timeout=300)
        if r2.returncode == 0 and (OUT / "42_audio.wav").exists():
            try:
                from faster_whisper import WhisperModel
                model = WhisperModel("small", device="cpu", compute_type="int8")
                segs, info = model.transcribe(str(OUT / "42_audio.wav"), language="en")
                txt = "\n".join(f"[{s.start:6.1f}s] {s.text}" for s in segs)
                (OUT / "43_transcript.txt").write_text(f"lang={info.language} p={info.language_probability:.2f}\n{txt}\n")
                summary["transcript_len"] = len(txt)
            except Exception as e:
                (OUT / "43_transcript.err").write_text(f"{type(e).__name__}: {e}")
                summary["transcript"] = f"FAIL {e}"
    except Exception as e:
        (OUT / "40_video.err").write_text(f"{type(e).__name__}: {e}")
        summary["video"] = f"FAIL {e}"

    (OUT / "00_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print("\n=== SUMMARY ===\n" + json.dumps(summary, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
