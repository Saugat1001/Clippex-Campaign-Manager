import os
from .base import ViewFetcher, ViewResult, ViewNotFound, ViewUnavailable
from .youtube import YouTubeViewFetcher
from .instagram import InstagramViewFetcher

_fetchers = {}

class DummyFetcher(ViewFetcher):
    async def fetch(self, url: str, previous_views: int = None) -> ViewResult:
        raise ViewUnavailable("View fetching is disabled for this platform.")

def get_fetcher(platform: str) -> ViewFetcher:
    if not _fetchers:
        _fetchers['youtube'] = YouTubeViewFetcher()
        _fetchers['tiktok'] = DummyFetcher()
        _fetchers['instagram'] = InstagramViewFetcher()
        
    if platform not in _fetchers:
        raise ValueError(f"No fetcher for platform: {platform}")
    return _fetchers[platform]
