import json
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://livetv.shamon-cable.net/"
OUTPUT_M3U = "scn_channels.m3u"
OUTPUT_JSON = "scn_channels.json"

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": BASE_URL,
}


def main():
  session = requests.Session()
  res = session.get(BASE_URL, headers=headers, timeout=20)
  res.raise_for_status()

  soup = BeautifulSoup(res.text, "html.parser")

  # ১. data-channel -> {name, logo, category} ম্যাপ তৈরি
  channel_map = {}
  for art in soup.select("article.channel"):
    ch_id = (art.get("data-channel") or "").strip()
    if not ch_id:
      continue
    strong = art.find("strong")
    img = art.find("img")
    name = strong.get_text(strip=True) if strong else ch_id
    logo = (img.get("src") or "").strip() if img else ""
    category = (art.get("data-category") or "SCN Live").strip()
    if ch_id not in channel_map:
      channel_map[ch_id] = {"name": name, "logo": logo, "category": category}

  # ২. server-group থেকে সর্বশেষ stream id বের করা
  entries = []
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
      entries.append({
          "name": title,
          "url": proxy_url,
          "logo": ch_logo,
          "category": ch_cat,
      })

  if not entries:
    raise RuntimeError(
        "No channels extracted; skipping file overwrite."
    )

  # ৩. M3U ফাইল লেখা
  with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
    f.write("#EXTM3U\n")
    for item in entries:
      logo_attr = f' tvg-logo="{item["logo"]}"' if item["logo"] else ""
      f.write(
          f'#EXTINF:-1{logo_attr} group-title="{item["category"]}",'
          f'{item["name"]}\n{item["url"]}\n'
      )

  # ৪. JSON ফাইল লেখা (ওয়েবসাইটে সরাসরি ফেচ করার সুবিধার জন্য)
  with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(entries, f, ensure_ascii=False, indent=2)

  print(f"Successfully updated {len(entries)} channels.")


if __name__ == "__main__":
  main()
