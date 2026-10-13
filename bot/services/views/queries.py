def build_refresh_query(refresh_hours: int, max_age_days: int) -> str:
    max_age_sql = ""
    if max_age_days > 0:
        max_age_sql = f"AND s.created_at >= now() - interval '{max_age_days} days'"
        
    return f"""
        SELECT s.id, s.guild_id, s.user_id, s.user_name, s.url, s.platform, s.current_views, s.views_fail_count, s.views_status, s.last_milestone, s.status, s.admin_message_id
        FROM submissions s
        JOIN guild_settings gs ON s.guild_id = gs.guild_id
        WHERE s.status IN ('accepted', 'pending')
        AND (gs.budget_finished IS NULL OR gs.budget_finished = false)
        AND COALESCE(s.season, 1) = COALESCE(gs.current_season, 1)
        {max_age_sql}
        AND (
            s.views_updated_at IS NULL
            OR (s.views_status IN ('ok', 'failed', 'pending_fetch') AND s.views_updated_at < now() - interval '{refresh_hours} hours')
            OR (s.views_status = 'unavailable' AND s.views_updated_at < now() - interval '24 hours')
        )
        ORDER BY s.views_updated_at ASC NULLS FIRST
        LIMIT 25
        FOR UPDATE OF s SKIP LOCKED
    """
