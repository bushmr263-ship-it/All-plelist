import json
import os
import re
import time
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import requests

CANDIDATE_URLS = [
    "https://playboxtv.in/livetv",
    "https://playboxtv.in/live-tv",
    "https://playboxtv.in/",
]
BASE_URL = CANDIDATE_URLS[0]
OUTPUT_M3U = "playbox_channels.m3u"
OUTPUT_JSON = "playbox_channels.json"
CACHE_HTML = ".playbox_source_cache.html"

BLOCKED_TOKENS = (
    "play.google.com",
    "apps.apple.com",
    "playstore.png",
    "apple.png",
    "android.png",
    "menu",
)

STREAM_PATTERNS = (
    ".m3u8",
    ".mpd",
    "proxy.php",
    "/live/",
    "/stream",
)

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://playboxtv.in/",
}


def resolve_logo_url(logo_src: str, base: str = BASE_URL) -> str:
    s = (logo_src or "").strip()
    if not s:
        return ""
    if s.startswith("http://") or s.startswith("https://"):
        return s
    return urljoin(base, s.lstrip("/"))


def is_blocked(text: str) -> bool:
    low = (text or "").lower()
    return any(tok in low for tok in BLOCKED_TOKENS)


def is_valid_stream_url(url: str) -> bool:
    u = (url or "").strip()
    if not u.startswith(("http://", "https://")):
        return False
    if is_blocked(u):
        return False
    low = u.lower()
    return any(pat in low for pat in STREAM_PATTERNS)


def detect_category(name: str, fallback: str = "Playbox Live") -> str:
    low = (name or "").lower()
    if any(k in low for k in ("sport", "cricket", "tennis", "eurosport", "khel")):
        return "Sports"
    if any(k in low for k in ("pravah", "bangla", "jalsha", "zee bangla", "colors bangla", "rupashi", "akash")):
        return "Bangla"
    if any(k in low for k in ("news", "aj", "times", "republic", "ndtv", "bbc")):
        return "News"
    return fallback or "Playbox Live"


def load_existing_entries() -> list:
    if os.path.exists(OUTPUT_JSON):
        try:
            with open(OUTPUT_JSON, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and data:
                cleaned = []
                for item in data:
                    name = str(item.get("name", "")).strip()
                    url = str(item.get("url", "")).strip()
                    logo = str(item.get("logo", "")).strip()
                    cat = str(item.get("category", "Playbox Live")).strip() or "Playbox Live"
                    if name and is_valid_stream_url(url) and not is_blocked(cat):
                        cleaned.append({"name": name, "url": url, "logo": logo, "category": cat})
                if cleaned:
                    return cleaned
        except Exception:
            pass

    if os.path.exists(OUTPUT_M3U):
        try:
            with open(OUTPUT_M3U, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()
            parsed = []
            cur_name = ""
            cur_logo = ""
            cur_cat = "Playbox Live"
            for raw in lines:
                ln = raw.strip()
                if not ln or ln == "#EXTM3U":
                    continue
                if ln.startswith("#EXTINF:") and "," in ln:
                    prefix, name_part = ln.rsplit(",", 1)
                    cur_name = name_part.strip()
                    lm = re.search(r'tvg-logo="([^"]*)"', prefix, re.IGNORECASE)
                    gm = re.search(r'group-title="([^"]*)"', prefix, re.IGNORECASE)
                    cur_logo = lm.group(1).strip() if lm else ""
                    cur_cat = (gm.group(1).strip() if gm else "") or "Playbox Live"
                elif not ln.startswith("#") and cur_name:
                    if is_valid_stream_url(ln) and not is_blocked(cur_cat):
                        parsed.append({
                            "name": cur_name,
                            "url": ln.strip(),
                            "logo": cur_logo,
                            "category": cur_cat,
                        })
                    cur_name = ""
                    cur_logo = ""
                    cur_cat = "Playbox Live"
            return parsed
        except Exception:
            pass

    return []


def fetch_source_html_playwright() -> tuple[str, list]:
    captured_streams = []
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "", captured_streams

    for target_url in CANDIDATE_URLS:
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page(user_agent=headers["User-Agent"])

                def on_request(req):
                    u = req.url
                    if is_valid_stream_url(u) and u not in captured_streams:
                        captured_streams.append(u)

                page.on("request", on_request)
                page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4000)
                html = page.content()
                browser.close()
                if html and ("<img" in html or "__NEXT_DATA__" in html):
                    print(f"Playwright fetched HTML from {target_url} (captured {len(captured_streams)} stream URLs)")
                    return html, captured_streams
        except Exception as e:
            print(f"Playwright fetch failed for {target_url}: {e}")

    return "", captured_streams


def fetch_source_html() -> tuple[str, list]:
    session = requests.Session()
    max_attempts = 2

    for target_url in CANDIDATE_URLS:
        for attempt in range(1, max_attempts + 1):
            try:
                res = session.get(target_url, headers=headers, timeout=25)
                res.raise_for_status()
                html = res.text or ""
                if "<img" in html or "__NEXT_DATA__" in html:
                    try:
                        with open(CACHE_HTML, "w", encoding="utf-8") as cf:
                            cf.write(html)
                    except Exception:
                        pass
                    print(f"Fetched HTML from {target_url}")
                    return html, []
            except Exception as e:
                print(f"Fetch attempt {attempt}/{max_attempts} failed for {target_url}: {e}")
                if attempt < max_attempts:
                    time.sleep(1.5)

    pw_html, captured_streams = fetch_source_html_playwright()
    if pw_html:
        try:
            with open(CACHE_HTML, "w", encoding="utf-8") as cf:
                cf.write(pw_html)
        except Exception:
            pass
        return pw_html, captured_streams

    if os.path.exists(CACHE_HTML):
        try:
            with open(CACHE_HTML, "r", encoding="utf-8") as cf:
                cached = cf.read()
            if cached.strip():
                print("Main source server unavailable; using local cached HTML backup.")
                return cached, []
        except Exception:
            pass

    return "", []


def extract_stream_candidates(html: str, captured_streams: list) -> list:
    found = list(captured_streams)
    seen = set(found)
    for m in re.findall(r'https?://[^\s"\'<>]+', html or "", re.IGNORECASE):
        u = m.rstrip("\\,;")
        if is_valid_stream_url(u) and u not in seen:
            seen.add(u)
            found.append(u)
    return found


def parse_html_to_entries(html: str, captured_streams: list) -> list:
    soup = BeautifulSoup(html, "html.parser")
    stream_pool = extract_stream_candidates(html, captured_streams)
    entries = []
    seen_names = set()
    current_section = "Playbox Live"

    for el in soup.find_all(["h1", "h2", "h3", "h4", "a", "div", "article"]):
        if el.name in ("h1", "h2", "h3", "h4"):
            txt = el.get_text(" ", strip=True)
            if txt and len(txt) < 60 and not is_blocked(txt):
                current_section = txt
            continue

        img = el.find("img")
        if not img:
            continue

        alt = (img.get("alt") or img.get("title") or "").strip()
        src = resolve_logo_url(img.get("src") or img.get("data-src") or "")
        href = (el.get("href") or "").strip() if el.name == "a" else ""
        stream_url = urljoin(BASE_URL, href) if href else ""

        if is_blocked(src) or is_blocked(stream_url) or is_blocked(alt):
            continue

        if not is_valid_stream_url(stream_url):
            stream_url = stream_pool[len(entries)] if len(entries) < len(stream_pool) else ""

        if not is_valid_stream_url(stream_url):
            continue

        name = alt or (el.get_text(" ", strip=True)[:40] if el.name == "a" else "")
        if not name or len(name) < 2 or is_blocked(name):
            continue

        key = name.lower()
        if key in seen_names:
            continue
        seen_names.add(key)

        entries.append({
            "name": name,
            "url": stream_url,
            "logo": src,
            "category": detect_category(name, current_section),
        })

    return entries


def combine_with_existing(fresh_entries: list, existing_entries: list) -> list:
    existing_by_name = {
        item["name"].strip().lower(): item
        for item in existing_entries
        if item.get("name")
    }
    combined = []
    seen_keys = set()

    for fresh in fresh_entries:
        k = fresh["name"].strip().lower()
        prev = existing_by_name.get(k)
        final_url = fresh["url"] if is_valid_stream_url(fresh["url"]) else (prev["url"] if prev else "")
        if not is_valid_stream_url(final_url):
            continue
        combined.append({
            "name": fresh["name"],
            "url": final_url,
            "logo": fresh["logo"] or (prev["logo"] if prev else ""),
            "category": fresh["category"] or (prev["category"] if prev else "Playbox Live"),
        })
        seen_keys.add(k)

    for prev in existing_entries:
        k = prev["name"].strip().lower()
        if k and k not in seen_keys and is_valid_stream_url(prev["url"]):
            combined.append(prev)
            seen_keys.add(k)

    return combined


def main():
    existing_entries = load_existing_entries()
    html, captured_streams = fetch_source_html()

    if not html:
        print(f"Main source server unavailable; keeping existing {OUTPUT_M3U} and {OUTPUT_JSON} intact.")
        return

    fresh_entries = parse_html_to_entries(html, captured_streams)
    final_entries = combine_with_existing(fresh_entries, existing_entries)

    if not final_entries:
        print("No valid TV streams found; skipping write so Play Store/menu links do not pollute playlist.")
        return

    with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for item in final_entries:
            logo_attr = f' tvg-logo="{item["logo"]}"' if item["logo"] else ""
            f.write(
                f'#EXTINF:-1{logo_attr} group-title="{item["category"]}",'
                f'{item["name"]}\n{item["url"]}\n'
            )

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(final_entries, f, ensure_ascii=False, indent=2)

    print(f"Successfully updated {len(final_entries)} valid TV channels.")


if __name__ == "__main__":
    main()
