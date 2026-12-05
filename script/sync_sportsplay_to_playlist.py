import json
import os
import re
from urllib.parse import urljoin
import requests

BASE_URL = "https://sportsplaybd.pages.dev/"
PLAYLIST_PATH = "playlist.m3u"
FALLBACK_SOURCES_PATH = "script/sportsplay_sources.json"

START_MARKER = "# === SPORTSPLAY SYNC START ==="
END_MARKER = "# === SPORTSPLAY SYNC END ==="

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": BASE_URL,
    "Origin": "https://sportsplaybd.pages.dev",
}


def fetch_text(url: str, timeout: int = 15) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    return resp.text


def clean_title(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw)
    text = re.sub(r"&[a-zA-Z0-9#]+;", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_media_urls(text: str, base: str = BASE_URL) -> list:
    patterns = [
        r"""https?://[^\s"'<>\\]+\.m3u8[^\s"'<>\\]*""",
        r"""https?://[^\s"'<>\\]+\.mpd[^\s"'<>\\]*""",
        r"""//[^\s"'<>\\]+\.m3u8[^\s"'<>\\]*""",
        r"""//[^\s"'<>\\]+\.mpd[^\s"'<>\\]*""",
    ]
    found = []
    seen = set()
    for pat in patterns:
        for match in re.findall(pat, text, flags=re.IGNORECASE):
            full_url = urljoin(base, match.replace("\\/", "/"))
            if full_url not in seen:
                seen.add(full_url)
                found.append(full_url)
    return found


def extract_event_links(home_html: str) -> list:
    events = []
    seen_urls = set()

    # <a> ট্যাগ থেকে ইভেন্ট বা লাইভ পেজের লিংক ও নাম বের করা
    for href, inner in re.findall(
        r"""<a[^>]+href=["']([^"']+)["'][^>]*>(.*?)</a>""",
        home_html,
        flags=re.IGNORECASE | re.DOTALL,
    ):
        title = clean_title(inner)
        if not title or len(title) < 3:
            continue
        if any(skip in title.lower() for skip in ["telegram", "whatsapp", "upcoming", "recent"]):
            continue
        full_href = urljoin(BASE_URL, href)
        if "sportsplaybd.pages.dev" in full_href and full_href not in seen_urls:
            seen_urls.add(full_href)
            events.append({"name": title, "url": full_href})

    # Hash route (#live-...) বা JSON/JS অবজেক্টে থাকা ম্যাচ/স্ট্রিম তথ্য খোঁজা
    for slug in re.findall(r"""#live-[a-zA-Z0-9_-]+""", home_html):
        full_href = urljoin(BASE_URL, slug)
        if full_href not in seen_urls:
            seen_urls.add(full_href)
            nice_name = slug.replace("#live-", "").replace("-", " ").title()
            events.append({"name": nice_name, "url": full_href})

    return events


def discover_streams_auto() -> list:
    channels = []
    seen_stream_urls = set()

    try:
        home_html = fetch_text(BASE_URL)
    except Exception as e:
        print(f"Home page fetch failed: {e}")
        return channels

    # হোমপেজ বা inline script-এ সরাসরি কোনো .m3u8/.mpd থাকলে ধরা
    for idx, m_url in enumerate(extract_media_urls(home_html, BASE_URL), start=1):
        if m_url not in seen_stream_urls:
            seen_stream_urls.add(m_url)
            channels.append({
                "name": f"SportsPlay Live {idx}",
                "group": "Sports",
                "url": m_url,
                "referrer": BASE_URL,
                "origin": "https://sportsplaybd.pages.dev",
            })

    # স্ক্রিপ্ট ফাইলগুলোর ভেতরে কোনো stream URL বা API endpoint আছে কি না দেখা
    script_srcs = re.findall(
        r"""<script[^>]+src=["']([^"']+)["']""",
        home_html,
        flags=re.IGNORECASE,
    )
    for src in script_srcs[:10]:
        s_url = urljoin(BASE_URL, src)
        try:
            js_text = fetch_text(s_url, timeout=10)
            for idx, m_url in enumerate(extract_media_urls(js_text, s_url), start=1):
                if m_url not in seen_stream_urls:
                    seen_stream_urls.add(m_url)
                    channels.append({
                        "name": f"SportsPlay Stream {idx}",
                        "group": "Sports",
                        "url": m_url,
                        "referrer": BASE_URL,
                        "origin": "https://sportsplaybd.pages.dev",
                    })
        except Exception:
            continue

    # ইভেন্ট পেজগুলোর ভেতরে ঢুকে স্ট্রিম খোঁজা
    events = extract_event_links(home_html)
    for ev in events[:25]:
        ev_name = ev["name"]
        ev_page = ev["url"]
        try:
            ev_html = fetch_text(ev_page, timeout=10)
            media_list = extract_media_urls(ev_html, ev_page)

            # পেজের ভেতরে iframe থাকলে তার ভেতরেও স্ট্রিম দেখা
            iframes = re.findall(
                r"""<iframe[^>]+src=["']([^"']+)["']""",
                ev_html,
                flags=re.IGNORECASE,
            )
            for iframe_src in iframes[:3]:
                if_url = urljoin(ev_page, iframe_src)
                try:
                    if_html = fetch_text(if_url, timeout=10)
                    media_list.extend(extract_media_urls(if_html, if_url))
                except Exception:
                    continue

            for idx, m_url in enumerate(media_list, start=1):
                if m_url not in seen_stream_urls:
                    seen_stream_urls.add(m_url)
                    label = ev_name if len(media_list) == 1 else f"{ev_name} (Server {idx})"
                    channels.append({
                        "name": label,
                        "group": "Sports",
                        "url": m_url,
                        "referrer": BASE_URL,
                        "origin": "https://sportsplaybd.pages.dev",
                    })
        except Exception:
            continue

    return channels


def load_fallback_sources(path: str) -> list:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def build_channel_lines(item: dict) -> list:
    name = str(item.get("name", "")).strip()
    url = str(item.get("url", "")).strip()
    if not name or not url:
        return []

    group = str(item.get("group", "Sports")).strip() or "Sports"
    logo = str(item.get("logo", "")).strip()
    referrer = str(item.get("referrer", BASE_URL)).strip()
    origin = str(item.get("origin", "https://sportsplaybd.pages.dev")).strip()

    logo_attr = f' tvg-logo="{logo}"' if logo else ""
    lines = [f'#EXTINF:-1{logo_attr} group-title="{group}",{name}']

    if referrer:
        lines.append(f"#EXTVLCOPT:http-referrer={referrer}")
    if origin:
        lines.append(f"#EXTVLCOPT:http-origin={origin}")

    lines.append(url)
    return lines


def main():
    channels = discover_streams_auto()
    if not channels:
        print("Live auto-discovery found no direct streams; checking fallback JSON...")
        channels = load_fallback_sources(FALLBACK_SOURCES_PATH)

    if os.path.exists(PLAYLIST_PATH):
        with open(PLAYLIST_PATH, "r", encoding="utf-8") as f:
            playlist_text = f.read()
    else:
        playlist_text = "#EXTM3U\n"

    block_lines = [START_MARKER]
    synced_count = 0

    for item in channels:
        ch_lines = build_channel_lines(item)
        if ch_lines:
            block_lines.extend(ch_lines)
            synced_count += 1

    block_lines.append(END_MARKER)
    new_block = "\n".join(block_lines)

    if START_MARKER in playlist_text and END_MARKER in playlist_text:
        pattern = re.compile(
            rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
            re.DOTALL,
        )
        updated_text = pattern.sub(new_block, playlist_text)
    else:
        sep = "\n\n" if not playlist_text.endswith("\n\n") else ""
        if not playlist_text.endswith("\n"):
            sep = "\n\n"
        updated_text = playlist_text + sep + new_block + "\n"

    with open(PLAYLIST_PATH, "w", encoding="utf-8") as f:
        f.write(updated_text)

    print(f"Synced {synced_count} SportsPlay channels into {PLAYLIST_PATH}.")


if __name__ == "__main__":
    main()
