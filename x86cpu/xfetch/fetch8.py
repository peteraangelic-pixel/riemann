#!/usr/bin/env python3
"""Runda 8b: xp0.dev przez prawdziwy Chromium (Playwright) - przechwytujemy
 odpowiedzi /internal/electronics/*.json oraz strony taskow. Wyniki do ./out9/."""
import json, pathlib, re, sys

OUT = pathlib.Path(__file__).parent / "out9"
OUT.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

def main():
    from playwright.sync_api import sync_playwright
    captured = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(user_agent=UA, viewport={"width": 1400, "height": 2000}, locale="en-US")
        page = ctx.new_page()

        def on_response(resp):
            u = resp.url
            if "/internal/" in u or u.endswith(".json"):
                try:
                    body = resp.body()
                    captured[u] = body
                    print(f"[net] {resp.status} {u} -> {len(body)} B")
                except Exception as e:
                    print(f"[net-err] {u}: {e}")

        page.on("response", on_response)
        page.goto("https://xp0.dev/electronics/", wait_until="networkidle", timeout=90000)
        page.wait_for_timeout(5000)
        for _ in range(10):
            page.mouse.wheel(0, 2500); page.wait_for_timeout(800)
        page.wait_for_timeout(3000)
        (OUT / "electronics_page.html").write_bytes(page.content().encode())
        (OUT / "electronics_page.txt").write_text(page.inner_text("body"))

        # znajdz linki do taskow chip
        links = page.eval_on_selector_all("a[href*='/electronics/tasks/']", "els => els.map(e => e.href)")
        print("task links:", links[:20])
        for u in dict.fromkeys(links):
            if "/chip" in u or "processor" in u.lower() or True:
                try:
                    page.goto(u, wait_until="networkidle", timeout=60000)
                    page.wait_for_timeout(3000)
                    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", u)
                    (OUT / f"task_{slug}.html").write_bytes(page.content().encode())
                    (OUT / f"task_{slug}.txt").write_text(page.inner_text("body")[:200000])
                except Exception as e:
                    print(f"[task-err] {u}: {e}")
                if len([k for k in captured]) > 40:
                    break
        browser.close()

    # zapisz przechwycone JSON-y
    for u, body in captured.items():
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", u.replace("https://xp0.dev/", ""))
        (OUT / f"net_{name}").write_bytes(body)
    (OUT / "00_captured.json").write_text(json.dumps(sorted(captured), indent=1))
    print("captured:", len(captured))

if __name__ == "__main__":
    main()
