import re
from urllib.parse import urljoin
import urllib.request

SITE_URL = "http://tv.bdiptv.net/"
OUTPUT_M3U = "bdiptv_playlist.m3u"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Referer": SITE_URL,
}

TARGET_CHANNELS = [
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

M3U8_PATTERN = re.compile(
    r"(https?://[^\s\"'<>]+\.m3u8(?:\?[^\s\"'<>]*)?)",
    re.IGNORECASE,
)


def fetch_text(url, referer=SITE_URL):
    req = urllib.request.Request(
        url,
        headers={**HEADERS, "Referer": referer},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def slugify(name):
    return re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")


def extract_streams_from_url(url, referer=SITE_URL):
    found = []
    try:
        html = fetch_text(url, referer=referer)
    except Exception:
        return found

    for m in M3U8_PATTERN.findall(html):
        clean_url = m.replace("\\/", "/")
        if clean_url not in found:
            found.append(clean_url)

    for rel in re.findall(
        r"""(?:src|href)=["']([^"']*(?:embed|player|channel|stream|live)[^"']*)["']""",
        html,
        re.IGNORECASE,
    ):
        sub_url = urljoin(url, rel)
        if sub_url == url:
            continue
        try:
            sub_html = fetch_text(sub_url, referer=url)
            for m in M3U8_PATTERN.findall(sub_html):
                clean_url = m.replace("\\/", "/")
                if clean_url not in found:
                    found.append(clean_url)
        except Exception:
            continue

    return found


def build_playlist():
    entries = []
    seen_urls = set()

    for u in extract_streams_from_url(SITE_URL, referer=SITE_URL):
        if u not in seen_urls:
            seen_urls.add(u)
            entries.append(("BDIPTV Stream", u))

    for ch_name in TARGET_CHANNELS:
        slug = slugify(ch_name)
        candidate_pages = [
            f"http://103.89.248.22:8082/{slug}/embed.html",
            urljoin(SITE_URL, f"?channel={slug}"),
            urljoin(SITE_URL, f"channel/{slug}"),
        ]
        for page in candidate_pages:
            for stream_url in extract_streams_from_url(page, referer=SITE_URL):
                if stream_url not in seen_urls:
                    seen_urls.add(stream_url)
                    entries.append((ch_name, stream_url))

    with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for name, url in entries:
            f.write(f"#EXTINF:-1,{name}\n")
            f.write(f"#EXTVLCOPT:http-referrer={SITE_URL}\n")
            f.write(f'#EXTVLCOPT:http-user-agent={HEADERS["User-Agent"]}\n')
            f.write(f"{url}\n")

    print(f"[UPDATED] {len(entries)} streams saved to {OUTPUT_M3U}")


if __name__ == "__main__":
    build_playlist()
