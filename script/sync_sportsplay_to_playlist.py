import asyncio
import json
import os
import re
from urllib.parse import urljoin
from playwright.async_api import async_playwright

BASE_URL = "https://sportsplaybd.pages.dev/"
PLAYLIST_PATH = "playlist.m3u"
FALLBACK_SOURCES_PATH = "script/sportsplay_sources.json"

START_MARKER = "# === SPORTSPLAY SYNC START ==="
END_MARKER = "# === SPORTSPLAY SYNC END ==="


def clean_name(raw: str) -> str:
    text = re.sub(r"\s+", " ", raw or "").strip()
    return text[:100]


def is_stream_url(url: str) -> bool:
    u = url.lower()
    if any(ext in u for ext in [".m3u8", ".mpd"]):
        if not any(skip in u for skip in ["google-analytics", "doubleclick", ".js", ".css"]):
            return True
    return False


async def scrape_all_sportsplay_streams() -> list:
    channels = []
    seen_urls = set()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            extra_http_headers={
                "Referer": BASE_URL,
                "Origin": "https://sportsplaybd.pages.dev",
            },
        )
        page = await context.new_page()

        captured = []

        def on_request(req):
            if is_stream_url(req.url):
                captured.append(req.url)

        page.on("request", on_request)

        try:
            await page.goto(BASE_URL, wait_until="networkidle", timeout=30000)
            await page.wait_for_timeout(3000)
        except Exception as e:
            print(f"Initial load warning: {e}")

        # হোমপেজে লোড হওয়া স্ট্রিমগুলো সংগ্রহ করা
        for u in list(dict.fromkeys(captured)):
            if u not in seen_urls:
                seen_urls.add(u)
                channels.append({
                    "name": f"SportsPlay Live {len(channels) + 1}",
                    "group": "Sports",
                    "url": u,
                    "referrer": BASE_URL,
                    "origin": "https://sportsplaybd.pages.dev",
                })

        # পেজের সব #live-... ইভেন্ট লিংক ও কার্ডের নাম বের করা
        event_items = await page.evaluate(
            """() => {
                const results = [];
                const seen = new Set();
                const anchors = Array.from(document.querySelectorAll('a[href]'));
                for (const a of anchors) {
                    const href = a.getAttribute('href') || '';
                    if (href.includes('#live-') || href.includes('live')) {
                        const fullUrl = new URL(href, window.location.href).href;
                        if (!seen.has(fullUrl)) {
                            seen.add(fullUrl);
                            const title = (a.innerText || a.textContent || '').trim();
                            results.push({ href: fullUrl, title });
                        }
                    }
                }
                return results;
            }"""
        )

        # যদি <a> ট্যাগে না পাওয়া যায়, HTML থেকে #live- স্লাগ খুঁজে বের করা
        if not event_items:
            html_content = await page.content()
            for slug in dict.fromkeys(re.findall(r"#live-[a-zA-Z0-9_-]+", html_content)):
                nice_title = slug.replace("#live-", "").replace("-", " ").title()
                event_items.append({
                    "href": urljoin(BASE_URL, slug),
                    "title": nice_title,
                })

        print(f"Found {len(event_items)} event route(s) on SportsPlay.")

        for ev in event_items[:20]:
            ev_url = ev["href"]
            raw_title = clean_name(ev.get("title", ""))
            if not raw_title or len(raw_title) < 3:
                slug_part = ev_url.split("#")[-1].replace("live-", "").replace("-", " ").title()
                raw_title = slug_part or "SportsPlay Event"

            captured.clear()
            try:
                await page.goto(ev_url, wait_until="domcontentloaded", timeout=20000)
                await page.wait_for_timeout(4000)

                # সার্ভার বাটন (Server 1, Server 2 ইত্যাদি) থাকলে সেগুলোতেও ক্লিক করে দেখা
                server_btns = await page.query_selector_all("button, .server-btn, [data-stream], [data-url]")
                for btn in server_btns[:4]:
                    try:
                        txt = (await btn.inner_text() or "").lower()
                        if any(k in txt for k in ["server", "live", "hd", "stream", "1", "2", "3"]):
                            await btn.click(timeout=1500)
                            await page.wait_for_timeout(2500)
                    except Exception:
                        continue
            except Exception as e:
                print(f"Event load warning ({ev_url}): {e}")

            unique_ev_streams = list(dict.fromkeys(captured))
            for idx, stream_url in enumerate(unique_ev_streams, start=1):
                if stream_url not in seen_urls:
                    seen_urls.add(stream_url)
                    label = raw_title if len(unique_ev_streams) == 1 else f"{raw_title} (Server {idx})"
                    channels.append({
                        "name": label,
                        "group": "Sports",
                        "url": stream_url,
                        "referrer": BASE_URL,
                        "origin": "https://sportsplaybd.pages.dev",
                    })

        await browser.close()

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
    channels = asyncio.run(scrape_all_sportsplay_streams())
    if not channels:
        print("Playwright found 0 live streams; falling back to JSON...")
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

    print(f"Successfully synced {synced_count} SportsPlay channels into {PLAYLIST_PATH}.")


if __name__ == "__main__":
    main()
