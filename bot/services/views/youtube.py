import os
import re
import httpx
from typing import Optional
from .base import ViewFetcher, ViewResult, ViewNotFound, ViewUnavailable

_YT_ID_RE = re.compile(r'(?:v=|/v/|youtu\.be/|/shorts/|/embed/)([^&?/\s]{11})')

class YouTubeViewFetcher(ViewFetcher):
    def __init__(self):
        self.api_key = os.getenv("YOUTUBE_API_KEY")
        self.client = httpx.AsyncClient(timeout=10.0)

    async def aclose(self):
        await self.client.aclose()

    def _extract_id(self, url: str) -> str:
        match = _YT_ID_RE.search(url)
        if not match:
            raise ViewUnavailable("Could not extract YouTube video ID")
        return match.group(1)

    async def fetch(self, url: str, previous_views: Optional[int] = None) -> ViewResult:
        if not self.api_key:
            raise ViewUnavailable("YOUTUBE_API_KEY is not configured")
            
        video_id = self._extract_id(url)
        try:
            resp = await self.client.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "statistics", "id": video_id, "key": self.api_key}
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            raise ViewUnavailable(f"Network error: {e}")

        data = resp.json()
        items = data.get("items", [])
        if not items:
            raise ViewNotFound("Video not found or is private")

        stats = items[0].get("statistics", {})
        views = stats.get("viewCount")
        if views is None:
            # It's possible for some videos to hide view counts, but usually they are 0
            return ViewResult(views=0, source="youtube")
            
        return ViewResult(views=int(views), source="youtube")
