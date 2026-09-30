def format_views(views: int | None, status: str) -> str:
    if views is None:
        return "N/A"
    formatted = f"{views:,}"
    if status in ('failed', 'unavailable'):
        return f"{formatted} (last known)"
    return formatted
