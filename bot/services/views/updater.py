import asyncio
import logging
import discord
from bot.db import db
from .base import ViewUnavailable, ViewNotFound
from . import get_fetcher

log = logging.getLogger(__name__)

async def fetch_views_background(sub_id: int, url: str, platform: str, msg: discord.Message):
    """Fired on submit."""
    try:
        fetcher = get_fetcher(platform)
        res = await asyncio.wait_for(fetcher.fetch(url), timeout=15.0)
        views = res.views
        async with db.pool.acquire() as conn:
            await conn.execute("""
                UPDATE submissions 
                SET views_at_submit = $1, current_views = $1, 
                    views_updated_at = now(), views_status = 'ok', views_fail_count = 0
                WHERE id = $2
            """, views, sub_id)
            
        embed = msg.embeds[0]
        embed.insert_field_at(3, name="Views at submit", value=f"{views:,}", inline=True)
        await msg.edit(embed=embed)
    except (ViewUnavailable, ViewNotFound) as e:
        log.warning(f"Failed to fetch views for {url} on submit: {e}")
        async with db.pool.acquire() as conn:
            await conn.execute("""
                UPDATE submissions 
                SET views_status = 'failed'
                WHERE id = $1
            """, sub_id)
        embed = msg.embeds[0]
        embed.insert_field_at(3, name="Views", value="not available yet", inline=True)
        await msg.edit(embed=embed)
    except Exception as e:
        log.exception(f"Unexpected error fetching views for {url}")
        async with db.pool.acquire() as conn:
            await conn.execute("UPDATE submissions SET views_status = 'failed' WHERE id = $1", sub_id)
        embed = msg.embeds[0]
        embed.insert_field_at(3, name="Views", value="not available yet", inline=True)
        await msg.edit(embed=embed)

async def fetch_views_on_accept(sub_id: int, url: str, platform: str) -> str:
    """Fired on accept. Returns a formatted string for DM and embed."""
    try:
        fetcher = get_fetcher(platform)
        res = await asyncio.wait_for(fetcher.fetch(url), timeout=15.0)
        views = res.views
        async with db.pool.acquire() as conn:
            await conn.execute("""
                UPDATE submissions 
                SET views_at_accept = $1, current_views = $1,
                    views_updated_at = now(), views_status = 'ok', views_fail_count = 0
                WHERE id = $2
            """, views, sub_id)
        return f"{views:,}"
    except (ViewUnavailable, ViewNotFound, asyncio.TimeoutError) as e:
        log.warning(f"Failed to fetch views on accept for {url}: {e}")
        async with db.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT current_views FROM submissions WHERE id = $1", sub_id)
            await conn.execute("UPDATE submissions SET views_status = 'failed' WHERE id = $1", sub_id)
            if row and row['current_views'] is not None:
                return f"{row['current_views']:,} (last known)"
            return "N/A"
