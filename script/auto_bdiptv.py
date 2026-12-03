from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import os
import re
import urllib.parse
import urllib.request

BASE_URL = "http://tv.bdiptv.net/"
OUTPUT_M3U = "BDIPTV.m3u"
OWNER_NAME = "Shawon"
TELEGRAM_LINK = "https://t.me/+VqDOF_-beaQyMWY1"

DEFAULT_HOST = "103.89.248.26:8082"
DEFAULT_TOKEN = (
    "1b25bd98586af033104fd21d4625ef74385a60d1-"
    "bb5781543584f71ba0ebc58d1269971a-1796286124-1796275324"
)
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)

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

STREAM_REGEX = re.compile(
    r"""(https?://[^\s"'<>]+/(?:index\.fmp4\.m3u8|embed\.html)\?token=[^\s"'<>]+)""",
    re.IGNORECASE,
)


def clean_host_token():
    host = (os.getenv("BDIPTV_HOST") or DEFAULT_HOST).strip()
    token = (os.getenv("BDIPTV_TOKEN") or DEFAULT_TOKEN).strip()

    m_host = re.search(r"https?://([^/\s]+)", host)
    if m_host:
        host = m_host.group(1)

    if "token=" in token:
        token = token.split("token=", 1)[1].split("&", 1)[0].strip()

    return host, token


def build_target_url(play_url):
    proxy = (os.getenv("BDIPTV_PROXY") or "").strip()
    if not proxy:
        return play_url
    if "{url}" in proxy:
        return proxy.replace("{url}", urllib.parse.quote(play_url, safe=""))
    sep = "&" if "?" in proxy else "?"
    return f"{proxy}{sep}url={urllib.parse.quote(play_url, safe='')}"


def fetch_channel_stream(name, slug):
    play_url = f"{BASE_URL}play.php?stream={slug}"
    target_url = build_target_url(play_url)
    req = urllib.request.Request(
        target_url,
        headers={
            "User-Agent": USER_AGENT,
            "Referer": BASE_URL,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return None

    matches = STREAM_REGEX.findall(html)
    if not matches:
        return None

    raw_link = matches[0].replace("\\/", "/")
    token_part = raw_link.split("token=", 1)[1].split("&", 1)[0]
    host_base = re.split(r"/(?:embed\.html|index\.fmp4\.m3u8)", raw_link, maxsplit=1)[0]
    m3u8_url = f"{host_base}/index.fmp4.m3u8?token={token_part}"
    ref_url = f"{host_base}/embed.html?token={token_part}&remote=no_check_ip"
    return (name, m3u8_url, ref_url)


def main():
    bd_now = datetime.now(timezone(timedelta(hours=6)))
    bd_time = bd_now.strftime("%Y-%m-%d %H:%M:%S")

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

    results = []
    host, token = clean_host_token()

    for name, slug in CHANNELS:
        if slug in fetched_map:
            results.append(fetched_map[slug])
        elif host and token:
            url = f"http://{host}/{slug}/index.fmp4.m3u8?token={token}"
            ref = f"http://{host}/{slug}/embed.html?token={token}&remote=no_check_ip"
            results.append((name, url, ref))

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
