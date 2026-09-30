from bot.db import db
from datetime import datetime, timedelta

async def get_period_stats(conn, guild_id: int, start_date: datetime, end_date: datetime):
    rows = await conn.fetch("""
        SELECT status, count(*) as c FROM submissions 
        WHERE guild_id = $1 AND created_at >= $2 AND created_at < $3
        GROUP BY status
    """, guild_id, start_date, end_date)
    
    counts = { 'accepted': 0, 'rejected': 0, 'pending': 0, 'withdrawn': 0 }
    for r in rows:
        counts[r['status']] = r['c']
        
    total = sum(counts.values())
    acceptance_rate = (counts['accepted'] / total * 100) if total > 0 else 0
    
    platforms = await conn.fetch("""
        SELECT platform, count(*) as c FROM submissions
        WHERE guild_id = $1 AND created_at >= $2 AND created_at < $3
        GROUP BY platform
    """, guild_id, start_date, end_date)

    top_clippers = await conn.fetch("""
        SELECT user_id, user_name, count(*) as c FROM submissions
        WHERE guild_id = $1 AND status = 'accepted' AND created_at >= $2 AND created_at < $3
        GROUP BY user_id, user_name
        ORDER BY c DESC LIMIT 5
    """, guild_id, start_date, end_date)

    views_stats = await conn.fetchrow("""
        SELECT sum(current_views) as total_views FROM submissions
        WHERE guild_id = $1 AND status = 'accepted' AND created_at >= $2 AND created_at < $3
    """, guild_id, start_date, end_date)
    
    top_clips = await conn.fetch("""
        SELECT url, current_views FROM submissions
        WHERE guild_id = $1 AND status = 'accepted' AND created_at >= $2 AND created_at < $3
        ORDER BY current_views DESC NULLS LAST LIMIT 3
    """, guild_id, start_date, end_date)

    return {
        "total": total,
        "counts": counts,
        "acceptance_rate": acceptance_rate,
        "platforms": {r['platform']: r['c'] for r in platforms},
        "top_clippers": top_clippers,
        "total_views": views_stats['total_views'] or 0,
        "top_clips_by_views": top_clips
    }

async def get_weekly_stats_comparison(guild_id: int, current_start: datetime, current_end: datetime):
    prev_start = current_start - timedelta(days=7)
    async with db.pool.acquire() as conn:
        current = await get_period_stats(conn, guild_id, current_start, current_end)
        prev = await get_period_stats(conn, guild_id, prev_start, current_start)
    return current, prev
