"""Tests for the TikTok view fetcher.

These cover the pure parts (page parsing, host allow-list, number handling) and
the redirect flow using httpx.MockTransport, so no network is needed.
"""
import asyncio
import json

import httpx
import pytest

from bot.services.views.tiktok_views import (
    TikTokBlocked,
    TikTokError,
    TikTokNotFound,
    TikTokViewFetcher,
    assert_tiktok_host,
    parse_stats,
)


def _page(payload: dict, script_id: str = "__UNIVERSAL_DATA_FOR_REHYDRATION__") -> str:
    return f'<html><body><script id="{script_id}" type="application/json">{json.dumps(payload)}</script></body></html>'


def _detail(stats_key: str = "stats", play="12345", status=0) -> dict:
    return {
        "__DEFAULT_SCOPE__": {
            "webapp.video-detail": {
                "statusCode": status,
                "itemInfo": {
                    "itemStruct": {
                        stats_key: {
                            "playCount": play,
                            "diggCount": 10,
                            "commentCount": 2,
                            "shareCount": 1,
                        }
                    }
                },
            }
        }
    }


def test_parse_current_layout_int_counts():
    stats = parse_stats(_page(_detail(play=98765)), "111")
    assert stats.views == 98765
    assert stats.likes == 10 and stats.comments == 2 and stats.shares == 1


def test_parse_string_counts_in_statsV2():
    stats = parse_stats(_page(_detail(stats_key="statsV2", play="4200000")), "111")
    assert stats.views == 4_200_000


def test_parse_older_sigi_layout():
    payload = {"ItemModule": {"111": {"stats": {"playCount": 777}}}}
    stats = parse_stats(_page(payload, script_id="SIGI_STATE"), "111")
    assert stats.views == 777


def test_deleted_or_private_video_is_not_found():
    with pytest.raises(TikTokNotFound):
        parse_stats(_page(_detail(status=10204)), "111")


def test_missing_data_is_blocked_not_zero():
    with pytest.raises(TikTokBlocked):
        parse_stats("<html>captcha</html>", "111")


def test_zero_views_is_valid_and_distinct_from_failure():
    assert parse_stats(_page(_detail(play=0)), "111").views == 0


@pytest.mark.parametrize(
    "url",
    [
        "https://www.tiktok.com/@u/video/1",
        "https://vm.tiktok.com/abc/",
        "https://vt.tiktok.com/abc/",
    ],
)
def test_allowed_hosts(url):
    assert_tiktok_host(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://www.tiktok.com/@u/video/1",
        "https://evil.com/?u=tiktok.com",
        "https://tiktok.com.evil.com/x",
        "http://169.254.169.254/latest/meta-data",
        "https://localhost/",
    ],
)
def test_blocked_hosts(url):
    with pytest.raises(TikTokError):
        assert_tiktok_host(url)


def _fetcher(handler) -> TikTokViewFetcher:
    return TikTokViewFetcher(min_interval=(0, 0), transport=httpx.MockTransport(handler))


def test_short_link_redirect_then_stats():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "vm.tiktok.com":
            return httpx.Response(301, headers={"location": "https://www.tiktok.com/@u/video/555?x=1"})
        return httpx.Response(200, text=_page(_detail(play=321)))

    async def run():
        f = _fetcher(handler)
        try:
            return await f.fetch("https://vm.tiktok.com/abc/")
        finally:
            await f.aclose()

    stats = asyncio.run(run())
    assert stats.views == 321 and stats.video_id == "555"


def test_redirect_to_internal_host_is_refused():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})

    async def run():
        f = _fetcher(handler)
        try:
            await f.fetch("https://vm.tiktok.com/abc/")
        finally:
            await f.aclose()

    with pytest.raises(TikTokError):
        asyncio.run(run())


def test_404_is_not_found_and_403_is_blocked():
    async def run(status: int):
        f = _fetcher(lambda r: httpx.Response(status))
        try:
            await f.fetch("https://www.tiktok.com/@u/video/1")
        finally:
            await f.aclose()

    with pytest.raises(TikTokNotFound):
        asyncio.run(run(404))
    with pytest.raises(TikTokBlocked):
        asyncio.run(run(403))
