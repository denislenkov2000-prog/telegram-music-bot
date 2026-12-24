import os
import uuid
import yt_dlp


class TrackNotFound(Exception):
    pass


# SoundCloud первым — там реже «Sign in to confirm you're not a bot».
# YouTube — fallback. Если увидишь 403/бот-чек — нужны cookies.txt (см. ниже).
SOURCES = [
    ("scsearch1:{query}", False),
    ("ytsearch1:{query} topic", True),
    ("ytsearch1:{query} audio", True),
    ("ytsearch1:{query}", True),
]

YOUTUBE_CLIENTS = ["android_music", "visionos", "ios", "web_safari", "tv", "web_embedded", "mweb"]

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
