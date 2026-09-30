from dataclasses import dataclass
from typing import Protocol, Optional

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
