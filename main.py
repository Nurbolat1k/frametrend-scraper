"""
FrameTrend Scraper Microservice
================================
Реальные тренды из TikTok и Instagram через PyTok + Instaloader.
Запуск: uvicorn main:app --reload --port 8001
"""

import os
import json
import asyncio
import hashlib
import time
from typing import Optional, List
from datetime import datetime

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from cachetools import TTLCache
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="FrameTrend Scraper API", version="1.0.0")

# Разрешаем CORS для Expo / Next.js
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Кэш: 30 минут чтобы не банили
tiktok_cache = TTLCache(maxsize=200, ttl=1800)
instagram_cache = TTLCache(maxsize=200, ttl=1800)

@app.on_event("startup")
def startup_event():
    import engine
    engine.start_scheduler()

# ────────────────────────────────────────────────────────────────────
# Модели ответа
# ────────────────────────────────────────────────────────────────────

class TrendVideo(BaseModel):
    id: str
    platform: str          # TikTok | Reels | Shorts
    author: str
    description: str
    views: int
    likes: int
    comments: int
    reposts: int
    followers: int
    thumbnail: str
    video_url: Optional[str] = None
    date: str
    hashtags: List[str] = []
    # Вычисляемые метрики
    viral_score: float     # views/followers
    er: float              # engagement rate

class TrendsResponse(BaseModel):
    platform: str
    query: str
    videos: List[TrendVideo]
    fetched_at: str
    source: str            # "live" | "cache" | "fallback"


# ────────────────────────────────────────────────────────────────────
# TikTok Scraper (через PyTok + Playwright)
# ────────────────────────────────────────────────────────────────────

async def scrape_tiktok(keyword: str, count: int = 20) -> List[TrendVideo]:
    """Скрапит TikTok по хэштегу или ключевому слову через PyTok."""
    try:
        from pytok.api import PyTok

        videos_data = []
        async with PyTok(headless=True) as api:
            # По хэштегу
            tag = api.hashtag(name=keyword.replace(" ", "").replace("#", ""))
            async for video in tag.videos(count=count):
                try:
                    info = video.as_dict
                    author = info.get("author", {})
                    stats = info.get("stats", {})
                    author_stats = info.get("authorStats", {})

                    views = stats.get("playCount", 0)
                    likes = stats.get("diggCount", 0)
                    comments = stats.get("commentCount", 0)
                    reposts = stats.get("shareCount", 0)
                    followers = author_stats.get("followerCount", 1) or 1
                    er = round((likes + comments + reposts) / max(views, 1) * 100, 2)
                    viral = round(views / max(followers, 1), 1)

                    thumb = info.get("video", {}).get("cover", "")
                    create_time = info.get("createTime", 0)
                    date_str = datetime.fromtimestamp(create_time).strftime("%d.%m.%Y") if create_time else "Сегодня"

                    desc = info.get("desc", "")
                    hashtags = [c["hashtagName"] for c in info.get("challenges", []) if "hashtagName" in c]

                    videos_data.append(TrendVideo(
                        id=str(info.get("id", "")),
                        platform="TikTok",
                        author=f"@{author.get('uniqueId', 'unknown')}",
                        description=desc[:200],
                        views=views,
                        likes=likes,
                        comments=comments,
                        reposts=reposts,
                        followers=followers,
                        thumbnail=thumb,
                        video_url=f"https://www.tiktok.com/@{author.get('uniqueId','')}",
                        date=date_str,
                        hashtags=hashtags[:5],
                        viral_score=viral,
                        er=er,
                    ))
                except Exception as e:
                    print(f"⚠️ Skip video: {e}")
                    continue

        return videos_data

    except ImportError:
        print("⚠️ PyTok не установлен — используем fallback")
        return []
    except Exception as e:
        print(f"❌ TikTok scrape error: {e}")
        return []


# ────────────────────────────────────────────────────────────────────
# Instagram / Reels Scraper (через Instaloader)
# ────────────────────────────────────────────────────────────────────

def scrape_instagram(keyword: str, count: int = 20) -> List[TrendVideo]:
    """Скрапит Instagram Reels по хэштегу через Instaloader."""
    try:
        import instaloader

        IG_USER = os.getenv("IG_USERNAME", "")
        IG_PASS = os.getenv("IG_PASSWORD", "")

        L = instaloader.Instaloader(
            download_videos=False,
            download_video_thumbnails=True,
            download_geotags=False,
            download_comments=False,
            save_metadata=False,
            compress_json=False,
            quiet=True,
        )

        # Логин если есть credentials (без — ограниченный доступ)
        if IG_USER and IG_PASS:
            try:
                L.login(IG_USER, IG_PASS)
            except Exception as e:
                print(f"⚠️ IG login failed: {e}")

        hashtag = instaloader.Hashtag.from_name(L.context, keyword.replace("#", "").replace(" ", ""))
        posts = []
        fetched = 0

        for post in hashtag.get_posts():
            if fetched >= count:
                break
            try:
                # Только видео/reels
                if not post.is_video:
                    continue

                views = post.video_view_count or 0
                likes = post.likes or 0
                comments = post.comments or 0
                followers = post.owner_profile.followers if post.owner_profile else 1

                er = round((likes + comments) / max(views, 1) * 100, 2)
                viral = round(views / max(followers, 1), 1)

                thumb = post.url  # image thumbnail
                date_str = post.date_local.strftime("%d.%m.%Y") if post.date_local else "Недавно"
                tags = list(post.caption_hashtags)[:5] if post.caption_hashtags else []

                posts.append(TrendVideo(
                    id=str(post.shortcode),
                    platform="Reels",
                    author=f"@{post.owner_username}",
                    description=(post.caption or "")[:200],
                    views=views,
                    likes=likes,
                    comments=comments,
                    reposts=0,
                    followers=followers,
                    thumbnail=thumb,
                    video_url=f"https://www.instagram.com/reel/{post.shortcode}/",
                    date=date_str,
                    hashtags=tags,
                    viral_score=viral,
                    er=er,
                ))
                fetched += 1

            except Exception as e:
                print(f"⚠️ Skip IG post: {e}")
                continue

        return posts

    except ImportError:
        print("⚠️ Instaloader не установлен")
        return []
    except Exception as e:
        print(f"❌ Instagram scrape error: {e}")
        return []


# ────────────────────────────────────────────────────────────────────
# Эндпоинты
# ────────────────────────────────────────────────────────────────────

@app.get("/")
def root():
    return {
        "service": "FrameTrend Scraper",
        "version": "1.0.0",
        "endpoints": ["/trends/tiktok", "/trends/instagram", "/trends/all", "/health"]
    }

@app.get("/health")
def health():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}


@app.get("/trends/tiktok", response_model=TrendsResponse)
async def get_tiktok_trends(
    q: str = Query("казахстан тренд", description="Ключевое слово или хэштег"),
    count: int = Query(20, ge=5, le=50),
):
    """
    Получить трендовые TikTok видео по ключевому слову.
    Кэшируется 30 минут.
    """
    cache_key = f"tik:{hashlib.md5(f'{q}{count}'.encode()).hexdigest()}"

    if cache_key in tiktok_cache:
        data = tiktok_cache[cache_key]
        return TrendsResponse(**data, source="cache")

    videos = await scrape_tiktok(q, count)
    source = "live"

    if not videos:
        # Fallback — генерируем AI данные через Cohere (сервис не упадёт)
        videos = _fallback_videos("TikTok", q)
        source = "fallback"

    # Сортировка по виральности
    videos.sort(key=lambda v: v.viral_score, reverse=True)

    result = {
        "platform": "TikTok",
        "query": q,
        "videos": [v.model_dump() for v in videos],
        "fetched_at": datetime.utcnow().isoformat(),
    }
    tiktok_cache[cache_key] = result

    return TrendsResponse(**result, source=source)


@app.get("/trends/instagram", response_model=TrendsResponse)
async def get_instagram_trends(
    q: str = Query("казахстан", description="Хэштег без #"),
    count: int = Query(20, ge=5, le=50),
):
    """
    Получить трендовые Instagram Reels по хэштегу.
    Кэшируется 30 минут.
    """
    cache_key = f"ig:{hashlib.md5(f'{q}{count}'.encode()).hexdigest()}"

    if cache_key in instagram_cache:
        data = instagram_cache[cache_key]
        return TrendsResponse(**data, source="cache")

    loop = asyncio.get_event_loop()
    videos = await loop.run_in_executor(None, scrape_instagram, q, count)
    source = "live"

    if not videos:
        videos = _fallback_videos("Reels", q)
        source = "fallback"

    videos.sort(key=lambda v: v.viral_score, reverse=True)

    result = {
        "platform": "Reels",
        "query": q,
        "videos": [v.model_dump() for v in videos],
        "fetched_at": datetime.utcnow().isoformat(),
    }
    instagram_cache[cache_key] = result

    return TrendsResponse(**result, source=source)


@app.get("/trends/all")
async def get_all_trends(
    q: str = Query("казахстан"),
    count: int = Query(10, ge=5, le=25),
):
    """Тренды из обоих платформ одновременно."""
    tiktok_task = get_tiktok_trends(q=q, count=count)
    ig_task = get_instagram_trends(q=q, count=count)

    tiktok_result, ig_result = await asyncio.gather(tiktok_task, ig_task)

    all_videos = tiktok_result.videos + ig_result.videos
    all_videos.sort(key=lambda v: v.viral_score, reverse=True)

    return {
        "query": q,
        "total": len(all_videos),
        "tiktok_count": len(tiktok_result.videos),
        "instagram_count": len(ig_result.videos),
        "videos": all_videos,
        "fetched_at": datetime.utcnow().isoformat(),
        "sources": {
            "tiktok": tiktok_result.source,
            "instagram": ig_result.source,
        }
    }


# ────────────────────────────────────────────────────────────────────
# Полноценный Trend Engine Endpoint (Outliers & Velocity)
# ────────────────────────────────────────────────────────────────────

@app.get("/trends/engine")
async def get_hot_trends(limit: int = 10, local_only: bool = False):
    """
    Выдает самые горячие тренды из базы данных (Supabase) через REST API.
    """
    from database import SUPABASE_URL, HEADERS
    import httpx
    
    if not SUPABASE_URL:
        return {"status": "error", "message": "Supabase not configured. Please use /trends/all."}

    try:
        # Запрашиваем через REST
        url = f"{SUPABASE_URL}/rest/v1/video_snapshots?select=video_id,trend_score,velocity_score,ratio_score,timestamp,trend_videos(platform,author,description,thumbnail,video_url,followers)&order=trend_score.desc&limit={limit * 3}"
        res = httpx.get(url, headers=HEADERS)
        
        if res.status_code >= 400 or not res.json():
            return {"status": "empty", "videos": []}
            
        data = res.json()
    except Exception as e:
        print(f"Error fetching trends: {e}")
        return {"status": "error", "message": str(e)}

    # Дедупликация (оставляем только самый свежий снапшот каждого видео)
    seen = set()
    unique_hot = []
    
    for snap in data:
        vid = snap.get("video_id")
        if vid in seen: continue
        seen.add(vid)
        
        video_data = snap.get("trend_videos")
        if not video_data: continue

        unique_hot.append({
            "id": vid,
            "platform": video_data.get("platform"),
            "author": video_data.get("author"),
            "description": video_data.get("description"),
            "thumbnail": video_data.get("thumbnail"),
            "video_url": video_data.get("video_url"),
            "trend_score": snap.get("trend_score"),
            "velocity": snap.get("velocity_score"),
            "ratio": snap.get("ratio_score"),
            "stats": f"Растет на {snap.get('velocity_score', 0)} просмотров/час",
            "is_outlier": snap.get("ratio_score", 0) > 10
        })
        if len(unique_hot) == limit:
            break

    return {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
        "hot_trends": unique_hot
    }

# ────────────────────────────────────────────────────────────────────
# Fallback (если скрапинг не прошёл)
# ────────────────────────────────────────────────────────────────────

def _fallback_videos(platform: str, query: str) -> List[TrendVideo]:
    """Заглушка с реалистичными метриками пока скрапер недоступен."""
    import random
    fallbacks = [
        {"desc": f"Тренд: {query} — как это делают топ блогеры", "viral": 145},
        {"desc": f"POV: ты работаешь в сфере {query} в Алматы", "viral": 89},
        {"desc": f"3 секрета успеха в нише {query} которые не расскажут", "viral": 67},
        {"desc": f"До/После: трансформация в {query} за 30 дней", "viral": 210},
        {"desc": f"Что я узнал про {query} за 1 год работы", "viral": 55},
    ]
    return [
        TrendVideo(
            id=f"fb_{i}_{int(time.time())}",
            platform=platform,
            author=f"@trend_{query.replace(' ', '_')}_{i}",
            description=f["desc"],
            views=random.randint(50000, 2000000),
            likes=random.randint(5000, 150000),
            comments=random.randint(100, 5000),
            reposts=random.randint(50, 10000),
            followers=random.randint(1000, 50000),
            thumbnail=f"https://picsum.photos/400/700?random={i*13+hash(query)%100}",
            video_url=None,
            date="Сегодня",
            hashtags=[query.replace(" ", ""), "казахстан", "тренд"],
            viral_score=float(f["viral"]),
            er=round(random.uniform(2.5, 18.0), 2),
        )
        for i, f in enumerate(fallbacks)
    ]
