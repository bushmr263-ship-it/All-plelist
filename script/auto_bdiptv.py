from datetime import datetime, timedelta, timezone
import os
import re
import urllib.error
import urllib.parse
import urllib.request

OUTPUT_M3U = "BDIPTV.m3u"
OWNER_NAME = "Shawon"
TELEGRAM_LINK = "https://t.me/+VqDOF_-beaQyMWY1"

SOURCE_BASE_URL = "http://tv.bdiptv.net"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)

# অতিরিক্ত কোনো API বা JSON এন্ডপয়েন্ট পেলে এখানে যোগ করতে পারবেন
EXTRA_API_ENDPOINTS: list[str] = []

CHANNEL_ENTRIES = [
    (
        "SUPER SPORTS CRICKET",
        "103.89.248.26:8082",
        "SUPERSPORTS-CRICKET",
        "66a0f336d916b4a4c48cd3eeea14594ac32190af-206d3e3422ebb06ca80fd275b5f81562-1796289922-1796279122",
    ),
    (
        "BEIN SPORTS 3",
        "103.89.248.30:8082",
        "BEIN-SPORTS-3",
        "5ea07ec4ce9500ef6a1baaf2e965fa127587ac35-ba6ce03132f93a647129c6c1cf169a36-1796287777-1796276977",
    ),
    (
        "BEIN SPORTS 1",
        "103.89.248.14:8082",
        "Bein-hd",
        "79cb987f1ad1d9f6dc8f29729d558d8f477c87a9-ff3f980572d86848ab464d5bd612b5d5-1796287954-1796277154",
    ),
    (
        "Ten Cricket HD",
        "103.89.248.14:8082",
        "Ten-Cricket-HD",
        "518e447f5c625edfeed5244e016115c622cbaa7a-e6182e1e6d3be76fd1cdb0d17ffb8cd1-1796287974-1796277174",
    ),
    (
        "TNT Sports 1",
        "103.89.248.26:8082",
        "TNT-Sports-1",
        "59fa333167d6fdcd41dd427806415c96747044dd-096951e7d952dc49f922386475d3faff-1796288469-1796277669",
    ),
    (
        "TNT Sports 2",
        "103.89.248.22:8082",
        "TNT-Sports-2",
        "951140efdd1c0c6673a97cb655d1153a4470cb5c-f9301f2f428a1ad33fcbeadbadbb7917-1796288285-1796277485",
    ),
    (
        "UK TNT 4",
        "103.89.248.14:8082",
        "Uk-TNT-4",
        "d796c9d82f6f6b208aca4d3a19c2645c596bab9a-e56e01d2786d038975afeedbdc7735bd-1796288010-1796277210",
    ),
    (
        "Willow TV",
        "103.89.248.26:8082",
        "willow",
        "eb2d01289648ececb8b4bf355a91d54d0d26842c-24368b87b38fed313249209da9a072bb-1796288509-1796277709",
    ),
    (
        "Star Sports Select 2",
        "103.89.248.22:8082",
        "Star-sports-select-2",
        "f44942ef37d1dd87f9d8734bf9faa1e1829fe88b-714b4a874ead512610b7c1f42e8d185c-1796288342-1796277542",
    ),
    (
        "Sony TEN 1",
        "103.89.248.30:8082",
        "Sony-TEN-1",
        "7dacc3ac4b83fc7822c5095844b724f78ace05bd-167857d84d57363426fdcac19989164e-1796288083-1796277283",
    ),
    (
        "Sony TEN 3",
        "103.89.248.14:8082",
        "sony-ten3",
        "e2a3b9f43d93fe489edc253fb33d40ef71d161a4-c489e69864718990b96fd0b99bfec8a3-1796288083-1796277283",
    ),
    (
        "Sony TEN 5",
        "103.89.248.26:8082",
        "Sony-TEN-5",
        "1cd45012cc133f92b7ea25b1fae4ad6b29ecc2cc-f4593d3bf3e605dc012c86e2cc6941fa-1796288575-1796277775",
    ),
    (
        "Star Sports 3",
        "103.89.248.22:8082",
        "Star-sport-3",
        "8c7965d098b8184ddc96db40d99db3d78f849560-2766d44bd9fcafe645583041cabf214e-1796288393-1796277593",
    ),
    (
        "Star Gold",
        "103.89.248.30:8082",
        "star-gold",
        "841c4a52c434de074119ace9d14b45539ecc8cf9-7b71ab893f52fc67d00fa2837d182f78-1796288171-1796277371",
    ),
    (
        "LIVE CRICKET",
        "103.89.248.30:8082",
        "LIVE-CRICKET",
        "285f2eed9842f617ccb7b547663f789ef3966dbf-532297e98a8f4c74112213f28d17ec00-1796288203-1796277403",
    ),
    (
        "LIVE CRICKET 1",
        "103.89.248.14:8082",
        "LIVE-CRICKET-1",
        "c00412b6669df71290b04eecaaebb213477aa2c7-89759d2cd6a2db139db599798fbad973-1796288197-1796277397",
    ),
    (
        "STAR SPORTS 1",
        "103.89.248.22:8082",
        "STAR-SPORTS-1",
        "c47b12b64ae974184979945d95fb795631abae89-77546ada052bf48a7bf879c696b02ac0-1796288494-1796277694",
    ),
    (
        "T SPORTS",
        "103.89.248.30:8082",
        "T-SPORTS",
        "47f42644bad02c3de6b40c02e26a7afe15652a31-364a80a868f4d17d1a2d9f6d2a4a8c95-1796288232-1796277432",
    ),
    (
        "PTV SPORTS",
        "103.89.248.14:8082",
        "PTV",
        "3ccf86ec3bc82d80a7fe3ee710c19c83c5024141-8be47a18e42342d681b72a3132f73f0c-1796288225-1796277425",
    ),
]


def http_get_text(url: str, referer: str = SOURCE_BASE_URL + "/", timeout: int = 15) -> str:
    headers = {
        "User-Agent": USER_AGENT,
        "Referer": referer,
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def extract_stream_matches(text: str, found: dict[str, tuple[str, str]]) -> None:
    # Escaped slash (\/) থাকলে স্বাভাবিক / এ রূপান্তর করা হয়
    cleaned = text.replace("\\/", "/")

    pattern = re.compile(
        r"https?://([0-9.]+:\d+|[^/'\"\s?&]+)"
        r"/([^/'\"\s?&]+)"
        r"(?:/tracks-[^/'\"\s?&]+)?"
        r"/(?:index\.fmp4\.m3u8|playlist\.m3u8|embed\.html)"
        r"\?token=([A-Za-z0-9._\-]+)",
        re.IGNORECASE,
    )

    for m in pattern.finditer(cleaned):
        host, slug, token = m.group(1), m.group(2), m.group(3)
        if slug.lower() not in {"tracks-v1", "tracks-a1"}:
            found[slug.lower()] = (host, token)


def collect_tokens_from_source() -> dict[str, tuple[str, str]]:
    found: dict[str, tuple[str, str]] = {}
    targets: list[str] = [f"{SOURCE_BASE_URL}/"] + list(EXTRA_API_ENDPOINTS)

    try:
        home_html = http_get_text(f"{SOURCE_BASE_URL}/")
        extract_stream_matches(home_html, found)

        for script_src in re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', home_html, re.IGNORECASE):
            full_js_url = urllib.parse.urljoin(f"{SOURCE_BASE_URL}/", script_src)
            if full_js_url not in targets:
                targets.append(full_js_url)

        for api_src in re.findall(
            r'https?://[^\s"\'<>]+(?:api|token|stream|live|channel|playlist)[^\s"\'<>]*',
            home_html,
            re.IGNORECASE,
        ):
            clean_api = api_src.replace("\\/", "/")
            if clean_api not in targets:
                targets.append(clean_api)
    except (urllib.error.URLError, TimeoutError, ValueError):
        return found

    for url in targets[:25]:
        try:
            content = http_get_text(url)
            extract_stream_matches(content, found)
        except (urllib.error.URLError, TimeoutError, ValueError):
            continue

    return found


def parse_extra_urls() -> list[tuple[str, str, str, str]]:
    raw = (os.getenv("BDIPTV_EXTRA_URLS") or "").strip()
    if not raw:
        return []

    extra: list[tuple[str, str, str, str]] = []
    for url in re.findall(r"https?://[^\s,]+", raw):
        clean_url = re.sub(r"/tracks-[^/]+/", "/", url)
        m = re.search(
            r"https?://([^/]+)/([^/?#]+)/(?:index\.fmp4\.m3u8|playlist\.m3u8)\?token=([^&\s]+)",
            clean_url,
            re.IGNORECASE,
        )
        if m:
            host, slug, token = m.group(1), m.group(2), m.group(3)
            name = slug.replace("-", " ").upper()
            extra.append((name, host, slug, token))
    return extra


def build_m3u_content(items: list[tuple[str, str, str, str]], bd_time: str, updated_count: int) -> str:
    out_lines = [
        "#EXTM3U",
        "# ==========================================",
        f"# Developed by: {OWNER_NAME}",
        f"# Telegram: {TELEGRAM_LINK}",
        f"# Last Updated: {bd_time} (BD Time)",
        f"# Channels Count: {len(items)} (Auto-updated: {updated_count})",
        "# ==========================================",
        "",
    ]

    for name, host, slug, token in items:
        stream_url = f"http://{host}/{slug}/index.fmp4.m3u8?token={token}"
        ref_url = f"http://{host}/{slug}/embed.html?token={token}&remote=no_check_ip"
        out_lines.append(f"#EXTINF:-1,{name}")
        out_lines.append(f"#EXTVLCOPT:http-referrer={ref_url}")
        out_lines.append(f"#EXTVLCOPT:http-user-agent={USER_AGENT}")
        out_lines.append(stream_url)
        out_lines.append("")

    return "\n".join(out_lines).strip() + "\n"


def main() -> None:
    bd_now = datetime.now(timezone(timedelta(hours=6)))
    bd_time = bd_now.strftime("%Y-%m-%d %H:%M:%S")

    discovered = collect_tokens_from_source()
    resolved_items: list[tuple[str, str, str, str]] = []
    updated_count = 0

    for name, host, slug, old_token in CHANNEL_ENTRIES:
        match = discovered.get(slug.lower())
        if match:
            new_host, new_token = match
            resolved_items.append((name, new_host, slug, new_token))
            updated_count += 1
        else:
            resolved_items.append((name, host, slug, old_token))

    extra_items = parse_extra_urls()
    existing_slugs = {item[2].lower() for item in resolved_items}
    for item in extra_items:
        if item[2].lower() not in existing_slugs:
            resolved_items.append(item)
            existing_slugs.add(item[2].lower())

    m3u_text = build_m3u_content(resolved_items, bd_time, updated_count)

    out_dir = os.path.dirname(OUTPUT_M3U)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
        f.write(m3u_text)

    print(f"[DONE] Saved {len(resolved_items)} channels to {OUTPUT_M3U} (updated {updated_count})")


if __name__ == "__main__":
    main()
