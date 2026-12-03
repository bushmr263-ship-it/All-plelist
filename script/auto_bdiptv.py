import re
from playwright.sync_api import sync_playwright

SITE_URL = "http://tv.bdiptv.net/"
OUTPUT_M3U = "bdiptv_playlist.m3u"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"

CHANNEL_NAMES = [
    "Star Sports 1",
    "Star Sports 2",
    "T SPORTS HD",
    "PTV sports",
    "AFGAN SPORTS",
    "SUPER SPORTS CRICKET",
    "SUPER SPORTS FOOTBALL",
    "SUPER SPORTS LALIGA",
    "PREMIER LEAGUE",
    "SOPRTV",
]


def scrape_with_browser():
    captured = {}  # channel_name -> (m3u8_url, referer)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent=USER_AGENT, ignore_https_errors=True)
        page = context.new_page()

        current_channel = ["Default"]

        def handle_request(req):
            url = req.url
            if ".m3u8" in url and "token=" in url:
                # অডিও/ভিডিও আলাদা ট্র্যাক বাদ দিয়ে মাস্টার index.fmp4.m3u8 নেওয়া
                master_url = re.sub(r"/tracks-[^/]+/", "/", url)
                referer = req.headers.get("referer", SITE_URL)
                ch = current_channel[0]
                if ch not in captured:
                    captured[ch] = (master_url, referer)
                    print(f"[CAPTURED] {ch} -> {master_url}")

        page.on("request", handle_request)

        try:
            page.goto(SITE_URL, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(4000)
        except Exception as e:
            print(f"[WARN] Initial load: {e}")

        for name in CHANNEL_NAMES:
            current_channel[0] = name
            try:
                loc = page.get_by_text(name, exact=False).first
                if loc.count() > 0:
                    loc.click(timeout=3000)
                    page.wait_for_timeout(3500)
            except Exception:
                continue

        browser.close()

    with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for ch, (url, ref) in captured.items():
            f.write(f"#EXTINF:-1,{ch}\n")
            f.write(f"#EXTVLCOPT:http-referrer={ref}\n")
            f.write(f"#EXTVLCOPT:http-user-agent={USER_AGENT}\n")
            f.write(f"{url}\n")

    print(f"[DONE] Total {len(captured)} channels saved to {OUTPUT_M3U}")


if __name__ == "__main__":
    scrape_with_browser()
