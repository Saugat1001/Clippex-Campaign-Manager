import asyncio
from dataclasses import dataclass
from typing import Protocol, Optional

# Global concurrency lock: Ensures at most ONE headless Chromium scraper runs at any time,
# preventing memory spikes from exceeding Render's 512MB RAM ceiling.
SCRAPER_SEMAPHORE = asyncio.Semaphore(1)

class ViewNotFound(Exception):
    """Video is deleted, private, or region-locked. Do not retry soon."""
    pass

class ViewUnavailable(Exception):
    """Blocked, rate limited, network error, or layout changed. Retry later."""
    pass

@dataclass(frozen=True)
class ViewResult:
    views: int
    source: str

class ViewFetcher(Protocol):
    async def fetch(self, url: str, previous_views: Optional[int] = None) -> ViewResult:
        ...
