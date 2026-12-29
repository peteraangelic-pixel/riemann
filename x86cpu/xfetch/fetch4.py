#!/usr/bin/env python3
"""Runda 4: komentarze przez Wayback Machine / archive.today / kolejne mirrory
Nitter + transkrypcja audio (naprawiona: wave+numpy zamiast sciezki).
Wyniki do ./out4/.
"""
import json, pathlib, sys, urllib.request, urllib.error

STATUS_ID = "2137308001497186517"
SCREEN_NAME = "naumov_0"
X_URL = f"https://x.com/{SCREEN_NAME}/status/{STATUS_ID}"
OUT = pathlib.Path(__file__).parent / "out4"
OUT.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
BEARER = ("Bearer AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs"
          "%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA")

def get(url, dest=None, timeout=60, headers=None):
    h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    if headers: h.update(headers)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        print(f"[ok] {url[:100]} -> {len(data)} B")
        if dest:
            if isinstance(data, str): data = data.encode()
            (OUT / dest).write_bytes(data)
        return data
    except Exception as e:
        print(f"[err] {url[:100]}: {e}")
        if dest: (OUT / (dest + ".err")).write_text(f"{url}\n{type(e).__name__}: {e}\n")
        return None

def main():
    summary = {}

    # ---- 1. Wayback CDX: czy status (lub with_replies) byl archiwizowany ----
    for q in (f"x.com/{SCREEN_NAME}/status/{STATUS_ID}*",
              f"twitter.com/{SCREEN_NAME}/status/{STATUS_ID}*"):
        d = get(f"https://web.archive.org/cdx/search/cdx?url={q}&output=json&limit=100&collapse=digest",
                dest="80_cdx.json")
        if d:
            try:
                rows = json.loads(d)
                summary.setdefault("wayback", []).append(rows[1:] if rows else [])
            except Exception: pass
    # pobierz najnowsze snapshoty (zwykly + with_replies + id_ raw)
    for ts_url in (
        f"https://web.archive.org/web/2026id_/{X_URL}",
        f"https://web.archive.org/web/2026id_/{X_URL}/with_replies",
        f"https://web.archive.org/web/2026/{X_URL}",
        f"https://web.archive.org/web/2026/{X_URL}/with_replies",
    ):
        get(ts_url, dest="81_wayback_" + ts_url.split("/web/")[1].split("/")[1].replace("/", "_") + ".html")

    # ---- 2. archive.today ----
    get(f"https://archive.ph/newest/{X_URL}", dest="82_archiveph.html", timeout=90)
    get(f"https://archive.ph/https://x.com/{SCREEN_NAME}/status/{STATUS_ID}*", dest="83_archiveph_list.html", timeout=90)

    # ---- 3. kolejne instancje Nitter ----
    instances = [
        "nitter.woodland.cafe", "nitter.bus-hit.me", "nitter.fdn.fr",
        "nitter.adminforge.de", "nitter.sats.rs", "nitter.moomoo.me",
        "nitter.lunar.icu", "nitter.projectsegfau.lt", "nitter.nixnet.services",
        "nitter.privacyredirect.com", "nitter.qwik.space", "nitter.catsarch.com",
        "nitter.datura.network", "nitter.7antra.com", "nitter.lucabased.xyz",
    ]
    ok = []
    for inst in instances:
        d = get(f"https://{inst}/{SCREEN_NAME}/status/{STATUS_ID}",
                dest=f"84_nitter_{inst}.html", timeout=30)
        if d and b"Log in" not in d[:4000] and b"main" in d:
            ok.append(inst)
    summary["nitter_ok"] = ok

    # ---- 4. api.x.com tylko z bearer (bez guest) ----
    for name, url in {
        "85_show.json": f"https://api.x.com/1.1/statuses/show.json?id={STATUS_ID}&tweet_mode=extended",
        "86_conv.json": f"https://api.x.com/2/timeline/conversation/{STATUS_ID}.json?count=100&tweet_mode=extended",
        "87_search.json": f"https://api.x.com/2/tweets/search/recent?query=conversation_id:{STATUS_ID}&max_results=100&tweet_mode=extended",
    }.items():
        get(url, dest=name, headers={"Authorization": BEARER})

    # ---- 5. transkrypcja audio z out3 (wave -> numpy -> whisper) ----
    try:
        import wave, numpy as np
        wav_path = pathlib.Path(__file__).parent / "out3" / "72_audio.wav"
        with wave.open(str(wav_path), "rb") as w:
            sr = w.getframerate()
            frames = w.readframes(w.getnframes())
        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        from faster_whisper import WhisperModel
        model = WhisperModel("small", device="cpu", compute_type="int8")
        segs, info = model.transcribe(audio, language="en")
        txt = "\n".join(f"[{s.start:6.1f}s] {s.text}" for s in segs)
        (OUT / "90_transcript.txt").write_text(f"lang={info.language} p={info.language_probability:.2f}\n{txt}\n")
        summary["transcript_chars"] = len(txt)
    except Exception as e:
        (OUT / "90_transcript.err").write_text(f"{type(e).__name__}: {e}")
        summary["transcript"] = f"FAIL {e}"

    (OUT / "00_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    print("\n=== SUMMARY ===\n" + json.dumps(summary, indent=2, ensure_ascii=False, default=str)[:3000])

if __name__ == "__main__":
    main()
