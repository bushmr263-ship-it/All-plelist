import os
import re
from urllib.parse import urljoin
import requests

BASE_URL = "https://torongoplus.vercel.app/"
OUTPUT_M3U = "torongo_folder/torongoplus.m3u"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Origin": "https://torongoplus.vercel.app",
    "Referer": "https://torongoplus.vercel.app/",
}


def fetch_text(url: str) -> str:
  try:
    r = requests.get(url, headers=HEADERS, timeout=20)
    r.raise_for_status()
    return r.text or ""
  except Exception as e:
    print(f"[ERR] Fetch failed ({url}): {e}")
    return ""


def clean_name_from_url(url: str) -> str:
  path_part = url.split("?", 1)[0].rstrip("/")
  parts = [p for p in path_part.split("/") if p]
  if not parts:
    return "Torongo Channel"
  if parts[-1].lower() in ("index.m3u8", "playlist.m3u8", "master.m3u8"):
    slug = parts[-2] if len(parts) >= 2 else parts[-1]
  else:
    slug = parts[-1]
  slug = re.sub(r"\.m3u8$", "", slug, flags=re.IGNORECASE)
  slug = re.sub(r"[_-]+", " ", slug).strip()
  return slug.title() if slug else "Torongo Channel"


def extract_streams_and_channels():
  html = fetch_text(BASE_URL)
  if not html:
    print("[WARN] Empty HTML from TorongoPlus.")
    return []

  candidate_texts = [html]

  # Next.js / script bundle URLs খুঁজে বের করা
  script_srcs = re.findall(
      r'<script[^>]+src=["\']([^"\']+)["\']', html, re.IGNORECASE
  )
  visited_scripts = set()
  for src in script_srcs:
    full_src = urljoin(BASE_URL, src)
    if full_src in visited_scripts:
      continue
    visited_scripts.add(full_src)
    if "torongoplus" in full_src or "/_next/" in full_src or src.startswith("/"):
      js_code = fetch_text(full_src)
      if js_code:
        candidate_texts.append(js_code)

  found_urls = []
  seen_urls = set()

  # সরাসরি .m3u8 বা .mpd লিংক খোঁজা
  url_pattern = re.compile(
      r'https?://[^\s"\'<>\\]+\.(?:m3u8|mpd)(?:\?[^\s"\'<>\\]*)?',
      re.IGNORECASE,
  )

  for blob in candidate_texts:
    unescaped = blob.replace("\\/", "/")
    for m in url_pattern.findall(unescaped):
      u = m.strip()
      if u and u not in seen_urls:
        seen_urls.add(u)
        found_urls.append(u)

  # যদি কোডের ভেতরে name/title ও stream url কাছাকাছি থাকে তবে নাম ধরার চেষ্টা
  entries = []
  for u in found_urls:
    ch_name = clean_name_from_url(u)
    entries.append({
        "name": ch_name,
        "group": "Bangla",
        "url": u,
    })

  return entries


def save_m3u(entries: list, out_path: str):
  os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
  lines = ["#EXTM3U"]
  for item in entries:
    lines.append(f'#EXTINF:-1 group-title="{item["group"]}",{item["name"]}')
    lines.append(item["url"])
  with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines).strip() + "\n")
  print(f"[OK] Saved {len(entries)} stream(s) to {out_path}")


if __name__ == "__main__":
  data = extract_streams_and_channels()
  print(f"[DEBUG] Total scraped stream URLs: {len(data)}")
  for d in data[:15]:
    print(f"  - {d['name']} -> {d['url']}")
  save_m3u(data, OUTPUT_M3U)
