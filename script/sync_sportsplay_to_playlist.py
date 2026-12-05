import json
import os
import re

PLAYLIST_PATH = "playlist.m3u"
SOURCES_PATH = os.environ.get("SPORTSPLAY_SOURCES_PATH", "script/sportsplay_sources.json")

START_MARKER = "# === SPORTSPLAY SYNC START ==="
END_MARKER = "# === SPORTSPLAY SYNC END ==="


def load_sources(path: str) -> list:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def build_channel_lines(item: dict) -> list:
    name = str(item.get("name", "")).strip()
    url = str(item.get("url", "")).strip()
    if not name or not url:
        return []

    group = str(item.get("group", "Sports")).strip() or "Sports"
    logo = str(item.get("logo", "")).strip()
    referrer = str(item.get("referrer", "")).strip()
    origin = str(item.get("origin", "")).strip()

    logo_attr = f' tvg-logo="{logo}"' if logo else ""
    lines = [f'#EXTINF:-1{logo_attr} group-title="{group}",{name}']

    if referrer:
        lines.append(f"#EXTVLCOPT:http-referrer={referrer}")
    if origin:
        lines.append(f"#EXTVLCOPT:http-origin={origin}")

    lines.append(url)
    return lines


def main():
    sources = load_sources(SOURCES_PATH)
    if not sources:
        raise RuntimeError(f"{SOURCES_PATH} থেকে কোনো চ্যানেল পাওয়া যায়নি।")

    if os.path.exists(PLAYLIST_PATH):
        with open(PLAYLIST_PATH, "r", encoding="utf-8") as f:
            playlist_text = f.read()
    else:
        playlist_text = "#EXTM3U\n"

    block_lines = [START_MARKER]
    synced_count = 0

    for item in sources:
        ch_lines = build_channel_lines(item)
        if ch_lines:
            block_lines.extend(ch_lines)
            synced_count += 1

    if synced_count == 0:
        raise RuntimeError("সঠিক কোনো চ্যানেল এন্ট্রি তৈরি করা যায়নি।")

    block_lines.append(END_MARKER)
    new_block = "\n".join(block_lines)

    if START_MARKER in playlist_text and END_MARKER in playlist_text:
        pattern = re.compile(
            rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
            re.DOTALL,
        )
        updated_text = pattern.sub(new_block, playlist_text)
    else:
        sep = "\n\n" if not playlist_text.endswith("\n\n") else ""
        if not playlist_text.endswith("\n"):
            sep = "\n\n"
        updated_text = playlist_text + sep + new_block + "\n"

    with open(PLAYLIST_PATH, "w", encoding="utf-8") as f:
        f.write(updated_text)

    print(f"Successfully synced {synced_count} SportsPlay channels into {PLAYLIST_PATH}.")


if __name__ == "__main__":
    main()
