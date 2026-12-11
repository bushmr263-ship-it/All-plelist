import json
import os
import re
import time
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import requests

BASE_URL = "https://livetv.shamon-cable.net/"
OUTPUT_M3U = "scn_channels.m3u"
OUTPUT_JSON = "scn_channels.json"
CACHE_HTML = ".scn_source_cache.html"

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": BASE_URL,
}


def resolve_logo_url(logo_src: str) -> str:
  s = (logo_src or "").strip()
  if not s:
    return ""
  if s.startswith("http://") or s.startswith("https://"):
    return s
  return urljoin(BASE_URL, s.lstrip("/"))


def merge_urls(existing_url_str: str, new_urls: list) -> str:
  """নতুন লিংক এলে আগের লিংক বাদ দিয়ে শুধু নতুন ইউনিক লিংকগুলো রাখে; নতুন কিছু না থাকলে আগের লিংক ধরে রাখে"""
  ordered = []
  seen = set()

  for u in new_urls:
    cu = (u or "").strip()
    if cu and cu not in seen:
      seen.add(cu)
      ordered.append(cu)

  if ordered:
    return " ".join(ordered)

  for u in (existing_url_str or "").split():
    cu = u.strip()
    if cu and cu not in seen:
      seen.add(cu)
      ordered.append(cu)

  return " ".join(ordered)


def load_existing_entries() -> list:
  """আগের scn_channels.json বা scn_channels.m3u থেকে বিদ্যমান এন্ট্রি পড়ে"""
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
                "category": str(item.get("category", "SCN Live")).strip()
                or "SCN Live",
            }
            for item in data
            if str(item.get("name", "")).strip()
            and str(item.get("url", "")).strip()
        ]
    except Exception:
      pass

  if os.path.exists(OUTPUT_M3U):
    try:
      with open(OUTPUT_M3U, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
      parsed = []
      cur_name = ""
      cur_logo = ""
      cur_cat = "SCN Live"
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
          cur_cat = (gm.group(1).strip() if gm else "") or "SCN Live"
        elif not ln.startswith("#") and cur_name:
          parsed.append({
              "name": cur_name,
              "url": ln.strip(),
              "logo": cur_logo,
              "category": cur_cat,
          })
          cur_name = ""
          cur_logo = ""
          cur_cat = "SCN Live"
      return parsed
    except Exception:
      pass

  return []


def fetch_source_html() -> str:
  """রিট্রাইসহ মেইন সোর্স HTML আনে; ব্যর্থ হলে লোকাল ক্যাশ ব্যবহার করে"""
  session = requests.Session()
  max_attempts = 3

  for attempt in range(1, max_attempts + 1):
    try:
      res = session.get(BASE_URL, headers=headers, timeout=25)
      res.raise_for_status()
      html = res.text or ""
      if "server-group" in html or "data-channel" in html:
        try:
          with open(CACHE_HTML, "w", encoding="utf-8") as cf:
            cf.write(html)
        except Exception:
          pass
        return html
      raise ValueError("Source HTML missing expected channel structure")
    except Exception as e:
      print(f"Fetch attempt {attempt}/{max_attempts} failed: {e}")
      if attempt < max_attempts:
        time.sleep(2)

  if os.path.exists(CACHE_HTML):
    try:
      with open(CACHE_HTML, "r", encoding="utf-8") as cf:
        cached = cf.read()
      if "server-group" in cached or "data-channel" in cached:
        print("Main source server unavailable; using local cached HTML backup.")
        return cached
    except Exception:
      pass

  return ""


def parse_html_to_entries(html: str) -> list:
  soup = BeautifulSoup(html, "html.parser")

  channel_map = {}
  for art in soup.select("article.channel"):
    ch_id = (art.get("data-channel") or "").strip()
    if not ch_id:
      continue
    strong = art.find("strong")
    img = art.find("img")
    name = strong.get_text(strip=True) if strong else ch_id
    logo = resolve_logo_url(img.get("src") if img else "")
    category = (art.get("data-category") or "SCN Live").strip() or "SCN Live"
    if ch_id not in channel_map:
      channel_map[ch_id] = {
          "name": name,
          "logo": logo,
          "category": category,
      }

  grouped_by_title = {}
  ordered_titles = []

  for grp in soup.select("div.server-group"):
    ch_id = (grp.get("data-channel") or "").strip()
    info = channel_map.get(ch_id)
    if not info:
      continue

    ch_name = info["name"]
    ch_logo = info["logo"]
    ch_cat = info["category"] or "SCN Live"
    sources = grp.select("button.source")

    for idx, btn in enumerate(sources, 1):
      stream_id = (btn.get("data-stream") or "").strip()
      label = btn.get_text(strip=True) or f"Server {idx}"
      if not stream_id:
        continue

      title = f"{ch_name} ({label})" if len(sources) > 1 else ch_name
      proxy_url = f"{BASE_URL}proxy/proxy.php?id={stream_id}"

      if title not in grouped_by_title:
        ordered_titles.append(title)
        grouped_by_title[title] = {
            "name": title,
            "urls": [proxy_url],
            "logo": ch_logo,
            "category": ch_cat,
        }
      else:
        if proxy_url not in grouped_by_title[title]["urls"]:
          grouped_by_title[title]["urls"].append(proxy_url)
        if ch_logo and not grouped_by_title[title]["logo"]:
          grouped_by_title[title]["logo"] = ch_logo

  entries = []
  for title in ordered_titles:
    item = grouped_by_title[title]
    entries.append({
        "name": item["name"],
        "url": " ".join(item["urls"]),
        "logo": item["logo"],
        "category": item["category"],
    })

  return entries


def combine_with_existing(fresh_entries: list, existing_entries: list) -> list:
  """নতুন লিংক এলে আগের লিংক মুছে শুধু নতুন লিংক বসায়; সোর্সে না থাকলে আগের এন্ট্রি রাখে"""
  existing_by_name = {}
  for item in existing_entries:
    k = item["name"].strip().lower()
    if k and k not in existing_by_name:
      existing_by_name[k] = item

  combined = []
  seen_keys = set()

  for fresh in fresh_entries:
    k = fresh["name"].strip().lower()
    prev = existing_by_name.get(k)
    fresh_urls = [u.strip() for u in (fresh.get("url") or "").split() if u.strip()]
    final_url = (
        " ".join(fresh_urls)
        if fresh_urls
        else merge_urls(prev["url"] if prev else "", [])
    )
    logo = fresh["logo"] or (prev["logo"] if prev else "")
    category = fresh["category"] or (prev["category"] if prev else "SCN Live")

    combined.append({
        "name": fresh["name"],
        "url": final_url,
        "logo": logo,
        "category": category,
    })
    if k:
      seen_keys.add(k)

  for prev in existing_entries:
    k = prev["name"].strip().lower()
    if k and k not in seen_keys:
      combined.append(prev)
      seen_keys.add(k)

  return combined


def main():
  existing_entries = load_existing_entries()
  html = fetch_source_html()

  if not html:
    print(
        "Main source server is offline/unreachable; keeping existing"
        f" {OUTPUT_M3U} and {OUTPUT_JSON} intact."
    )
    return

  fresh_entries = parse_html_to_entries(html)
  if not fresh_entries:
    print(
        "No channels parsed from source response; keeping existing files"
        " intact."
    )
    return

  final_entries = combine_with_existing(fresh_entries, existing_entries)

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

  print(f"Successfully updated {len(final_entries)} channels.")


if __name__ == "__main__":
  main()
