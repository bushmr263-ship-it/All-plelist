import json
import os
import re
from urllib.parse import urljoin

BASE_URL = "https://tv.moviemasti.net/live-tv"
OUTPUT_M3U = "moviemasti_sports_hindi.m3u"
OUTPUT_JSON = "moviemasti_sports_hindi.json"

KEYWORDS = ("sport", "sports", "hindi")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
    "Referer": BASE_URL,
    "Origin": "https://tv.moviemasti.net",
}


def matches_sports_or_hindi(text: str, category: str = "") -> bool:
  combined = f"{text or ''} {category or ''}".lower()
  return any(kw in combined for kw in KEYWORDS)


def detect_group(text: str, category: str = "") -> str:
  combined = f"{text or ''} {category or ''}".lower()
  if "sport" in combined:
    return "Sports"
  return "Hindi"


def is_stream_url(url: str) -> bool:
  u = (url or "").strip()
  low = u.lower()
  if not (low.startswith("http://") or low.startswith("https://")):
    return False
  if low.startswith("blob:") or low.startswith("data:"):
    return False
  return any(
      ext in low
      for ext in [".m3u8", ".mpd", "/hls/", "/dash/", "manifest", "playlist", "stream", "live"]
  )


def walk_json_for_channels(data, found: list):
  if isinstance(data, dict):
    name = (
        data.get("name")
        or data.get("title")
        or data.get("channelName")
        or data.get("channel_name")
        or ""
    )
    cat = (
        data.get("category")
        or data.get("group")
        or data.get("genre")
        or data.get("language")
        or data.get("lang")
        or ""
    )
    stream = (
        data.get("url")
        or data.get("streamUrl")
        or data.get("stream_url")
        or data.get("m3u8")
        or data.get("mpd")
        or data.get("link")
        or ""
    )
    logo = (
        data.get("logo")
        or data.get("image")
        or data.get("poster")
        or data.get("icon")
        or ""
    )

    if name and stream and isinstance(name, str) and isinstance(stream, str):
      if matches_sports_or_hindi(name, str(cat)) or matches_sports_or_hindi(stream, str(cat)):
        found.append({
            "name": re.sub(r"\s+", " ", name).strip(),
            "url": urljoin(BASE_URL, stream.strip()),
            "logo": urljoin(BASE_URL, str(logo).strip()) if logo else "",
            "group": detect_group(name, str(cat)),
        })

    for v in data.values():
      walk_json_for_channels(v, found)

  elif isinstance(data, list):
    for item in data:
      walk_json_for_channels(item, found)


def scrape_sports_and_hindi(max_click_test: int = 35) -> list:
  try:
    from playwright.sync_api import sync_playwright
  except ImportError:
    print("Playwright ইনস্টল করা নেই।")
    return []

  matched_channels = []
  captured_streams = []
  seen_api_urls = []

  with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent=HEADERS["User-Agent"],
        extra_http_headers={
            "Referer": HEADERS["Referer"],
            "Origin": HEADERS["Origin"],
        },
    )
    page = context.new_page()

    def on_request(req):
      if is_stream_url(req.url) and req.url not in captured_streams:
        captured_streams.append(req.url)

    def on_response(res):
      try:
        ctype = (res.headers.get("content-type") or "").lower()
        if "application/json" in ctype or res.url.lower().endswith(".json"):
          if res.url not in seen_api_urls:
            seen_api_urls.append(res.url)
          data = res.json()
          walk_json_for_channels(data, matched_channels)
      except Exception:
        pass

    page.on("request", on_request)
    page.on("response", on_response)

    try:
      page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60000)
      page.wait_for_timeout(7000)
    except Exception as e:
      print(f"পেজ লোড করতে সমস্যা: {e}")

    body_preview = ""
    try:
      body_preview = re.sub(r"\s+", " ", (page.inner_text("body") or "")).strip()[:220]
    except Exception:
      pass
    print(f"পেজ প্রিভিউ: {body_preview}")
    print(f"ক্যাপচার হওয়া JSON API সংখ্যা: {len(seen_api_urls)}")

    dom_targets = page.evaluate("""(keywords) => {
      const results = [];
      const seen = new Set();
      const nodes = document.querySelectorAll('button, a, div, article, li, [role="button"]');

      for (const el of nodes) {
        const rect = el.getBoundingClientRect();
        if (rect.width < 30 || rect.height < 20) continue;

        const txt = (el.innerText || '').trim();
        const img = el.querySelector('img');
        const alt = img ? (img.alt || img.title || '') : '';
        const combined = (txt + ' ' + alt).toLowerCase();

        if (!keywords.some(k => combined.includes(k))) continue;

        const lines = txt.split('\\n').map(s => s.trim()).filter(Boolean);
        let name = lines[0] || alt.trim();
        if (!name || name.length > 80) continue;

        const key = name.toLowerCase();
        if (seen.has(key)) continue;
        seen.add(key);

        const logo = img ? (img.currentSrc || img.src || img.getAttribute('data-src') || '') : '';
        const href = el.tagName === 'A' ? el.href : (el.querySelector('a[href]')?.href || '');

        results.push({ name, logo, href });
      }
      return results.slice(0, 60);
    }""", list(KEYWORDS))

    print(f"DOM-এ {len(dom_targets)}টি সম্ভাব্য Sports/Hindi আইটেম পাওয়া গেছে।")

    for idx, item in enumerate(dom_targets[:max_click_test], 1):
      before_count = len(captured_streams)
      try:
        if item.get("href") and is_stream_url(item["href"]):
          matched_channels.append({
              "name": item["name"],
              "url": item["href"],
              "logo": urljoin(BASE_URL, item.get("logo", "")),
              "group": detect_group(item["name"]),
          })
          continue

        clicked = page.evaluate("""(targetName) => {
          const els = Array.from(document.querySelectorAll('button, a, div, article, li, span'));
          for (const el of els) {
            const t = (el.innerText || '').trim();
            if (t === targetName || t.startsWith(targetName)) {
              const target = el.closest('button, a, [role="button"]') || el;
              target.click();
              return true;
            }
          }
          return false;
        }""", item["name"])

        if clicked:
          page.wait_for_timeout(3000)

        new_urls = captured_streams[before_count:]
        dom_media = page.evaluate("""() => {
          const out = [];
          const v = document.querySelector('video');
          if (v && (v.currentSrc || v.src)) out.push(v.currentSrc || v.src);
          document.querySelectorAll('iframe, source').forEach(el => {
            if (el.src) out.push(el.src);
          });
          return out;
        }""")

        for u in new_urls + dom_media:
          if is_stream_url(u):
            matched_channels.append({
                "name": item["name"],
                "url": u,
                "logo": urljoin(BASE_URL, item.get("logo", "")),
                "group": detect_group(item["name"]),
            })
            break

      except Exception as e:
        print(f"[{idx}] {item['name']} চেক করতে সমস্যা: {e}")

    browser.close()

  unique = []
  seen_keys = set()
  for ch in matched_channels:
    k = (ch["name"].lower(), ch["url"])
    if ch["name"] and ch["url"] and k not in seen_keys:
      seen_keys.add(k)
      unique.append(ch)

  return unique


def main():
  channels = scrape_sports_and_hindi()
  if not channels:
    print("কোনো Sports বা Hindi স্ট্রিম লিংক পাওয়া যায়নি।")
    return

  with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
    f.write("#EXTM3U\n")
    for ch in channels:
      logo_attr = f' tvg-logo="{ch["logo"]}"' if ch.get("logo") else ""
      f.write(f'#EXTINF:-1{logo_attr} group-title="{ch["group"]}",{ch["name"]}\n{ch["url"]}\n')

  with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(channels, f, ensure_ascii=False, indent=2)

  print(f"মোট {len(channels)}টি Sports/Hindi চ্যানেল সংরক্ষিত হয়েছে।")


if __name__ == "__main__":
  main()
