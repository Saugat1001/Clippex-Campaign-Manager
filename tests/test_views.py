import pytest
from bot.services.views.base import ViewNotFound, ViewUnavailable
from bot.services.views.youtube import YouTubeViewFetcher
from bot.services.views.tiktok import TikTokAdapter
from bot.services.views.tiktok_views import TikTokNotFound, TikTokBlocked, TikTokStats

def test_youtube_extract_id():
    fetcher = YouTubeViewFetcher()
    assert fetcher._extract_id("https://youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert fetcher._extract_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert fetcher._extract_id("https://youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    with pytest.raises(ViewUnavailable):
        fetcher._extract_id("https://youtube.com/")

class FakeInternalTikTok:
    def __init__(self, err=None, stats=None):
        self.err = err
        self.stats = stats
    
    async def fetch(self, url: str):
        if self.err:
            raise self.err
        return self.stats

@pytest.mark.asyncio
async def test_tiktok_adapter_success():
    adapter = TikTokAdapter()
    adapter.fetcher = FakeInternalTikTok(stats=TikTokStats("1", 100, 10, 1, 0, "url"))
    res = await adapter.fetch("url")
    assert res.views == 100
    assert res.source == "tiktok"

@pytest.mark.asyncio
async def test_tiktok_adapter_exceptions():
    adapter = TikTokAdapter()
    adapter.fetcher = FakeInternalTikTok(err=TikTokNotFound("deleted"))
    with pytest.raises(ViewNotFound):
        await adapter.fetch("url")

    adapter.fetcher = FakeInternalTikTok(err=TikTokBlocked("blocked"))
    with pytest.raises(ViewUnavailable):
        await adapter.fetch("url")

def test_refresh_query_logic():
    from bot.services.views.queries import build_refresh_query
    
    # 1. Test basic with max_age_days = 0
    q1 = build_refresh_query(3, 0)
    assert "interval '3 hours'" in q1
    assert "interval '24 hours'" in q1
    assert "views_updated_at IS NULL" in q1
    assert "status = 'accepted'" in q1
    assert "created_at >=" not in q1
    assert "FOR UPDATE SKIP LOCKED" in q1
    
    # 2. Test with max_age_days = 7
    q2 = build_refresh_query(5, 7)
    assert "interval '5 hours'" in q2
    assert "interval '7 days'" in q2
    assert "created_at >= now() - interval '7 days'" in q2
