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
    text = re.sub(r"^(live|watch|stream)\s*[:\-–—|]*\s*", "", text, flags=re.IGNORECASE)
    return text[:100].strip() if text else ""


def is_stream_url(url: str) -> bool:
    if not url:
        return False
    u = url.lower()
    if ".m3u8" in u or ".mpd" in u:
        if not any(skip in u for skip in ["google-analytics", "doubleclick", ".js", ".css", "favicon"]):
            return True
    return False


async def get_current_match_title(page, fallback_text: str = "") -> str:
    try:
        titles = await page.evaluate(
            """() => {
                const out = [];
                const els = document.querySelectorAll('h1, h2, h3, h4, .title, [class*="title"], [class*="match"], [class*="event"], [class*="header"]');
                for (const el of els) {
                    const rect = el.getBoundingClientRect();
                    if (rect.width === 0 && rect.height === 0) continue;
                    const txt = (el.innerText || el.textContent || '').trim();
                    if (txt && txt.length >= 4 && txt.length <= 120) {
                        out.push(txt);
                    }
                }
                return out;
            }"""
        )
        for t in titles:
            c = clean_name(t)
            if c and "sportsplay" not in c.lower() and "live matches" not in c.lower():
                return c
    except Exception:
        pass

    if fallback_text:
        c = clean_name(fallback_text.replace("#live-", "").replace("live-", "").replace("-", " ").title())
        if c:
            return c
    return ""


async def scrape_all_sportsplay_streams() -> list:
    all_captured = []  # [(label, url), ...]
    active_title = {"val": "SportsPlay Live"}

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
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

        def record_url(u: str):
            if is_stream_url(u):
                all_captured.append((active_title["val"], u))

        page.on("request", lambda req: record_url(req.url))
        page.on("response", lambda res: record_url(res.url))

        print(f"Opening {BASE_URL} ...")
        try:
            await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await page.wait_for_timeout(6000)
        except Exception as e:
            print(f"Home page load error: {e}")

        # হোমপেজ থেকে সব ম্যাচের লিংক / hash / টেক্সট বের করা
        matches = await page.evaluate(
            """() => {
                const found = [];
                const seen = new Set();

                // ১. সব <a> ট্যাগ
                for (const a of document.querySelectorAll('a[href]')) {
                    const href = a.getAttribute('href') || '';
                    const full = new URL(href, window.location.href).href;
                    const txt = (a.innerText || a.textContent || '').trim();
                    if (href.includes('#') || href.toLowerCase().includes('live') || href.toLowerCase().includes('match') || href.toLowerCase().includes('event')) {
                        const key = full + '|' + txt;
                        if (!seen.has(key)) {
                            seen.add(key);
                            found.push({ kind: 'link', href: full, title: txt });
                        }
                    }
                }

                // ২. ক্লিকেবল কার্ড বা কন্টেইনার যেখানে ম্যাচের নাম আছে
                const clickables = document.querySelectorAll('div, article, li, section, button, [role="button"]');
                for (const el of clickables) {
                    if (el.children.length > 8) continue;
                    const txt = (el.innerText || el.textContent || '').trim();
                    const hasHref = el.querySelector('a[href]');
                    if (!hasHref && txt && txt.length >= 5 && txt.length <= 140) {
                        const low = txt.toLowerCase();
                        if (low.includes(' vs ') || low.includes('live') || low.includes('cup') || low.includes('league') || low.includes('t20') || low.includes('ipl') || low.includes('bbl') || low.includes('premier')) {
                            if (!seen.has('CLICK|' + txt)) {
                                seen.add('CLICK|' + txt);
                                found.push({ kind: 'text_click', href: '', title: txt });
                            }
                        }
                    }
                }

                return found;
            }"""
        )

        # HTML থেকে #live- স্লাগ থাকলে সেটিও যোগ করা
        html_now = await page.content()
        for slug in dict.fromkeys(re.findall(r"#live-[a-zA-Z0-9_-]+", html_now)):
            full_slug_url = urljoin(BASE_URL, slug)
            if not any(m.get("href") == full_slug_url for m in matches):
                matches.append({
                    "kind": "link",
                    "href": full_slug_url,
                    "title": slug.replace("#live-", "").replace("-", " ").title(),
                })

        print(f"Found {len(matches)} match/event candidates.")

        # প্রতিটি ম্যাচ ওপেন করে স্ট্রিম ধরা
        for idx, m in enumerate(matches[:25], start=1):
            kind = m.get("kind")
            href = m.get("href", "")
            raw_title = clean_name(m.get("title", ""))
            slug_part = href.split("#")[-1] if "#" in href else ""
            base_label = raw_title or clean_name(slug_part.replace("live-", "").replace("-", " ").title()) or f"SportsPlay Event {idx}"
            active_title["val"] = base_label

            try:
                if kind == "link" and href:
                    if href.startswith(BASE_URL + "#"):
                        # একই পেজে hash বদলে লোড করা
                        hash_val = href.split("#", 1)[1]
                        await page.evaluate(f"window.location.hash = '#{hash_val}';")
                    else:
                        await page.goto(href, wait_until="domcontentloaded", timeout=25000)

                    await page.wait_for_timeout(5000)
                else:
                    # টেক্সট ম্যাচ করে ক্লিক করা
                    loc = page.get_by_text(m["title"], exact=False).first
                    if await loc.count() > 0:
                        await loc.click(timeout=3000)
                        await page.wait_for_timeout(5000)

                detected = await get_current_match_title(page, slug_part or raw_title)
                if detected:
                    active_title["val"] = detected

                # প্লে বাটন বা সার্ভার বাটন থাকলে ক্লিক করা
                btns = await page.query_selector_all("button, [role='button'], .play-btn, [class*='server'], [class*='play']")
                for b_idx, btn in enumerate(btns[:5], start=1):
                    try:
                        b_txt = clean_name(await btn.inner_text() or "")
                        if any(w in b_txt.lower() for w in ["server", "srv", "hd", "sd", "link", "play", "1", "2", "3"]):
                            active_title["val"] = f"{detected or base_label} ({b_txt or f'Server {b_idx}'})"
                            await btn.click(timeout=1500)
                            await page.wait_for_timeout(2500)
                    except Exception:
                        continue

            except Exception as e:
                print(f"Match check warning ({base_label}): {e}")

        await browser.close()

    # ইউনিক স্ট্রিম URL সংগ্রহ ও নাম ঠিক করা
    url_names = {}
    ordered_urls = []
    for label, u in all_captured:
        if not is_stream_url(u):
            continue
        if u not in url_names:
            url_names[u] = []
            ordered_urls.append(u)
        if label and label not in url_names[u]:
            url_names[u].append(label)

    channels = []
    for idx, u in enumerate(ordered_urls, start=1):
        names = url_names.get(u, [])
        good_name = next(
            (n for n in names if n.lower() not in ["sportsplay live", "sportsplay tv"] and not n.lower().startswith("sportsplay event")),
            None,
        )
        final_name = good_name or (names[0] if names else f"SportsPlay Stream {idx}")

        channels.append({
            "name": final_name,
            "group": "Sports",
            "url": u,
            "referrer": BASE_URL,
            "origin": "https://sportsplaybd.pages.dev",
        })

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
        print("Playwright found 0 live streams; checking fallback JSON if present...")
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
