import json
import os
import re
import time
from urllib.parse import urljoin, urlparse, parse_qs
from bs4 import BeautifulSoup
import requests

BASE_URL = "https://jioforcine.pages.dev/"
OUTPUT_M3U = "jioforcine_channels.m3u"
OUTPUT_JSON = "jioforcine_channels.json"
CACHE_HTML = ".jioforcine_source_cache.html"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": BASE_URL,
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
                "category": str(item.get("category", "JioForCine")).strip()
                or "JioForCine",
            }
            for item in data
            if str(item.get("name", "")).strip()
        ]
    except Exception:
      pass
  return []


def fetch_static_html() -> str:
  session = requests.Session()
  for attempt in range(1, 4):
    try:
      res = session.get(BASE_URL, headers=HEADERS, timeout=25)
      res.raise_for_status()
      html = res.text or ""
      if len(html) > 200:
        try:
          with open(CACHE_HTML, "w", encoding="utf-8") as cf:
            cf.write(html)
        except Exception:
          pass
        return html
    except Exception as e:
      print(f"Static fetch attempt {attempt}/3 failed: {e}")
      if attempt < 3:
        time.sleep(2)

  if os.path.exists(CACHE_HTML):
    try:
      with open(CACHE_HTML, "r", encoding="utf-8") as cf:
        return cf.read()
    except Exception:
      pass
  return ""


def parse_static_cards(html: str) -> list:
  """HTML-এ সরাসরি চ্যানেল কার্ড বা pind?id=... লিংক থাকলে তা বের করে"""
  soup = BeautifulSoup(html, "html.parser")
  found = []
  seen = set()

  # সম্ভাব্য কার্ড কন্টেইনার বা লিংক খোঁজা
  for el in soup.select("a[href*='pind'], [class*='card'], [class*='channel']"):
    link_el = el if el.name == "a" else el.find("a", href=True)
    href = resolve_url(link_el["href"]) if link_el and link_el.get("href") else ""

    img = el.find("img")
    logo = resolve_url(img.get("src") or img.get("data-src") or "") if img else ""

    # নাম বের করার চেষ্টা
    name = ""
    for tag in el.find_all(["h1", "h2", "h3", "h4", "strong", "p", "span"]):
      txt = tag.get_text(" ", strip=True)
      if txt and txt.lower() not in {"live", "watch live", "hindi", "hd"} and len(txt) < 80:
        name = txt
        break

    if not name and href:
      qs = parse_qs(urlparse(href).query)
      if "id" in qs:
        name = f"Channel {qs['id'][0]}"

    key = (name.lower(), href)
    if name and key not in seen:
      seen.add(key)
      found.append({
          "name": name,
          "url": href,
          "logo": logo,
          "category": "JioForCine",
      })

  return found


def extract_streams_with_playwright(max_probe: int = 10) -> list:
  """
    SPA/JS রেন্ডার হয়ে গেলে চ্যানেল লিস্ট ও প্রতিটি চ্যানেলের pind?id=... খুলে
    নেটওয়ার্ক থেকে .m3u8 / .mpd বা ভিডিও src ধরার চেষ্টা করে।
    (প্রয়োজনে: pip install playwright && playwright install chromium)
    """
  try:
    from playwright.sync_api import sync_playwright
  except ImportError:
    print("Playwright ইনস্টল করা নেই। রেন্ডার্ড পেজ চেক করতে: pip install playwright && playwright install chromium")
    return []

  results = []
  with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(user_agent=HEADERS["User-Agent"])
    page.goto(BASE_URL, wait_until="networkidle", timeout=45000)
    page.wait_for_timeout(3000)

    # পেজ থেকে চ্যানেল কার্ড ও Watch Live / লিংক সংগ্রহ
    items = page.evaluate("""() => {
      const cards = [];
      const allCards = document.querySelectorAll('div, article, a');
      for (const el of allCards) {
        const hasWatch = /watch live/i.test(el.innerText || '');
        const link = el.tagName === 'A' ? el.href : (el.querySelector('a[href*="pind"]')?.href || '');
        const img = el.querySelector('img');
        const texts = (el.innerText || '')
          .split('\\n')
          .map(s => s.trim())
          .filter(s => s && !/^live$/i.test(s) && !/^watch live$/i.test(s));
        if (hasWatch || link) {
          const title = texts.find(t => t.length > 1 && t.length < 60 && !/^(news|movies|music|sports|entertainment|business news|hindi)$/i.test(t)) || '';
          const cat = texts.find(t => /^(news|movies|music|sports|entertainment|business news)$/i.test(t)) || 'JioForCine';
          if (title) {
            cards.push({
              name: title,
              category: cat,
              logo: img ? (img.src || img.getAttribute('data-src') || '') : '',
              href: link
            });
          }
        }
      }
      const unique = [];
      const seen = new Set();
      for (const c of cards) {
        const k = c.name.toLowerCase() + '|' + c.href;
        if (!seen.has(k)) {
          seen.add(k);
          unique.push(c);
        }
      }
      return unique;
    }""")

    print(f"রেন্ডার্ড পেজে {len(items)}টি চ্যানেল কার্ড পাওয়া গেছে।")

    # প্রথম max_probe সংখ্যক চ্যানেলের স্ট্রিম লিংক ধরার চেষ্টা
    for idx, ch in enumerate(items[:max_probe], 1):
      captured_streams = []

      def on_request(req):
        u = req.url
        if any(ext in u.lower() for ext in [".m3u8", ".mpd", "manifest", ".ts", ".m4s"]):
          if u not in captured_streams:
            captured_streams.append(u)

      page.on("request", on_request)
      try:
        if ch.get("href"):
          page.goto(ch["href"], wait_until="domcontentloaded", timeout=25000)
          page.wait_for_timeout(4000)

        video_src = page.evaluate("""() => {
          const v = document.querySelector('video');
          return v ? (v.currentSrc || v.src || '') : '';
        }""")
        if video_src and video_src not in captured_streams:
          captured_streams.insert(0, video_src)
      except Exception as e:
        print(f"[{idx}] {ch['name']} খুলতে সমস্যা: {e}")
      finally:
        page.remove_listener("request", on_request)

      stream_url = " ".join(captured_streams) if captured_streams else ch.get("href", "")
      print(f"[{idx}] {ch['name']} -> {stream_url or 'কোনো স্ট্রিম/লিংক পাওয়া যায়নি'}")
      results.append({
          "name": ch["name"],
          "url": stream_url,
          "logo": resolve_url(ch.get("logo", "")),
          "category": ch.get("category") or "JioForCine",
      })

    browser.close()

  return results


def combine_entries(fresh_entries: list, existing_entries: list) -> list:
  prev_by_name = {
      item["name"].strip().lower(): item
      for item in existing_entries
      if item.get("name")
  }
  combined = []
  seen = set()

  for item in fresh_entries:
    key = item["name"].strip().lower()
    prev = prev_by_name.get(key)
    final_url = (item.get("url") or "").strip() or (prev.get("url", "") if prev else "")
    final_logo = (item.get("logo") or "").strip() or (prev.get("logo", "") if prev else "")
    final_cat = (item.get("category") or "").strip() or (prev.get("category", "JioForCine") if prev else "JioForCine")

    combined.append({
        "name": item["name"].strip(),
        "url": final_url,
        "logo": final_logo,
        "category": final_cat,
    })
    seen.add(key)

  for prev in existing_entries:
    key = prev["name"].strip().lower()
    if key not in seen:
      combined.append(prev)
      seen.add(key)

  return combined


def save_outputs(entries: list):
  playable_or_linked = [e for e in entries if e.get("url")]

  with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
    f.write("#EXTM3U\n")
    for item in playable_or_linked:
      logo_attr = f' tvg-logo="{item["logo"]}"' if item.get("logo") else ""
      cat = item.get("category") or "JioForCine"
      f.write(f'#EXTINF:-1{logo_attr} group-title="{cat}",{item["name"]}\n{item["url"]}\n')

  with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(entries, f, ensure_ascii=False, indent=2)

  print(f"সংরক্ষিত হয়েছে: {len(entries)}টি এন্ট্রি ({len(playable_or_linked)}টিতে URL আছে)।")


def main():
  existing = load_existing_entries()
  html = fetch_static_html()
  static_items = parse_static_cards(html) if html else []

  # স্ট্যাটিক HTML-এ সরাসরি স্ট্রিম/কার্ড না থাকলে Playwright দিয়ে রেন্ডার করে চেষ্টা করবে
  rendered_items = extract_streams_with_playwright(max_probe=10)
  fresh = rendered_items or static_items

  if not fresh:
    print("কোনো চ্যানেল বা স্ট্রিম লিংক বের করা যায়নি। আগের ফাইল অপরিবর্তিত রাখা হয়েছে।")
    return

  final_entries = combine_entries(fresh, existing)
  save_outputs(final_entries)


if __name__ == "__main__":
  main()
