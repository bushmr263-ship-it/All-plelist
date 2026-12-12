import json
import os
import re
from urllib.parse import urljoin

BASE_URL = "https://limon-iptv-pro.pages.dev/"
OUTPUT_M3U = "limon_iptv_channels.m3u"
OUTPUT_JSON = "limon_iptv_channels.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
    "Referer": BASE_URL,
    "Origin": "https://limon-iptv-pro.pages.dev",
}


def resolve_url(raw_url: str, base: str = BASE_URL) -> str:
  s = (raw_url or "").strip()
  if not s:
    return ""
  if s.startswith("http://") or s.startswith("https://"):
    return s
  return urljoin(base, s.lstrip("/"))


def is_valid_stream_url(url: str) -> bool:
  u = (url or "").strip()
  if not u:
    return False
  low = u.lower()
  if low.startswith("blob:") or low.startswith("data:") or low.startswith("javascript:"):
    return False
  if not (low.startswith("http://") or low.startswith("https://")):
    return False
  if any(bad in low for bad in ["t.me/", "telegram.me", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".css", ".js", "fonts.googleapis"]):
    return False
  return (
      ".m3u8" in low
      or "limon-b.workers.dev" in low
      or "/s/" in low
  )


def load_existing_entries() -> list:
  if os.path.exists(OUTPUT_JSON):
    try:
      with open(OUTPUT_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
      if isinstance(data, list) and data:
        cleaned = []
        for item in data:
          name = str(item.get("name", "")).strip()
          raw_urls = str(item.get("url", "")).strip().split()
          valid_urls = [u for u in raw_urls if is_valid_stream_url(u)]
          if name and valid_urls:
            cleaned.append({
                "name": name,
                "url": " ".join(dict.fromkeys(valid_urls)),
                "logo": str(item.get("logo", "")).strip(),
                "category": str(item.get("category", "Limon IPTV")).strip() or "Limon IPTV",
            })
        return cleaned
    except Exception:
      pass
  return []


def extract_channels_with_playwright(max_channels: int = 40) -> list:
  try:
    from playwright.sync_api import sync_playwright
  except ImportError:
    print("Playwright ইনস্টল করা নেই।")
    return []

  results = []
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

    global_streams = []

    def on_global_request(req):
      if is_valid_stream_url(req.url) and req.url not in global_streams:
        global_streams.append(req.url)

    page.on("request", on_global_request)

    try:
      page.goto(BASE_URL, wait_until="domcontentloaded", timeout=45000)
      page.wait_for_timeout(4000)
    except Exception as e:
      print(f"পেজ লোড করতে সমস্যা: {e}")

    # পেজের সম্ভাব্য চ্যানেল আইটেম সংগ্রহ
    candidates = page.evaluate("""() => {
      const items = [];
      const seen = new Set();
      const nodes = document.querySelectorAll('button, a, div, article, li, [role="button"]');

      for (const el of nodes) {
        const rect = el.getBoundingClientRect();
        if (rect.width < 35 || rect.height < 25 || rect.width > 900) continue;

        const img = el.querySelector('img');
        const rawLines = (el.innerText || '')
          .split('\\n')
          .map(s => s.trim())
          .filter(Boolean);

        let name = '';
        for (const line of rawLines) {
          if (
            line.length >= 2 &&
            line.length <= 70 &&
            !/^(live|hd|sd|fhd|watch|play|online|tv|channel)$/i.test(line)
          ) {
            name = line;
            break;
          }
        }

        if (!name && img && (img.alt || img.title)) {
          name = (img.alt || img.title).trim();
        }

        const logo = img ? (img.currentSrc || img.src || img.getAttribute('data-src') || '') : '';
        const href = el.tagName === 'A' ? el.href : (el.querySelector('a[href]')?.href || '');

        if (name) {
          const key = name.toLowerCase();
          if (!seen.has(key)) {
            seen.add(key);
            items.push({ name, logo, href });
          }
        }
      }
      return items.slice(0, 80);
    }""")

    print(f"পেজে {len(candidates)}টি সম্ভাব্য চ্যানেল আইটেম পাওয়া গেছে।")

    for idx, item in enumerate(candidates[:max_channels], 1):
      captured = []

      def on_request(req):
        if is_valid_stream_url(req.url) and req.url not in captured:
          captured.append(req.url)

      page.on("request", on_request)
      try:
        if item.get("href") and not item["href"].rstrip("/").endswith(".pages.dev") and ".m3u8" not in item["href"].lower():
          page.goto(item["href"], wait_until="domcontentloaded", timeout=20000)
          page.wait_for_timeout(3000)
        else:
          clicked = page.evaluate("""(targetName) => {
            const els = Array.from(document.querySelectorAll('button, a, div, article, li, span'));
            for (const el of els) {
              const txt = (el.innerText || '').trim();
              if (txt === targetName || txt.includes(targetName)) {
                const clickable = el.closest('button, a, [role="button"]') || el;
                clickable.click();
                return true;
              }
            }
            return false;
          }""", item["name"])
          if clicked:
            page.wait_for_timeout(3000)

        dom_urls = page.evaluate("""() => {
          const found = [];
          const v = document.querySelector('video');
          if (v) {
            if (v.currentSrc) found.push(v.currentSrc);
            if (v.src) found.push(v.src);
          }
          document.querySelectorAll('iframe, source, a').forEach(el => {
            const s = el.src || el.href || '';
            if (s) found.push(s);
          });
          const html = document.documentElement.innerHTML || '';
          const matches = html.match(/https?:\\/\\/[^"'\\s<>]+\\.m3u8[^"'\\s<>]*/gi) || [];
          return found.concat(matches);
        }""")

        for u in dom_urls:
          if is_valid_stream_url(u) and u not in captured:
            captured.append(u)

      except Exception as e:
        print(f"[{idx}] {item['name']} চেক করতে সমস্যা: {e}")
      finally:
        page.remove_listener("request", on_request)

      if captured:
        clean_name = re.sub(r"\s+", " ", item["name"]).strip()
        print(f"[{idx}] {clean_name} -> {captured[0]}")
        results.append({
            "name": clean_name,
            "url": " ".join(captured),
            "logo": resolve_url(item.get("logo", "")),
            "category": "Limon IPTV",
        })

    if not results and global_streams:
      for i, u in enumerate(global_streams, 1):
        results.append({
            "name": f"Limon Channel {i}",
            "url": u,
            "logo": "",
            "category": "Limon IPTV",
        })

    browser.close()

  return results


def combine_entries(fresh_entries: list, existing_entries: list) -> list:
  prev_by_name = {
      item["name"].strip().lower(): item
      for item in existing_entries
      if item.get("name") and item.get("url")
  }
  combined = []
  seen = set()

  for item in fresh_entries:
    key = item["name"].strip().lower()
    if not key or not item.get("url"):
      continue
    prev = prev_by_name.get(key)
    combined.append({
        "name": item["name"].strip(),
        "url": item["url"].strip(),
        "logo": (item.get("logo") or "").strip() or (prev.get("logo", "") if prev else ""),
        "category": (item.get("category") or "Limon IPTV").strip(),
    })
    seen.add(key)

  for prev in existing_entries:
    key = prev["name"].strip().lower()
    if key and key not in seen and prev.get("url"):
      combined.append(prev)
      seen.add(key)

  return combined


def main():
  existing = load_existing_entries()
  fresh = extract_channels_with_playwright(max_channels=40)
  final_entries = combine_entries(fresh, existing)

  if not final_entries:
    print("কোনো .m3u8 বা সচল স্ট্রিম লিংক পাওয়া যায়নি।")
    return

  with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
    f.write("#EXTM3U\n")
    for item in final_entries:
      logo_attr = f' tvg-logo="{item["logo"]}"' if item.get("logo") else ""
      cat = item.get("category") or "Limon IPTV"
      f.write(f'#EXTINF:-1{logo_attr} group-title="{cat}",{item["name"]}\n{item["url"]}\n')

  with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(final_entries, f, ensure_ascii=False, indent=2)

  print(f"মোট {len(final_entries)}টি চ্যানেল সংরক্ষিত হয়েছে।")


if __name__ == "__main__":
  main()
