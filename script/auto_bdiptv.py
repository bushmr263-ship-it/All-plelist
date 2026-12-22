from datetime import datetime, timedelta, timezone
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

OUTPUT_M3U = "BDIPTV.m3u"
TOKEN_CACHE_JSON = "bdiptv_tokens_cache.json"
REPORT_TXT = "bdiptv_check_report.txt"
OWNER_NAME = "Shawon"
TELEGRAM_LINK = "https://t.me/+VqDOF_-beaQyMWY1"

SOURCE_BASE_URL = "http://tv.bdiptv.net"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)

EXTRA_API_ENDPOINTS: list[str] = []

CHANNEL_ENTRIES = [
    ("SUPER SPORTS CRICKET", "103.89.248.26:8082", "SUPERSPORTS-CRICKET", "66a0f336d916b4a4c48cd3eeea14594ac32190af-206d3e3422ebb06ca80fd275b5f81562-1796289922-1796279122"),
    ("BEIN SPORTS 3", "103.89.248.30:8082", "BEIN-SPORTS-3", "5ea07ec4ce9500ef6a1baaf2e965fa127587ac35-ba6ce03132f93a647129c6c1cf169a36-1796287777-1796276977"),
    ("BEIN SPORTS 1", "103.89.248.14:8082", "Bein-hd", "79cb987f1ad1d9f6dc8f29729d558d8f477c87a9-ff3f980572d86848ab464d5bd612b5d5-1796287954-1796277154"),
    ("Ten Cricket HD", "103.89.248.14:8082", "Ten-Cricket-HD", "518e447f5c625edfeed5244e016115c622cbaa7a-e6182e1e6d3be76fd1cdb0d17ffb8cd1-1796287974-1796277174"),
    ("TNT Sports 1", "103.89.248.26:8082", "TNT-Sports-1", "59fa333167d6fdcd41dd427806415c96747044dd-096951e7d952dc49f922386475d3faff-1796288469-1796277669"),
    ("TNT Sports 2", "103.89.248.22:8082", "TNT-Sports-2", "951140efdd1c0c6673a97cb655d1153a4470cb5c-f9301f2f428a1ad33fcbeadbadbb7917-1796288285-1796277485"),
    ("UK TNT 4", "103.89.248.14:8082", "Uk-TNT-4", "d796c9d82f6f6b208aca4d3a19c2645c596bab9a-e56e01d2786d038975afeedbdc7735bd-1796288010-1796277210"),
    ("Willow TV", "103.89.248.26:8082", "willow", "eb2d01289648ececb8b4bf355a91d54d0d26842c-24368b87b38fed313249209da9a072bb-1796288509-1796277709"),
    ("Star Sports Select 2", "103.89.248.22:8082", "Star-sports-select-2", "f44942ef37d1dd87f9d8734bf9faa1e1829fe88b-714b4a874ead512610b7c1f42e8d185c-1796288342-1796277542"),
    ("Sony TEN 1", "103.89.248.30:8082", "Sony-TEN-1", "7dacc3ac4b83fc7822c5095844b724f78ace05bd-167857d84d57363426fdcac19989164e-1796288083-1796277283"),
    ("Sony TEN 3", "103.89.248.14:8082", "sony-ten3", "e2a3b9f43d93fe489edc253fb33d40ef71d161a4-c489e69864718990b96fd0b99bfec8a3-1796288083-1796277283"),
    ("Sony TEN 5", "103.89.248.26:8082", "Sony-TEN-5", "1cd45012cc133f92b7ea25b1fae4ad6b29ecc2cc-f4593d3bf3e605dc012c86e2cc6941fa-1796288575-1796277775"),
    ("Star Sports 3", "103.89.248.22:8082", "Star-sport-3", "8c7965d098b8184ddc96db40d99db3d78f849560-2766d44bd9fcafe645583041cabf214e-1796288393-1796277593"),
    ("Star Gold", "103.89.248.30:8082", "star-gold", "841c4a52c434de074119ace9d14b45539ecc8cf9-7b71ab893f52fc67d00fa2837d182f78-1796288171-1796277371"),
    ("LIVE CRICKET", "103.89.248.30:8082", "LIVE-CRICKET", "285f2eed9842f617ccb7b547663f789ef3966dbf-532297e98a8f4c74112213f28d17ec00-1796288203-1796277403"),
    ("LIVE CRICKET 1", "103.89.248.14:8082", "LIVE-CRICKET-1", "c00412b6669df71290b04eecaaebb213477aa2c7-89759d2cd6a2db139db599798fbad973-1796288197-1796277397"),
    ("STAR SPORTS 1", "103.89.248.22:8082", "STAR-SPORTS-1", "c47b12b64ae974184979945d95fb795631abae89-77546ada052bf48a7bf879c696b02ac0-1796288494-1796277694"),
    ("T SPORTS", "103.89.248.30:8082", "T-SPORTS", "47f42644bad02c3de6b40c02e26a7afe15652a31-364a80a868f4d17d1a2d9f6d2a4a8c95-1796288232-1796277432"),
    ("PTV SPORTS", "103.89.248.14:8082", "PTV", "3ccf86ec3bc82d80a7fe3ee710c19c83c5024141-8be47a18e42342d681b72a3132f73f0c-1796288225-1796277425"),
]


def http_get_text(url: str, referer: str = SOURCE_BASE_URL + "/", timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Referer": referer})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def extract_stream_matches(text: str, found: dict[str, tuple[str, str]]) -> None:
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
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        print(f"[WARN] Source fetch failed: {exc}")
        return found

    for url in targets[:25]:
        try:
            content = http_get_text(url)
            extract_stream_matches(content, found)
        except (urllib.error.URLError, TimeoutError, ValueError):
            continue

    return found


def load_cached_tokens() -> dict[str, tuple[str, str]]:
    if not os.path.exists(TOKEN_CACHE_JSON):
        return {}
    try:
        with open(TOKEN_CACHE_JSON, "r", encoding="utf-8") as f:
            raw = json.load(f)
        out: dict[str, tuple[str, str]] = {}
        for slug, val in raw.items():
            if isinstance(val, list) and len(val) == 2:
                out[slug.lower()] = (str(val[0]), str(val[1]))
        return out
    except Exception:
        return {}


def save_cached_tokens(tokens: dict[str, tuple[str, str]]) -> None:
    serializable = {k: [v[0], v[1]] for k, v in tokens.items()}
    with open(TOKEN_CACHE_JSON, "w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2)


def parse_extra_urls() -> dict[str, tuple[str, str]]:
    raw = (os.getenv("BDIPTV_EXTRA_URLS") or "").strip()
    if not raw:
        return {}

    extra: dict[str, tuple[str, str]] = {}
    for url in re.findall(r"https?://[^\s,]+", raw):
        clean_url = re.sub(r"/tracks-[^/]+/", "/", url)
        m = re.search(
            r"https?://([^/]+)/([^/?#]+)/(?:index\.fmp4\.m3u8|playlist\.m3u8|embed\.html)\?token=([^&\s]+)",
            clean_url,
            re.IGNORECASE,
        )
        if m:
            host, slug, token = m.group(1), m.group(2), m.group(3)
            extra[slug.lower()] = (host, token)
    return extra


def check_stream_status(url: str, referer: str, timeout: int = 5) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Referer": referer})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return f"HTTP_{resp.status}"
    except urllib.error.HTTPError as e:
        return f"HTTP_{e.code}"
    except Exception as e:
        return f"ERR_{type(e).__name__}"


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
    cached = load_cached_tokens()
    extra = parse_extra_urls()

    merged_overrides: dict[str, tuple[str, str]] = {}
    merged_overrides.update(cached)
    merged_overrides.update(discovered)
    merged_overrides.update(extra)

    resolved_items: list[tuple[str, str, str, str]] = []
    updated_count = 0

    for name, host, slug, old_token in CHANNEL_ENTRIES:
        slug_key = slug.lower()
        if slug_key in extra:
            new_host, new_token = extra[slug_key]
            resolved_items.append((name, new_host, slug, new_token))
            updated_count += 1
        elif slug_key in discovered:
            new_host, new_token = discovered[slug_key]
            resolved_items.append((name, new_host, slug, new_token))
            updated_count += 1
        elif slug_key in cached:
            new_host, new_token = cached[slug_key]
            resolved_items.append((name, new_host, slug, new_token))
        else:
            resolved_items.append((name, host, slug, old_token))

    # নতুন slug (BDIPTV_EXTRA_URLS থেকে এলে) যুক্ত করা
    existing_slugs = {item[2].lower() for item in resolved_items}
    for slug_key, (host, token) in extra.items():
        if slug_key not in existing_slugs:
            resolved_items.append((slug_key.replace("-", " ").upper(), host, slug_key, token))
            existing_slugs.add(slug_key)

    if merged_overrides:
        save_cached_tokens(merged_overrides)

    # Safety Guard: নতুন কিছু না পেলে এবং আগে থেকে BDIPTV.m3u থাকলে চাইলে স্কিপ করতে পারেন
    skip_if_no_new = (os.getenv("BDIPTV_SKIP_IF_EMPTY") or "0").strip() == "1"
    if updated_count == 0 and skip_if_no_new and os.path.exists(OUTPUT_M3U):
        print("[GUARD] No new tokens found; kept existing BDIPTV.m3u")
        return

    m3u_text = build_m3u_content(resolved_items, bd_time, updated_count)
    out_dir = os.path.dirname(OUTPUT_M3U)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
        f.write(m3u_text)

    report_lines = [f"Checked at: {bd_time} (BD Time)", f"Updated: {updated_count}"]
    if (os.getenv("BDIPTV_CHECK_STREAMS") or "0").strip() == "1":
        for name, host, slug, token in resolved_items:
            stream_url = f"http://{host}/{slug}/index.fmp4.m3u8?token={token}"
            ref_url = f"http://{host}/{slug}/embed.html?token={token}&remote=no_check_ip"
            status = check_stream_status(stream_url, ref_url)
            report_lines.append(f"{status} | {name} | {slug}")
        with open(REPORT_TXT, "w", encoding="utf-8") as rf:
            rf.write("\n".join(report_lines) + "\n")

    print(f"[DONE] Saved {len(resolved_items)} channels to {OUTPUT_M3U} (updated {updated_count})")
    print(f"[INFO] Discovered from source: {len(discovered)} | Env overrides: {len(extra)}")


if __name__ == "__main__":
    main()
