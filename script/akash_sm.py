from datetime import datetime
import json
import os
import random
import re
import requests

BENGALI_KEYWORDS = [
    "t sports",
    "somoy",
    "jamuna",
    "independent",
    "dbc",
    "ekattor",
    "atn",
    "channel i",
    "ntv",
    "rtv",
    "bangla",
    "bd",
    "deepto",
    "nagorik",
    "btv",
    "maasranga",
    "channel 24",
]

USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Mozilla/5.0 (Android 14; Mobile; rv:124.0) Gecko/124.0 Firefox/124.0",
    "okhttp/5.1.0",
]

# ডিফল্ট কুকি লাগলে এখানে স্ট্রিং দিন, না লাগলে খালি ("") রাখুন
DEFAULT_COOKIE = ""


def get_random_user_agent():
  return random.choice(USER_AGENTS)


def extract_cookies_from_response(response, data: dict, channel_meta: dict) -> str:
  cookie_parts = []

  # ১. Response headers থেকে Set-Cookie সংগ্রহ (requests.Session বা raw header)
  raw_set_cookie = response.headers.get("Set-Cookie") or ""
  if raw_set_cookie:
    # একাধিক Set-Cookie কমা দিয়ে যুক্ত থাকলে আলাদা করে নেওয়া
    for match in re.finditer(r"([A-Za-z0-9_\-]+)=([^;,\r\n]+)", raw_set_cookie):
      k, v = match.group(1).strip(), match.group(2).strip()
      if k.lower() not in {"path", "domain", "expires", "max-age", "samesite", "httponly", "secure", "priority"}:
        pair = f"{k}={v}"
        if pair not in cookie_parts:
          cookie_parts.append(pair)

  # ২. Session jar থেকে কুকি থাকলে যুক্ত করা
  if hasattr(response, "cookies") and response.cookies:
    for c in response.cookies:
      pair = f"{c.name}={c.value}"
      if pair not in cookie_parts:
        cookie_parts.append(pair)

  # ৩. JSON payload / channelMeta থেকে সরাসরি কুকি বা সাইনড ফিল্ড খোঁজা
  candidates = [channel_meta, data]
  for obj in candidates:
    if not isinstance(obj, dict):
      continue

    for key in ("cookie", "cookies", "streamCookie", "hlsCookie"):
      val = obj.get(key)
      if isinstance(val, str) and val.strip():
        for part in val.split(";"):
          p = part.strip()
          if p and p not in cookie_parts:
            cookie_parts.append(p)
      elif isinstance(val, dict):
        for k, v in val.items():
          if k and v is not None:
            pair = f"{k}={v}"
            if pair not in cookie_parts:
              cookie_parts.append(pair)

    edge_policy = obj.get("edgePolicy") or obj.get("CloudFront-Policy") or obj.get("policy")
    edge_sig = obj.get("edgeSignature") or obj.get("CloudFront-Signature") or obj.get("signature")
    key_pair_id = obj.get("keyPairId") or obj.get("CloudFront-Key-Pair-Id")
    token = obj.get("token") or obj.get("playbackToken") or obj.get("streamToken")

    if edge_policy and edge_sig:
      for pair in (
          f"CloudFront-Policy={edge_policy}",
          f"CloudFront-Signature={edge_sig}",
      ):
        if pair not in cookie_parts:
          cookie_parts.append(pair)
      if key_pair_id:
        kp_pair = f"CloudFront-Key-Pair-Id={key_pair_id}"
        if kp_pair not in cookie_parts:
          cookie_parts.append(kp_pair)
    elif token:
      t_pair = f"token={token}"
      if t_pair not in cookie_parts:
        cookie_parts.append(t_pair)

  if cookie_parts:
    return "; ".join(cookie_parts)

  return (DEFAULT_COOKIE or "").strip()


def generate_playlists():
  print("Fetching channels and extracting cookies from API...")
  raw_channels = []

  with requests.Session() as session:
    for channel_id in range(100, 411):
      try:
        api_url = f"https://kong.akash-go.com/content-detail/pub/api/v6/channels/{channel_id}"
        headers = {
            "User-Agent": get_random_user_agent(),
            "Accept": "application/json, text/plain, */*",
            "Origin": "https://akashgo.com",
            "Referer": "https://akashgo.com/",
            "x-platform": "web",
            "x-app-version": "1.0.0",
            "x-device-id": (
                "web_"
                + "".join(
                    random.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=10)
                )
            ),
        }

        response = session.get(api_url, headers=headers, timeout=8)
        if response.status_code != 200:
          continue

        res_data = response.json()
        data = res_data.get("data") if isinstance(res_data, dict) else {}
        if not isinstance(data, dict):
          continue

        channel_meta = (
            data.get("channelMeta")
            if "channelMeta" in data and isinstance(data.get("channelMeta"), dict)
            else data
        )

        if isinstance(channel_meta, dict):
          channel_name = (
              channel_meta.get("channelName")
              or channel_meta.get("name")
              or channel_meta.get("title")
              or ""
          ).strip()
          logo_url = (
              channel_meta.get("logo") or channel_meta.get("poster") or ""
          )
          stream_url = (
              channel_meta.get("nonProtectedHlsConsumerUrl")
              or channel_meta.get("protectedHlsConsumerUrl")
              or channel_meta.get("streamUrl")
              or channel_meta.get("url")
              or data.get("streamUrl")
              or ""
          )
          category = channel_meta.get("category") or "General"

          final_cookie = extract_cookies_from_response(
              response, data, channel_meta
          )

          if stream_url and channel_name:
            raw_channels.append({
                "name": channel_name,
                "logo": logo_url,
                "stream_url": stream_url,
                "cookie": final_cookie,
                "category": category,
            })
      except Exception as e:
        print(f"Error fetching channel {channel_id}: {e}")

  if not raw_channels:
    print("No channels fetched!")
    return

  # ডুপ্লিকেট রিমুভ
  unique_channels = []
  seen_names = set()
  for ch in raw_channels:
    lower_name = ch["name"].lower()
    if lower_name not in seen_names:
      seen_names.add(lower_name)
      unique_channels.append(ch)

  # বাংলা / অগ্রাধিকার চ্যানেল সর্ট
  def sort_key(ch):
    name_lower = ch["name"].lower()
    cat_lower = ch["category"].lower()
    is_bengali = any(key in name_lower for key in BENGALI_KEYWORDS) or (
        "bangla" in cat_lower
    )
    return (0 if is_bengali else 1, ch["name"])

  unique_channels.sort(key=sort_key)

  # ১. M3U তৈরি
  m3u_content = "#EXTM3U\n\n"
  for ch in unique_channels:
    m3u_content += (
        f'#EXTINF:-1 tvg-logo="{ch["logo"]}"'
        f' group-title="{ch["category"]}",{ch["name"]}\n'
    )
    if ch["cookie"]:
      safe_cookie = ch["cookie"].replace('"', '\\"')
      m3u_content += f'#EXTHTTP:{{"cookie":"{safe_cookie}"}}\n'
    m3u_content += f'{ch["stream_url"]}\n\n'

  with open("akash_go.m3u", "w", encoding="utf-8") as f:
    f.write(m3u_content)

  with open("playlist.m3u", "w", encoding="utf-8") as f:
    f.write(m3u_content)

  # ২. JSON তৈরি
  today = datetime.now().strftime("%Y-%m-%d")
  json_structure = {
      "status": "success",
      "name": "Live Channels",
      "owner": "Ahammad Ali",
      "channels_amount": len(unique_channels),
      "last_update": today,
      "response": [
          {
              "id": idx + 1,
              "name": ch["name"],
              "logo": ch["logo"],
              "stream_url": ch["stream_url"],
              "cookie": ch["cookie"],
          }
          for idx, ch in enumerate(unique_channels)
      ],
  }

  with open("playlist.json", "w", encoding="utf-8") as f:
    json.dump(json_structure, f, indent=2, ensure_ascii=False)

  with_cookie_count = sum(1 for ch in unique_channels if ch["cookie"])
  print(
      f"Total {len(unique_channels)} channels saved ({with_cookie_count} with"
      " cookies)!"
  )


if __name__ == "__main__":
  generate_playlists()
