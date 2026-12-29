#!/usr/bin/env python3
"""Runda 3: komentarze przez guest API X + wideo (ffmpeg klatki + whisper) + wyszukiwarki.

Guest bearer to publiczny token klienta webowego x.com (nie sekret repo).
Wszystko tylko do odczytu publicznych danych. Wyniki do ./out3/.
"""
import json, pathlib, re, subprocess, sys, urllib.request

STATUS_ID = "2137308001497186517"
SCREEN_NAME = "naumov_0"
OUT = pathlib.Path(__file__).parent / "out3"
OUT.mkdir(exist_ok=True)

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
# publiczny bearer klienta webowego x.com
BEARER = ("Bearer AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs"
          "%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA")

def req(url, method="GET", headers=None, data=None, timeout=45):
    h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
         "Authorization": BEARER, "x-twitter-active-user": "yes",
         "x-twitter-client-language": "en"}
    if headers: h.update(headers)
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.read()

def save(name, data):
    if isinstance(data, str): data = data.encode("utf-8", "replace")
    (OUT / name).write_bytes(data)
    print(f"[ok] {name} ({len(data)} B)")

def main():
    summary = {}

    # ---- 1. guest token + timeline konwersacji (odpowiedzi) ----
    try:
        d = req("https://api.x.com/1.1/guest/activate.json", method="POST")
        guest = json.loads(d)["guest_token"]
        save("50_guest.json", d)
        print("[ok] guest_token")
        url = (f"https://api.x.com/2/timeline/conversation/{STATUS_ID}.json"
               f"?count=200&tweet_mode=extended&include_entities=true&include_user_entities=true")
        d = req(url, headers={"x-guest-token": guest})
        save("51_conversation.json", d)
        j = json.loads(d)
        entries = []
        for inst in j.get("timeline", {}).get("instructions", []):
            for e in inst.get("addEntries", {}).get("entries", []):
                entries.append(e)
            for e in inst.get("replaceEntry", {}).get("entry", {}), :
                pass
        texts = []
        for e in entries:
            c = e.get("content", {})
            item = c.get("itemContent", {}) or c.get("entryType", {})
            tr = item.get("tweet_results", {}).get("result", {})
            legacy = tr.get("legacy", {})
            if legacy:
                user = tr.get("core", {}).get("user_results", {}).get("result", {}).get("legacy", {})
                texts.append({
                    "id": tr.get("rest_id"),
                    "user": user.get("screen_name"),
                    "name": user.get("name"),
                    "text": legacy.get("full_text"),
                    "likes": legacy.get("favorite_count"),
                    "created": legacy.get("created_at"),
                    "in_reply_to": legacy.get("in_reply_to_status_id_str"),
                })
        save("52_replies.json", json.dumps(texts, indent=1, ensure_ascii=False))
        save("53_replies.txt", "\n\n----\n\n".join(
            f"@{t['user']} ({t.get('name')}): {t['text']}  [likes={t.get('likes')}]" for t in texts))
        summary["replies"] = len(texts)
    except Exception as e:
        (OUT / "50_guest.err").write_text(f"{type(e).__name__}: {e}")
        summary["guest_api"] = f"FAIL {e}"

    # ---- 2. wyszukiwarki (Bing / DuckDuckGo) ----
    for name, url in {
        "60_bing.html": "https://www.bing.com/search?q=%222137308001497186517%22+OR+naumov_0+processor+64-bit",
        "61_ddg.html": "https://html.duckduckgo.com/html/?q=naumov_0+%22design+a+64-bit+processor%22",
        "62_bing2.html": "https://www.bing.com/search?q=naumov_0+x.com+status+2137308001497186517+replies",
    }.items():
        try:
            save(name, req(url, headers={"Authorization": ""}) .decode("utf-8", "replace"))
        except Exception as e:
            (OUT / (name + ".err")).write_text(f"{type(e).__name__}: {e}")

    # ---- 3. wideo: mp4 -> klatki + audio -> whisper ----
    try:
        vid = "https://video.twimg.com/amplify_video/2137307517302579200/vid/avc1/720x900/dkGcSa1iXqVbhImD.mp4?tag=29"
        save("70_video_720p.mp4", req(vid, timeout=180))
        save("71_thumb.jpg", req("https://pbs.twimg.com/amplify_video_thumb/2137307517302579200/img/MllcqxQeTLQOtHpy.jpg", timeout=60))
        frames = OUT / "frames"; frames.mkdir(exist_ok=True)
        r = subprocess.run(["ffmpeg", "-y", "-i", str(OUT / "70_video_720p.mp4"),
                            "-vf", "fps=1/4,scale=720:-1", str(frames / "f_%02d.jpg")],
                           capture_output=True, text=True, timeout=600)
        summary["ffmpeg_frames_rc"] = r.returncode
        summary["frames"] = len(list(frames.glob("*.jpg")))
        r2 = subprocess.run(["ffmpeg", "-y", "-i", str(OUT / "70_video_720p.mp4"),
                             "-vn", "-ac", "1", "-ar", "16000", str(OUT / "72_audio.wav")],
                            capture_output=True, text=True, timeout=300)
        if r2.returncode == 0:
            from faster_whisper import WhisperModel
            model = WhisperModel("small", device="cpu", compute_type="int8")
            segs, info = model.transcribe(str(OUT / "72_audio.wav"), language="en")
            txt = "\n".join(f"[{s.start:6.1f}s] {s.text}" for s in segs)
            save("73_transcript.txt", f"lang={info.language} p={info.language_probability:.2f}\n{txt}\n")
            summary["transcript_chars"] = len(txt)
        else:
            (OUT / "73_transcript.err").write_text(r2.stderr[-2000:])
    except Exception as e:
        (OUT / "70_video.err").write_text(f"{type(e).__name__}: {e}")
        summary["video"] = f"FAIL {e}"

    (OUT / "00_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print("\n=== SUMMARY ===\n" + json.dumps(summary, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
