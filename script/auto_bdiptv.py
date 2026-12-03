from datetime import datetime, timedelta, timezone
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_URL = "http://tv.bdiptv.net/"
OUTPUT_M3U = "BDIPTV.m3u"
OWNER_NAME = "Shawon"
TELEGRAM_LINK = "https://t.me/+VqDOF_-beaQyMWY1"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)

# আপনার দেওয়া HTML থেকে পাওয়া সঠিক চ্যানেল ও স্লাগ লিস্ট
CHANNELS = [
    ("1 LIVE", "1LIVE"),
    ("2 LIVE", "2LIVE"),
    ("LIVE FOOTBALL", "LIVE-FOOTBALL"),
    ("LIVE FOOTBALL 1", "LIVE-FOOTBALL-1"),
    ("LIVE CRICKET", "LIVE-CRICKET"),
    ("LIVE CRICKET 1", "LIVE-CRICKET-1"),
    ("Star Sports 1", "STAR-SPORTS-1"),
    ("Star Sports 2", "STAR-SPORTS-2"),
    ("T SPORTS", "T-SPORTS"),
    ("PTV SPORTS", "PTV"),
    ("AFGAN SPORTS", "Afgan-Sports"),
    ("SUPER SPORTS CRICKET", "SUPERSPORTS-CRICKET"),
    ("SUPER SPORTS FOOTBALL", "SUPERSPORTS-FOOTBALL"),
    ("SUPER SPORTS LALIGA", "SUPERSPORTS-LALIGA"),
    ("PREMIER LEAGUE", "SUPERSPORTS-PREMIER-LEAGUE"),
    ("SPORTV", "Sportv"),
    ("SSC 1", "SSC1"),
    ("GEO SPORTS", "GEO-SPORTS"),
    ("MUTV", "MUTV"),
    ("BEIN SPORTS 1", "Bein-hd"),
    ("BEIN SPORTS 2", "BEIN-SPORTS-2"),
    ("BEIN SPORTS 3", "BEIN-SPORTS-3"),
]

# play.php পেজের ভেতর থেকে m3u8 বা embed লিংক ধরার প্যাটার্ন
STREAM_REGEX = re.compile(
    r"""(https?://[^\s"'<>]+/(?:index\.fmp4\.m3u8|embed\.html)\?token=[^\s"'<>]+)""",
    re.IGNORECASE,
)


def fetch_channel_stream(name, slug):
    play_url = f"{BASE_URL}play.php?stream={slug}"
    req = urllib.request.Request(
        play_url,
        headers={
            "User-Agent": USER_AGENT,
            "Referer": BASE_URL,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"[ERR] {name} ({slug}): {e}")
        return None

    matches = STREAM_REGEX.findall(html)
    if not matches:
        return None

    raw_link = matches[0].replace("\\/", "/")
    # যদি embed.html লিংক পায়, তবে সেটিকে index.fmp4.m3u8 তে রূপান্তর করা
    if "embed.html" in raw_link:
        token_part = raw_link.split("token=", 1)[1].split("&", 1)[0]
        host_base = raw_link.split("/embed.html", 1)[0]
        m3u8_url = f"{host_base}/index.fmp4.m3u8?token={token_part}"
        ref_url = f"{host_base}/embed.html?token={token_part}&remote=no_check_ip"
    else:
        m3u8_url = raw_link
        token_part = raw_link.split("token=", 1)[1].split("&", 1)[0]
        host_base = raw_link.split("/index.fmp4.m3u8", 1)[0]
        ref_url = f"{host_base}/embed.html?token={token_part}&remote=no_check_ip"

    print(f"[OK] {name} -> {m3u8_url}")
    return (name, m3u8_url, ref_url)


def main():
    bd_now = datetime.now(timezone(timedelta(hours=6)))
    bd_time = bd_now.strftime("%Y-%m-%d %H:%M:%S")

    results = []
    # কাস্টম অর্ডার ধরে রাখার জন্য dict ব্যবহার
    fetched_map = {}

    with ThreadPoolExecutor(max_workers=10) as pool:
        future_to_slug = {
            pool.submit(fetch_channel_stream, name, slug): slug
            for name, slug in CHANNELS
        }
        for fut in as_completed(future_to_slug):
            slug = future_to_slug[fut]
            res = fut.result()
            if res:
                fetched_map[slug] = res

    for name, slug in CHANNELS:
        if slug in fetched_map:
            results.append(fetched_map[slug])

    out_lines = [
        "#EXTM3U",
        "# ==========================================",
        f"# Developed by: {OWNER_NAME}",
        f"# Telegram: {TELEGRAM_LINK}",
        f"# Last Updated: {bd_time} (BD Time)",
        f"# Channels Count: {len(results)}",
        "# ==========================================",
        "",
    ]

    for name, url, ref in results:
        out_lines.append(f"#EXTINF:-1,{name}")
        out_lines.append(f"#EXTVLCOPT:http-referrer={ref}")
        out_lines.append(f"#EXTVLCOPT:http-user-agent={USER_AGENT}")
        out_lines.append(url)
        out_lines.append("")

    with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines).strip() + "\n")

    print(f"[DONE] Saved {len(results)} channels to {OUTPUT_M3U}")


if __name__ == "__main__":
    main()
