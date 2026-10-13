import re
from urllib.parse import urlparse, parse_qs

def normalize_url(url: str) -> tuple[str, str]:
    """
    Normalizes a video URL and determines the platform.
    Returns a tuple of (platform, normalized_url).
    Raises ValueError if the URL is invalid or from an unsupported platform.
    """
    url = url.strip()
    try:
        parsed = urlparse(url)
    except Exception:
        raise ValueError("Invalid URL format.")

    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Invalid URL format. Must include scheme (e.g., https://) and domain.")

    host = parsed.netloc.lower()
    path = parsed.path.rstrip('/')
    
    # YouTube
    if host in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be'):
        platform = 'youtube'
        if host == 'youtu.be':
            # https://youtu.be/ID
            video_id = path.lstrip('/')
            if not video_id:
                raise ValueError("Invalid YouTube URL.")
        else:
            if path.startswith('/shorts/'):
                video_id = path.split('/')[2]
            elif path == '/watch':
                qs = parse_qs(parsed.query)
                if 'v' not in qs:
                    raise ValueError("Invalid YouTube URL: missing 'v' parameter.")
                video_id = qs['v'][0]
            else:
                raise ValueError("Invalid YouTube URL.")
        
        normalized = f"https://www.youtube.com/watch?v={video_id}"
        return platform, normalized

    # TikTok
    if host in ('tiktok.com', 'www.tiktok.com', 'm.tiktok.com', 'vm.tiktok.com', 'vt.tiktok.com', 'tt.site', 'www.tt.site'):
        platform = 'tiktok'
        if host in ('vm.tiktok.com', 'vt.tiktok.com', 'tt.site', 'www.tt.site') or path.startswith('/t/'):
            # Short links: just rebuild with https:// and clean host/path
            clean_host = host.replace('www.', '')
            normalized = f"https://{clean_host}{path}"
        elif '/video/' in path:
            # https://www.tiktok.com/@user/video/ID
            # Ensure it matches /@user/video/ID
            parts = path.split('/')
            if len(parts) >= 4 and parts[-2] == 'video' and parts[-3].startswith('@'):
                normalized = f"https://www.tiktok.com/{parts[-3]}/video/{parts[-1]}"
            else:
                raise ValueError("Invalid TikTok video URL.")
        else:
            raise ValueError("Invalid TikTok URL.")
        return platform, normalized

    # Instagram
    if host in ('instagram.com', 'www.instagram.com'):
        platform = 'instagram'
        parts = path.strip('/').split('/')
        if not parts:
            raise ValueError("Invalid Instagram URL.")
        # /reel/ID or /reels/ID or /p/ID or /tv/ID
        if parts[0] in ('reel', 'reels', 'p', 'tv'):
            if len(parts) < 2:
                raise ValueError("Invalid Instagram URL.")
            # Normalize reels to reel to keep it standard
            normalized = f"https://www.instagram.com/{'reel' if parts[0] == 'reels' else parts[0]}/{parts[1]}/"
        else:
            raise ValueError("Invalid Instagram URL.")
        return platform, normalized

    raise ValueError("Unsupported platform. Please provide a YouTube, TikTok, or Instagram link.")
