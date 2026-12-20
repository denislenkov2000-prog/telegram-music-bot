import os
import uuid
import yt_dlp


class TrackNotFound(Exception):
    pass


SOURCES = [
    ("ytsearch1:{query} topic", True),
    ("ytsearch1:{query} audio", True),
    ("ytsearch1:{query}", True),
    ("scsearch1:{query}", False),
]

YOUTUBE_CLIENTS = ["android_music", "visionos", "ios", "web_safari"]

FORMAT_SELECTOR = "bestaudio*[vcodec=none]/bestaudio*/best"


def _try_download(search: str, out_dir: str, is_youtube: bool, min_duration: int):
    base = uuid.uuid4().hex
    out_tmpl = os.path.join(out_dir, f"{base}.%(ext)s")

    opts = {
        "format": FORMAT_SELECTOR,
        "outtmpl": out_tmpl,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "default_search": "auto",
        "retries": 3,
        "fragment_retries": 3,
        "match_filter": yt_dlp.utils.match_filter_func(
            f"duration > {min_duration} & duration < 900"
        ),
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
    }
    if is_youtube:
        opts["extractor_args"] = {"youtube": {"player_client": YOUTUBE_CLIENTS}}

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(search, download=True)
            if info is None:
                return None, None
            if "entries" in info:
                if not info["entries"]:
                    return None, None
                info = info["entries"][0]

            mp3_path = os.path.join(out_dir, f"{base}.mp3")
            if os.path.exists(mp3_path):
                return mp3_path, {
                    "source": info.get("extractor"),
                    "url": info.get("webpage_url"),
                    "uploader": info.get("uploader"),
                    "duration": info.get("duration") or 0,
                }
    except Exception as e:
        print(f"  attempt failed: {e}")
    return None, None


def _normalize(s: str) -> str:
    return s.replace("ё", "е").replace("Ё", "Е").strip()


def download_mp3(artist: str, title: str, out_dir: str = "tmp", min_duration: int = 30) -> tuple[str, dict]:
    os.makedirs(out_dir, exist_ok=True)
    artist_n = _normalize(artist)
    title_n = _normalize(title)

    queries = [
        f"{artist_n} {title_n}",
        f"{title_n} {artist_n}",
        f"{artist_n} - {title_n}",
    ]

    # Ослабляем нижний порог: если ожидается длинный трек,
    # но на YouTube есть только короткая версия — лучше взять её, чем ничего
    min_dur = max(int(min_duration * 0.5), 15) if min_duration > 30 else min_duration

    for q in queries:
        for template, is_youtube in SOURCES:
            search = template.format(query=q)
            print(f"[downloader] try: {search}")
            path, meta = _try_download(search, out_dir, is_youtube, min_dur)
            if path:
                print(f"[downloader] OK: {meta.get('uploader')} — {meta.get('duration')}s")
                return path, meta

    raise TrackNotFound(f"Не нашёл: {artist} — {title}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Использование: python downloader.py <исполнитель> <название>")
        sys.exit(1)

    artist, title = sys.argv[1], sys.argv[2]
    print(f"Ищу: {artist} — {title}")
    try:
        path, meta = download_mp3(artist, title)
        size_mb = os.path.getsize(path) / (1024 * 1024)
        print(f"OK: {path}")
        print(f"   Размер: {size_mb:.2f} MB")
        print(f"   Источник: {meta.get('source')}")
        print(f"   Длительность: {meta.get('duration')}s")
    except TrackNotFound as e:
        print(f"FAIL: {e}")
        sys.exit(1)
