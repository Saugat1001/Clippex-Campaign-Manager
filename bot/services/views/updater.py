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

async def fetch_views_on_accept(bot, sub_id: int, url: str, platform: str) -> str:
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
            
            row = await conn.fetchrow("SELECT * FROM submissions WHERE id = $1", sub_id)
            await check_and_announce_milestones(bot, conn, row, views)
            
        return f"{views:,}"
    except (ViewUnavailable, ViewNotFound, asyncio.TimeoutError) as e:
        log.warning(f"Failed to fetch views on accept for {url}: {e}")
        async with db.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT current_views FROM submissions WHERE id = $1", sub_id)
            await conn.execute("UPDATE submissions SET views_status = 'failed' WHERE id = $1", sub_id)
            if row and row['current_views'] is not None:
                return f"{row['current_views']:,} (last known)"
            return "N/A"

async def check_and_announce_milestones(bot, conn, row, new_views):
    MILESTONES = [10_000, 50_000, 100_000, 250_000, 500_000, 1_000_000, 5_000_000, 10_000_000, 50_000_000, 100_000_000]
    
    last_milestone = row.get('last_milestone', 0)
    if last_milestone is None:
        last_milestone = 0
        
    reached_milestone = 0
    for ms in MILESTONES:
        if new_views >= ms:
            reached_milestone = ms
            
    if reached_milestone > last_milestone:
        await conn.execute("UPDATE submissions SET last_milestone = $1 WHERE id = $2", reached_milestone, row['id'])
        
        settings = await conn.fetchrow("SELECT milestone_channel_id FROM guild_settings WHERE guild_id = $1", row['guild_id'])
        if settings and settings['milestone_channel_id']:
            channel = bot.get_channel(settings['milestone_channel_id'])
            if channel:
                platform_emoji = "📹"
                if row['platform'] == 'tiktok': platform_emoji = "🎵"
                elif row['platform'] == 'instagram': platform_emoji = "📸"
                elif row['platform'] == 'youtube': platform_emoji = "▶️"
                
                user_display = row.get('user_name') or f"<@{row['user_id']}>"
                
                embed = discord.Embed(
                    title="🎉 NEW MILESTONE REACHED! 🎉",
                    description=f"**{user_display}**'s {platform_emoji} {row['platform'].title()} clip just hit **{reached_milestone:,} views**!\n\n[Watch the clip here]({row['url']})",
                    color=discord.Color.brand_green()
                )
                try:
                    await channel.send(embed=embed)
                except Exception as e:
                    log.error(f"Failed to send milestone alert: {e}")
