import asyncio
import logging
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import FSInputFile, BotCommand, InlineQueryResultAudio

from downloader import download_mp3, TrackNotFound
from cache import get_file_id, get_file_info, save_file_id

load_dotenv()
bot = Bot(token=os.getenv("BOT_TOKEN"))
dp = Dispatcher()

MAX_SIZE_MB = 50
TMP_DIR = Path("tmp")
TMP_DIR.mkdir(exist_ok=True)


@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "Привет! 👋\n\n"
        "Напиши название песни (можно с исполнителем) — найду и пришлю mp3.\n"
        "Например: Imagine Dragons Believer\n\n"
        "В любом чате: @имя_бота <название> — поиск."
    )


@dp.message(Command("help"))
async def help_cmd(message: types.Message):
    await message.answer(
        "Как пользоваться:\n\n"
        "• Просто напиши «Исполнитель Название» — пришлю mp3\n"
        "• Инлайн-поиск: @имя_бота <название> в любом чате"
    )


def _search_itunes(query: str) -> dict:
    """Поиск метаданных через iTunes Search API."""
    r = requests.get(
        "https://itunes.apple.com/search",
        params={"term": query, "entity": "song", "limit": 1},
        timeout=15,
    )
    r.raise_for_status()
    data = r.json()
    results = data.get("results", [])
    if not results:
        raise RuntimeError(f"Ничего не найдено по запросу: {query}")
    track = results[0]
    return {
        "artist": track.get("artistName", "Unknown"),
        "title": track.get("trackName", "Untitled"),
        "duration": (track.get("trackTimeMillis") or 0) // 1000,
    }


@dp.message()
async def handle_message(message: types.Message):
    text = (message.text or "").strip()
    if not text:
        return

    if "music.yandex" in text or "yandex.ru" in text:
        await message.answer(
            "Ссылки на Яндекс Музыку больше не поддерживаются.\n"
            "Напиши название песни текстом — например: Chester Nebro Ты моё солнце"
        )
        return

    await message.answer(f"🔍 Ищу: {text}")
    try:
        track = await asyncio.to_thread(_search_itunes, text)
    except Exception as e:
        await message.answer(f"❌ Не смог найти: {e}")
        return

    await message.answer(f"🎵 Нашёл: {track['artist']} — {track['title']}")
    await send_audio(
        message.chat.id, track["artist"], track["title"], track.get("duration", 0)
    )


async def send_audio(
    chat_id: int, artist: str, title: str, expected_duration: int = 0
) -> str:
    # 1) Кэш
    info = get_file_info(artist, title)
    if info:
        cached_dur = info.get("duration", 0)
        use_cache = True
        if expected_duration > 0 and cached_dur > 0 and cached_dur < expected_duration * 0.6:
            print(f"⚠️ Кэш «{artist} — {title}» короткий, перекачиваю")
            use_cache = False
        if use_cache:
            try:
                await bot.send_audio(chat_id, info["file_id"], caption=f"{artist} — {title}")
                await asyncio.sleep(0.5)
                return "cache"
            except Exception:
                pass

    # 2) Скачивание
    min_dur = max(int(expected_duration * 0.6), 20) if expected_duration > 0 else 30
    try:
        path, meta = await asyncio.to_thread(download_mp3, artist, title, "tmp", min_dur)
    except TrackNotFound:
        await bot.send_message(chat_id, f"⚠️ {artist} — {title}: не найден")
        return "fail"
    except Exception as e:
        await bot.send_message(chat_id, f"⚠️ {artist} — {title}: ошибка {e}")
        return "fail"

    # 3) Проверка длительности
    actual_dur = meta.get("duration", 0) or 0
    if expected_duration > 0 and actual_dur > 0 and actual_dur < expected_duration * 0.6:
        os.remove(path)
        await bot.send_message(
            chat_id,
            f"⚠️ {artist} — {title}: нашёл только короткую версию "
            f"({actual_dur}с вместо {expected_duration}с)",
        )
        return "fail"

    # 4) Размер
    size_mb = os.path.getsize(path) / (1024 * 1024)
    if size_mb > MAX_SIZE_MB:
        os.remove(path)
        await bot.send_message(chat_id, f"⚠️ {artist} — {title}: {size_mb:.1f} МБ > 50 МБ")
        return "fail"

    # 5) Отправка
    try:
        sent = await bot.send_audio(
            chat_id,
            FSInputFile(path),
            performer=artist,
            title=title,
            caption=f"{artist} — {title}\nисточник: {meta.get('source')}",
        )
        if sent.audio and sent.audio.file_id:
            save_file_id(artist, title, sent.audio.file_id, int(actual_dur))
        return "ok"
    except Exception as e:
        await bot.send_message(chat_id, f"⚠️ {artist} — {title}: не смог отправить ({e})")
        return "fail"
    finally:
        if os.path.exists(path):
            os.remove(path)


@dp.inline_query()
async def inline_search(query: types.InlineQuery):
    text = query.query.strip()
    if not text:
        await query.answer([], cache_time=5)
        return

    results = []
    try:
        r = await asyncio.to_thread(
            requests.get,
            "https://itunes.apple.com/search",
            params={"term": text, "entity": "song", "limit": 10},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        itunes_results = data.get("results", [])
    except Exception as e:
        print(f"inline search error: {e}")
        await query.answer([], cache_time=5)
        return

    for i, track in enumerate(itunes_results[:8]):
        try:
            artist = track.get("artistName", "Unknown")
            title = track.get("trackName", "Untitled")
            duration = (track.get("trackTimeMillis") or 0) // 1000
            preview_url = track.get("previewUrl")
            if not preview_url:
                continue
            results.append(
                InlineQueryResultAudio(
                    id=str(track.get("trackId", i)),
                    audio_url=preview_url,
                    title=title,
                    performer=artist,
                    audio_duration=duration,
                    caption=f"{artist} — {title}",
                )
            )
        except Exception:
            continue

    try:
        await query.answer(results=results, cache_time=300, is_personal=True)
    except Exception as e:
        print(f"inline answer error: {e}")


async def main():
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    await bot.set_my_commands([
        BotCommand(command="start", description="🏠 Запустить бота"),
        BotCommand(command="help", description="❓ Помощь"),
    ])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
