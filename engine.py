import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from datetime import datetime

# Импортируем из текущего модуля
from main import scrape_tiktok, scrape_instagram
from database import upsert_video, add_snapshot_and_calculate_velocity

scheduler = AsyncIOScheduler()

# Ключевые слова для регулярного слежения (Local Priorities)
TRACKING_KEYWORDS_TIKTOK = ["казахстан", "алматы", "трендкз", "астана"]
TRACKING_HASHTAGS_IG = ["казахстан", "алматы"]

async def ingestion_task():
    """Фоновая задача (Cron): Собирает тренды и делает снапшоты в Supabase."""
    print(f"[{datetime.utcnow().isoformat()}] 🔄 Запуск Ingestion Task (Scrape & Snapshot)...")
    
    # 1. TikTok
    for keyword in TRACKING_KEYWORDS_TIKTOK:
        try:
            print(f"   -> Скрапинг TikTok: {keyword}")
            videos = await scrape_tiktok(keyword, count=15)
            for v in videos:
                # Звук в PyTok обычно скрыт глубоко, но для прототипа используем заглушку или ID хэша
                fake_sound_id = f"sound_{v.author}" 
                is_local = "казахстан" in keyword or "алматы" in keyword or "астана" in keyword
                
                # Сохраняем видео инфо
                upsert_video(
                    video_id=v.id,
                    platform=v.platform,
                    author=v.author,
                    description=v.description,
                    sound_id=fake_sound_id,
                    followers=v.followers,
                    thumbnail=v.thumbnail,
                    video_url=v.video_url or "",
                    hashtags=v.hashtags,
                    is_local=is_local
                )
                
                # Делаем слепок метрик
                snap = add_snapshot_and_calculate_velocity(
                    video_id=v.id,
                    followers=v.followers,
                    views=v.views,
                    likes=v.likes,
                    comments=v.comments,
                    shares=v.reposts,
                    is_local=is_local
                )
                if snap and snap.get('ratio_score', 0) > 10:
                    print(f"   🔥 Аномалия (Ratio > 10)! {v.author} (Ratio: {snap['ratio_score']})")
                
        except Exception as e:
            print(f"   ❌ Ошибка Ingestion (TikTok - {keyword}): {e}")

    # 2. Instagram
    # Instaloader синхронный, поэтому крутим через thread
    loop = asyncio.get_event_loop()
    for tag in TRACKING_HASHTAGS_IG:
        try:
            print(f"   -> Скрапинг Reels: #{tag}")
            videos = await loop.run_in_executor(None, scrape_instagram, tag, 15)
            for v in videos:
                is_local = "казахстан" in tag or "алматы" in tag
                upsert_video(
                    video_id=v.id,
                    platform=v.platform,
                    author=v.author,
                    description=v.description,
                    sound_id="ig_sound",
                    followers=v.followers,
                    thumbnail=v.thumbnail,
                    video_url=v.video_url or "",
                    hashtags=v.hashtags,
                    is_local=is_local
                )
                add_snapshot_and_calculate_velocity(
                    video_id=v.id,
                    followers=v.followers,
                    views=v.views,
                    likes=v.likes,
                    comments=v.comments,
                    shares=v.reposts,
                    is_local=is_local
                )
        except Exception as e:
            print(f"   ❌ Ошибка Ingestion (Reels - {tag}): {e}")

    print(f"[{datetime.utcnow().isoformat()}] ✅ Ingestion Task завершен.")

def start_scheduler():
    # Запускаем задачу каждые 2 часа (в минутах = 120)
    scheduler.add_job(ingestion_task, 'interval', minutes=120)
    scheduler.start()
    print("⏰ APScheduler запущен: сбор данных каждые 2 часа.")
