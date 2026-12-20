import re
import os
from yandex_music import Client
from yandex_music.utils.request import Request

def _extract_tracks(playlist) -> list[dict]:
    tracks = []
    for short in (playlist.tracks or []):
        try:
            track = short.track
            if track is None:
                continue
            artist = ", ".join(a.name for a in track.artists) if track.artists else "Unknown"
            title = track.title or "Untitled"
            tracks.append({
                "artist": artist,
                "title": title,
                "duration": (getattr(track, "duration_ms", 0) or 0) // 1000,
            })
        except Exception as e:
            print(f"⚠️ Пропускаю трек: {e}")
    return tracks


def _resolve_playlist(client: Client, url: str):
    try:
        playlist = client.playlist(url)
        if playlist:
            return playlist
    except Exception:
        pass

    m = re.search(r"/playlists/([0-9A-Za-z.\-]+)", url)
    if m:
        playlist_id = m.group(1)
        try:
            playlist = client.playlist(playlist_id)
            if playlist:
                return playlist
        except Exception:
            pass

        try:
            search_result = client.search(playlist_id, type_="playlist")
            if search_result and search_result.playlists:
                for pl in search_result.playlists.results or []:
                    if getattr(pl, "playlist_uuid", None) == playlist_id:
                        return pl
                if search_result.playlists.results:
                    return search_result.playlists.results[0]
        except Exception:
            pass

    m = re.search(r"/users/([^/]+)/playlists/(\d+)", url)
    if m:
        login, kind = m.group(1), int(m.group(2))
        try:
            playlist = client.users_playlists(kind, login)
            if playlist:
                return playlist
        except Exception:
            pass

    return None


    proxy_url = os.getenv("YANDEX_PROXY_URL")
    if proxy_url and proxy_url.startswith("socks5://"):
        proxy_url = proxy_url.replace("socks5://", "socks5h://", 1)
    request = Request(proxy_url=proxy_url) if proxy_url else None
    client = Client(request=request).init()
    client = Client()
    playlist = _resolve_playlist(client, url)
    if playlist is None:
        raise RuntimeError(f"Не смог получить плейлист по URL: {url}")
    return _extract_tracks(playlist)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Использование: python yandex_parser.py <URL плейлиста>")
        sys.exit(1)

    url = sys.argv[1]
    tracks = get_playlist_tracks(url)
    print(f"\nНайдено треков: {len(tracks)}\n")
    for i, t in enumerate(tracks, 1):
        print(f"{i:3d}. {t['artist']} — {t['title']} ({t['duration']}с)")


def get_single_track(url: str) -> dict:
    """Получает данные одного трека по ссылке вида .../track/<id>."""
    import re
    from yandex_music import Client

    m = re.search(r"/track/(\d+)", url)
    if not m:
        raise RuntimeError(f"Не смог извлечь ID трека из URL: {url}")
    track_id = m.group(1)

        proxy_url = os.getenv("YANDEX_PROXY_URL")
    if proxy_url and proxy_url.startswith("socks5://"):
        proxy_url = proxy_url.replace("socks5://", "socks5h://", 1)
    request = Request(proxy_url=proxy_url) if proxy_url else None
    client = Client(request=request).init()
    tracks = client.tracks(track_id)
    if not tracks:
        raise RuntimeError(f"Трек {track_id} не найден")

    track = tracks[0]
    artist = ", ".join(a.name for a in track.artists) if track.artists else "Unknown"
    title = track.title or "Untitled"
    return {
        "artist": artist,
        "title": title,
        "duration": (getattr(track, "duration_ms", 0) or 0) // 1000,
    }
