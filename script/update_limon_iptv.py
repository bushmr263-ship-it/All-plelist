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


def load_existing_entries() -> list:
  if os.path.exists(OUTPUT_JSON):
    try:
      with open(OUTPUT_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
      if isinstance(data, list) and data:
        return [
            {
                "name": str(item.get("name", "")).strip(),
                "url": str(item.get("url", "")).strip(),
                "logo": str(item.get("logo", "")).strip(),
                "category": str(item.get("category", "Limon IPTV")).strip()
                or "Limon IPTV",
            }
            for item in data
            if str(item.get("name", "")).strip()
            and str(item.get("url", "")).strip()
        ]
    except Exception:
      pass
  return []


def extract_channels_with_playwright(max_channels: int = 25) -> list:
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
    page.goto(BASE_URL, wait_until="networkidle", timeout=45000)
    page.wait_for_timeout(3000)

    # পেজের সম্ভাব্য চ্যানেল কার্ড/বাটন/লিংক সংগ্রহ
    candidates = page.evaluate("""() => {
      const items = [];
      const seen = new Set();
      const nodes = document.querySelectorAll('button, a, div[role="button"], article, [class*="channel"], [class*="card"]');

      for (const el of nodes) {
        const rect = el.getBoundingClientRect();
        if (rect.width < 40 || rect.height < 30) continue;

        const img = el.querySelector('img');
        const lines = (el.innerText || '')
          .split('\\n')
          .map(s => s.trim())
          .filter(Boolean);

        // চ্যানেলের নাম অনুমান
        let name = '';
        for (const line of lines) {
          if (line.length >= 2 && line.length <= 65 && !/^(live|hd|watch|play)$/i.test(line)) {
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
      return items.slice(0, 60);
    }""")

    print(f"পেজে {len(candidates)}টি সম্ভাব্য চ্যানেল আইটেম পাওয়া গেছে।")

    for idx, item in enumerate(candidates[:max_channels], 1):
      captured_m3u8 = []

      def on_request(req):
        u = req.url
        if ".m3u8" in u.lower() and not u.lower().startswith("blob:"):
          if u not in captured_m3u8:
            captured_m3u8.append(u)

      page.on("request", on_request)
      try:
        # প্রতিটি চ্যানেলে ক্লিক বা নেভিগেট করে নেটওয়ার্ক থেকে .m3u8 ধরা
        if item.get("href") and not item["href"].rstrip("/").endswith(".pages.dev"):
          page.goto(item["href"], wait_until="domcontentloaded", timeout=20000)
          page.wait_for_timeout(3500)
        else:
          clicked = page.evaluate("""(targetName) => {
            const els = Array.from(document.querySelectorAll('button, a, div, article, span'));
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
            page.wait_for_timeout(3500)

        # <video> src থাকলে সেটিও চেক করা
        v_src = page.evaluate("""() => {
          const v = document.querySelector('video');
          return v ? (v.currentSrc || v.src || '') : '';
        }""")
        if v_src and ".m3u8" in v_src.lower() and not v_src.lower().startswith("blob:"):
          if v_src not in captured_m3u8:
            captured_m3u8.insert(0, v_src)

      except Exception as e:
        print(f"[{idx}] {item['name']} চেক করতে সমস্যা: {e}")
      finally:
        page.remove_listener("request", on_request)

      if captured_m3u8:
        clean_name = re.sub(r"\s+", " ", item["name"]).strip()
        print(f"[{idx}] {clean_name} -> {captured_m3u8[0]}")
        results.append({
            "name": clean_name,
            "url": " ".join(captured_m3u8),
            "logo": resolve_url(item.get("logo", "")),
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
  fresh = extract_channels_with_playwright(max_channels=25)
  final_entries = combine_entries(fresh, existing)

  if not final_entries:
    print("কোনো .m3u8 চ্যানেল পাওয়া যায়নি।")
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
