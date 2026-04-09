import os
import time
from typing import List, Dict, Optional
from datetime import datetime, timezone
import httpx
from dotenv import load_dotenv

load_dotenv()
# Подтягиваем переменные из корня проекта если нет в локальном .env
load_dotenv("../.env")

SUPABASE_URL = os.getenv("EXPO_PUBLIC_SUPABASE_URL") or os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("EXPO_PUBLIC_SUPABASE_ANON_KEY") or os.getenv("SUPABASE_KEY")

HEADERS = {
    "apikey": SUPABASE_KEY or "",
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=representation"
}

def upsert_video(
    video_id: str,
    platform: str,
    author: str,
    description: str,
    sound_id: str,
    followers: int,
    thumbnail: str,
    video_url: str,
    hashtags: List[str],
    is_local: bool = False
) -> bool:
    if not SUPABASE_URL: return False
    
    try:
        data = {
            "id": video_id,
            "platform": platform,
            "author": author,
            "description": description[:1000] if description else "",
            "sound_id": sound_id,
            "followers": max(followers, 1),
            "thumbnail": thumbnail,
            "video_url": video_url,
            "is_local": is_local,
        }
        # Использование PostgREST UPSERT (через on_conflict)
        url = f"{SUPABASE_URL}/rest/v1/trend_videos?on_conflict=id"
        headers = {**HEADERS, "Prefer": "resolution=merge-duplicates"}
        res = httpx.post(url, headers=headers, json=data)
        if res.status_code >= 400:
            print(f"⚠️ API Error (upsert_video): {res.text}")
        return res.status_code < 400
    except Exception as e:
        print(f"❌ DB Error upsert_video: {e}")
        return False

def add_snapshot_and_calculate_velocity(
    video_id: str,
    followers: int,
    views: int,
    likes: int,
    comments: int,
    shares: int,
    is_local: bool = False
) -> Optional[Dict]:
    if not SUPABASE_URL: return None

    try:
        ratio_score = round(views / max(followers, 1), 2)
        
        # Запрашиваем предыдущий снапшот
        url_get = f"{SUPABASE_URL}/rest/v1/video_snapshots?video_id=eq.{video_id}&order=timestamp.desc&limit=1"
        res_get = httpx.get(url_get, headers=HEADERS)
        
        velocity_score = 0.0
        
        if res_get.status_code == 200 and len(res_get.json()) > 0:
            last_snap = res_get.json()[0]
            last_views = last_snap.get("views", 0)
            last_time_str = last_snap.get("timestamp")
            if last_time_str:
                try:
                    last_time = datetime.fromisoformat(last_time_str.replace("Z", "+00:00"))
                    now_time = datetime.now(timezone.utc)
                    hours_diff = (now_time - last_time).total_seconds() / 3600.0
                    if hours_diff > 0.1:
                        views_diff = views - last_views
                        velocity_score = round(max(views_diff, 0) / hours_diff, 2)
                except Exception:
                    pass

        velocity_normalized = min(velocity_score / 1000.0, 100)
        trend_score = round((ratio_score * 0.4) + (velocity_normalized * 0.6), 2)
        if is_local: trend_score *= 1.25
        trend_score = round(trend_score, 2)

        snap_data = {
            "video_id": video_id,
            "views": views,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "ratio_score": ratio_score,
            "velocity_score": velocity_score,
            "trend_score": trend_score
        }
        
        url_insert = f"{SUPABASE_URL}/rest/v1/video_snapshots"
        res_ins = httpx.post(url_insert, headers=HEADERS, json=snap_data)
        if res_ins.status_code >= 400:
            print(f"⚠️ API Error (snapshot): {res_ins.text}")
            
        return snap_data
    except Exception as e:
        print(f"❌ DB Error add_snapshot: {e}")
        return None
