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

DEFAULT_REFERER = "https://akashgo.com/"
DEFAULT_ORIGIN = "https://akashgo.com"

# চাইলে Environment Variable (AKASH_COOKIE) বা সরাসরি এখানে কুকি দিন
DEFAULT_COOKIE = os.environ.get("AKASH_COOKIE", "").strip()

# stream_url প্রোব করে কুকি ধরার চেষ্টা করবেন কি না (True/False)
PROBE_STREAM_FOR_COOKIES = True


def get_random_user_agent() -> str:
  return random.choice(USER_AGENTS)


def parse_cookie_pairs(raw_cookie: str, target_list: list) -> None:
  if not raw_cookie:
    return
  for match in re.finditer(r"([A-Za-z0-9_\-]+)=([^;,\r\n]+)", raw_cookie):
    k, v = match.group(1).strip(), match.group(2).strip()
    if k.lower() not in {
        "path",
        "domain",
        "expires",
        "max-age",
        "samesite",
        "httponly",
        "secure",
        "priority",
    }:
      pair = f"{k}={v}"
      if pair not in target_list:
        target_list.append(pair)


def extract_cookies_from_response(response, data: dict, channel_meta: dict) -> list:
  cookie_parts = []

  # ১. Response headers থেকে Set-Cookie
  raw_set_cookie = (
      response.headers.get("Set-Cookie")
      or response.headers.get("set-cookie")
      or ""
  )
  parse_cookie_pairs(raw_set_cookie, cookie_parts)

  # ২. Session jar থেকে কুকি
  if hasattr(response, "cookies") and response.cookies:
    for c in response.cookies:
      pair = f"{c.name}={c.value}"
      if pair not in cookie_parts:
        cookie_parts.append(pair)

  # ৩. JSON payload / channelMeta থেকে কুকি বা সাইনড ফিল্ড
  for obj in (channel_meta, data):
    if not isinstance(obj, dict):
      continue

    for key in ("cookie", "cookies", "streamCookie", "hlsCookie"):
      val = obj.get(key)
      if isinstance(val, str) and val.strip():
        parse_cookie_pairs(val, cookie_parts)
      elif isinstance(val, dict):
        for k, v in val.items():
          if k and v is not None:
            pair = f"{k}={v}"
            if pair not in cookie_parts:
              cookie_parts.append(pair)

    edge_policy = (
        obj.get("edgePolicy")
        or obj.get("CloudFront-Policy")
        or obj.get("policy")
    )
    edge_sig = (
        obj.get("edgeSignature")
        or obj.get("CloudFront-Signature")
        or obj.get("signature")
    )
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

  return cookie_parts


def probe_stream_cookie(session: requests.Session, stream_url: str, ua: str) -> str:
  if not PROBE_STREAM_FOR_COOKIES or not stream_url:
    return ""
  probe_headers = {
      "User-Agent": ua,
      "Referer": DEFAULT_REFERER,
      "Origin": DEFAULT_ORIGIN,
  }
  try:
    resp = session.get(stream_url, headers=probe_headers, timeout=6, allow_redirects=True)
    found = []
    raw_sc = resp.headers.get("Set-Cookie") or resp.headers.get("set-cookie") or ""
    parse_cookie_pairs(raw_sc, found)
    if hasattr(resp, "cookies") and resp.cookies:
      for c in resp.cookies:
        pair = f"{c.name}={c.value}"
        if pair not in found:
          found.append(pair)
    return "; ".join(found)
  except Exception:
    return ""


def build_stream_headers(cookie: str, user_agent: str) -> dict:
  headers = {
      "User-Agent": user_agent,
      "Referer": DEFAULT_REFERER,
      "Origin": DEFAULT_ORIGIN,
  }
  if cookie:
    headers["Cookie"] = cookie
  return headers


def generate_playlists():
  print("Fetching channels, probing cookies & building headers...")
  raw_channels = []

  with requests.Session() as session:
    for channel_id in range(100, 411):
      try:
        api_url = f"https://kong.akash-go.com/content-detail/pub/api/v6/channels/{channel_id}"
        ua = get_random_user_agent()
        req_headers = {
            "User-Agent": ua,
            "Accept": "application/json, text/plain, */*",
            "Origin": DEFAULT_ORIGIN,
            "Referer": DEFAULT_REFERER,
            "x-platform": "web",
            "x-app-version": "1.0.0",
            "x-device-id": (
                "web_"
                + "".join(
                    random.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=10)
                )
            ),
        }

        response = session.get(api_url, headers=req_headers, timeout=8)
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
          ).strip()
          category = channel_meta.get("category") or "General"

          cookie_parts = extract_cookies_from_response(
              response, data, channel_meta
          )
          final_cookie = "; ".join(cookie_parts)

          if not final_cookie and stream_url:
            final_cookie = probe_stream_cookie(session, stream_url, ua)

          if not final_cookie:
            final_cookie = DEFAULT_COOKIE

          stream_headers = build_stream_headers(final_cookie, ua)

          if stream_url and channel_name:
            raw_channels.append({
                "name": channel_name,
                "logo": logo_url,
                "stream_url": stream_url,
                "cookie": final_cookie,
                "headers": stream_headers,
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
    m3u_content += f'#EXTVLCOPT:http-referrer={ch["headers"]["Referer"]}\n'
    m3u_content += f'#EXTVLCOPT:http-user-agent={ch["headers"]["User-Agent"]}\n'

    exthttp_payload = {
        "Referer": ch["headers"]["Referer"],
        "Origin": ch["headers"]["Origin"],
        "User-Agent": ch["headers"]["User-Agent"],
    }
    if ch["cookie"]:
      exthttp_payload["cookie"] = ch["cookie"]

    m3u_content += f"#EXTHTTP:{json.dumps(exthttp_payload, ensure_ascii=False)}\n"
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
              "headers": ch["headers"],
          }
          for idx, ch in enumerate(unique_channels)
      ],
  }

  with open("playlist.json", "w", encoding="utf-8") as f:
    json.dump(json_structure, f, indent=2, ensure_ascii=False)

  with_cookie_count = sum(1 for ch in unique_channels if ch["cookie"])
  print(
      f"Total {len(unique_channels)} channels saved with headers"
      f" ({with_cookie_count} with cookies)!"
  )


if __name__ == "__main__":
  generate_playlists()
