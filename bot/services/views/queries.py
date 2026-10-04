def build_refresh_query(refresh_hours: int, max_age_days: int) -> str:
    max_age_sql = ""
    if max_age_days > 0:
        max_age_sql = f"AND created_at >= now() - interval '{max_age_days} days'"
        
    return f"""
        SELECT id, guild_id, user_id, user_name, url, platform, current_views, views_fail_count, views_status, last_milestone, status, admin_message_id
        FROM submissions
        WHERE status IN ('accepted', 'pending')
        {max_age_sql}
        AND (
            views_updated_at IS NULL
            OR (views_status IN ('ok', 'failed', 'pending_fetch') AND views_updated_at < now() - interval '{refresh_hours} hours')
            OR (views_status = 'unavailable' AND views_updated_at < now() - interval '24 hours')
        )
        ORDER BY views_updated_at ASC NULLS FIRST
        LIMIT 25
        FOR UPDATE SKIP LOCKED
    """
