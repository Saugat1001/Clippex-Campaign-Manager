import pytest
from bot.services.urls import normalize_url

def test_youtube_normalization():
    assert normalize_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == ("youtube", "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert normalize_url("https://youtube.com/watch?v=dQw4w9WgXcQ&feature=youtu.be") == ("youtube", "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert normalize_url("https://m.youtube.com/watch?v=dQw4w9WgXcQ") == ("youtube", "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert normalize_url("https://youtu.be/dQw4w9WgXcQ?t=10") == ("youtube", "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert normalize_url("https://www.youtube.com/shorts/dQw4w9WgXcQ?feature=share") == ("youtube", "https://www.youtube.com/watch?v=dQw4w9WgXcQ")

def test_tiktok_normalization():
    assert normalize_url("https://www.tiktok.com/@user/video/1234567890?is_from_webapp=1") == ("tiktok", "https://www.tiktok.com/@user/video/1234567890")
    assert normalize_url("https://vm.tiktok.com/ZMxxxxxx/") == ("tiktok", "https://vm.tiktok.com/ZMxxxxxx")
    assert normalize_url("https://vt.tiktok.com/ZMxxxxxx") == ("tiktok", "https://vt.tiktok.com/ZMxxxxxx")
    assert normalize_url("https://www.tiktok.com/t/ZTxxxxxx/") == ("tiktok", "https://www.tiktok.com/t/ZTxxxxxx")

def test_instagram_normalization():
    assert normalize_url("https://www.instagram.com/reel/Cxxxxxx/?igshid=YmMyMTA2M2Y=") == ("instagram", "https://www.instagram.com/reel/Cxxxxxx/")
    assert normalize_url("https://instagram.com/p/Cxxxxxx") == ("instagram", "https://www.instagram.com/p/Cxxxxxx/")
    assert normalize_url("https://www.instagram.com/tv/Cxxxxxx/") == ("instagram", "https://www.instagram.com/tv/Cxxxxxx/")

def test_invalid_urls():
    with pytest.raises(ValueError):
        normalize_url("https://twitter.com/status/123")
    with pytest.raises(ValueError):
        normalize_url("just random text")
    with pytest.raises(ValueError):
        normalize_url("https://www.youtube.com/")
