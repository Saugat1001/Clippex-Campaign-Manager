import logging
from typing import Optional

import discord
from bot.db import db

log = logging.getLogger(__name__)


async def fetch_qualifying_view_totals(
    conn,
    guild_id: int,
    season: int,
    min_clip_views: int = 0,
    min_total_views: int = 0,
) -> dict:
    """Compute raw, per-clip qualifying, and per-clipper-total qualifying views for a guild season."""
    row = await conn.fetchrow(
        """
        WITH per_clipper AS (
            SELECT
                user_id,
                COALESCE(SUM(current_views), 0) AS raw_user_views,
                COALESCE(SUM(CASE WHEN $3 <= 0 OR current_views >= $3 THEN current_views ELSE 0 END), 0) AS clip_eligible_views
            FROM submissions
            WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
            GROUP BY user_id
        )
        SELECT
            COALESCE(SUM(raw_user_views), 0) AS raw_views,
            COALESCE(SUM(clip_eligible_views), 0) AS clip_qualifying_views,
            COALESCE(SUM(CASE WHEN clip_eligible_views > 0 AND ($4 <= 0 OR clip_eligible_views >= $4) THEN clip_eligible_views ELSE 0 END), 0) AS qualifying_views,
            COUNT(*) FILTER (WHERE clip_eligible_views > 0 AND ($4 <= 0 OR clip_eligible_views >= $4)) AS qualifying_clippers,
            COUNT(*) FILTER (WHERE clip_eligible_views > 0 AND $4 > 0 AND clip_eligible_views < $4) AS below_total_clippers,
            COALESCE(SUM(CASE WHEN clip_eligible_views > 0 AND $4 > 0 AND clip_eligible_views < $4 THEN clip_eligible_views ELSE 0 END), 0) AS below_total_views
        FROM per_clipper
        """,
        guild_id,
        season,
        int(min_clip_views or 0),
        int(min_total_views or 0),
    )

    return {
        "raw_views": int(row["raw_views"] or 0) if row else 0,
        "clip_qualifying_views": int(row["clip_qualifying_views"] or 0) if row else 0,
        "qualifying_views": int(row["qualifying_views"] or 0) if row else 0,
        "qualifying_clippers": int(row["qualifying_clippers"] or 0) if row else 0,
        "below_total_clippers": int(row["below_total_clippers"] or 0) if row else 0,
        "below_total_views": int(row["below_total_views"] or 0) if row else 0,
    }


def calculate_spent_budget(qualifying_views: int, cpm: float, limit: float) -> tuple[float, float]:
    """Return (actual_spent, capped_display_spent)."""
    actual_spent = (float(qualifying_views) / 1000.0) * float(cpm)
    display_spent = actual_spent if actual_spent < float(limit) else float(limit)
    return actual_spent, display_spent


async def _update_guild_budget_with_conn(
    bot,
    guild: discord.Guild,
    conn,
    announce_finish: bool = False,
) -> dict:
    gs = await conn.fetchrow(
        """
        SELECT
            budget_limit, budget_cpm, budget_currency, budget_channel_id,
            budget_finished, clipper_role_id, milestone_channel_id,
            current_season, min_views_threshold, min_total_views_threshold
        FROM guild_settings
        WHERE guild_id = $1
        """,
        guild.id,
    )

    if not gs:
        return {"configured": False}

    season = gs["current_season"] or 1
    min_clip = int(gs.get("min_views_threshold") or 0)
    min_total = int(gs.get("min_total_views_threshold") or 0)

    totals = await fetch_qualifying_view_totals(conn, guild.id, season, min_clip, min_total)

    has_budget = bool(gs["budget_limit"] and gs["budget_cpm"])
    if not has_budget:
        return {
            "configured": False,
            "season": season,
            "min_clip_views": min_clip,
            "min_total_views": min_total,
            **totals,
        }

    limit = float(gs["budget_limit"])
    cpm = float(gs["budget_cpm"])
    curr = gs["budget_currency"] or "$"
    channel_id = gs["budget_channel_id"]
    finished = bool(gs.get("budget_finished", False))

    actual_spent, display_spent = calculate_spent_budget(totals["qualifying_views"], cpm, limit)
    budget_unfrozen = False
    budget_just_finished = False

    if actual_spent < limit and finished:
        await conn.execute("UPDATE guild_settings SET budget_finished = false WHERE guild_id = $1", guild.id)
        finished = False
        budget_unfrozen = True

    new_name = f"💰 Budget ({curr}) : {display_spent:,.0f} / {limit:,.0f}"
    channel_found = False
    channel_updated = False
    channel_error: Optional[str] = None

    if channel_id:
        channel = guild.get_channel(channel_id)
        if not channel and bot:
            try:
                channel = await bot.fetch_channel(channel_id)
            except Exception:
                channel = None

        if channel:
            channel_found = True
            if getattr(channel, "name", None) != new_name:
                try:
                    await channel.edit(name=new_name)
                    channel_updated = True
                except Exception as e:
                    channel_error = str(e)
                    log.warning(f"Failed to update budget channel in {guild.name}: {e}")

    announcement_sent = False
    announcement_error: Optional[str] = None
    if announce_finish and actual_spent >= limit and not finished and gs.get("milestone_channel_id"):
        m_channel = guild.get_channel(gs["milestone_channel_id"])
        if not m_channel and bot:
            try:
                m_channel = await bot.fetch_channel(gs["milestone_channel_id"])
            except Exception:
                m_channel = None
        if m_channel:
            clipper_role = gs.get("clipper_role_id")
            role_mention = f"<@&{clipper_role}>" if clipper_role else "@everyone"
            try:
                await m_channel.send(
                    f"🚨 **Attention {role_mention}!** 🚨\n\n"
                    f"The Total Budget for this Campaign ({curr}{limit:,.0f}) has been completely used up! "
                    f"Thank you everyone for your amazing clips! 🎉"
                )
                await conn.execute("UPDATE guild_settings SET budget_finished = true WHERE guild_id = $1", guild.id)
                announcement_sent = True
                budget_just_finished = True
            except Exception as e:
                announcement_error = str(e)

    return {
        "configured": True,
        "has_channel": bool(channel_id),
        "channel_found": channel_found,
        "channel_updated": channel_updated,
        "channel_name": new_name,
        "channel_error": channel_error,
        "season": season,
        "min_clip_views": min_clip,
        "min_total_views": min_total,
        "limit": limit,
        "cpm": cpm,
        "curr": curr,
        "spent": actual_spent,
        "display_spent": display_spent,
        "budget_unfrozen": budget_unfrozen,
        "budget_just_finished": budget_just_finished,
        "announcement_sent": announcement_sent,
        "announcement_error": announcement_error,
        **totals,
    }


async def sync_guild_budget_channel(
    bot,
    guild: discord.Guild,
    conn=None,
    announce_finish: bool = False,
) -> dict:
    """Recalculate active-season budget from both view thresholds and sync the budget voice channel."""
    if not guild:
        return {"configured": False}

    if conn is not None:
        return await _update_guild_budget_with_conn(bot, guild, conn, announce_finish=announce_finish)

    async with db.pool.acquire() as acquired_conn:
        return await _update_guild_budget_with_conn(bot, guild, acquired_conn, announce_finish=announce_finish)
