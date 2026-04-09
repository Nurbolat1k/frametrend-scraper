-- Миграция для системы FrameTrend Engine 

CREATE TABLE IF NOT EXISTS public.trend_videos (
    id TEXT PRIMARY KEY,               -- Уникальный ID видео (из TikTok/Insta)
    platform TEXT NOT NULL,            -- 'TikTok' или 'Reels'
    author TEXT NOT NULL,              -- Имя автора
    description TEXT,                  -- Описание/Хук
    sound_id TEXT,                     -- ID звука для поиска трендов по аудио
    followers BIGINT DEFAULT 1,        -- Кол-во подписчиков (для Outlier Logic)
    thumbnail TEXT,                    -- Ссылка на обложку
    video_url TEXT,                    -- Ссылка на видео
    is_local BOOLEAN DEFAULT false,    -- Флаг для КЗ трендов (Local Coefficient)
    created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now())
);

CREATE TABLE IF NOT EXISTS public.video_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_id TEXT REFERENCES public.trend_videos(id) ON DELETE CASCADE,
    timestamp TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()),
    views BIGINT DEFAULT 0,
    likes BIGINT DEFAULT 0,
    comments BIGINT DEFAULT 0,
    shares BIGINT DEFAULT 0,
    
    -- Вычисляемые колонки
    ratio_score FLOAT DEFAULT 0.0,     -- Views / Followers
    velocity_score FLOAT DEFAULT 0.0,  -- ΔViews / ΔTime (прирост)
    trend_score FLOAT DEFAULT 0.0      -- Итоговый скоринг тренда (Ratio + Velocity + LocalBonus)
);

-- Индексы для быстрой выборки топ-трендов
CREATE INDEX IF NOT EXISTS idx_snapshots_video_id ON public.video_snapshots(video_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_trend_score ON public.video_snapshots(trend_score DESC);
CREATE INDEX IF NOT EXISTS idx_videos_sound_id ON public.trend_videos(sound_id);
