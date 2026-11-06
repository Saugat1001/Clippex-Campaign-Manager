import os
import asyncio
import logging
from datetime import datetime, timezone, timedelta
import discord
from discord.ext import tasks, commands
from bot.db import db
from bot.services.views import get_fetcher, ViewUnavailable, ViewNotFound
from bot.services.views.queries import build_refresh_query
import httpx

log = logging.getLogger(__name__)

class ViewsJobCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.refresh_hours = int(os.getenv("VIEW_REFRESH_HOURS", "3"))
        self.max_age_days = int(os.getenv("VIEW_REFRESH_MAX_AGE_DAYS", "0"))
        self.refresh_views_task.start()

    def cog_unload(self):
        self.refresh_views_task.cancel()

    @tasks.loop(minutes=10)
    async def refresh_views_task(self):
        try:
            await self._process_batch()
        except Exception as e:
            log.exception(f"Error in refresh_views_task: {e}")

    @refresh_views_task.before_loop
    async def before_refresh(self):
        await self.bot.wait_until_ready()

    async def _process_batch(self):
        async with db.pool.acquire() as conn:
            query = build_refresh_query(self.refresh_hours, self.max_age_days)
            rows = await conn.fetch(query)
            if not rows:
                return
                
            log.info(f"Refreshing views for {len(rows)} clips")
            
            yt_rows = [r for r in rows if r['platform'] == 'youtube']
            other_rows = [r for r in rows if r['platform'] != 'youtube']
            
            if yt_rows:
                await self._process_youtube_batch(conn, yt_rows)
                
            for row in other_rows:
                await self._process_single(conn, row)
                await asyncio.sleep(2.0)
                
    async def _process_single(self, conn, row):
        sub_id = row['id']
        url = row['url']
        platform = row['platform']
        fail_count = row['views_fail_count']
        
        try:
            fetcher = get_fetcher(platform)
            res = await fetcher.fetch(url, previous_views=row['current_views'])
            
            await conn.execute("""
                UPDATE submissions
                SET current_views = $1, views_updated_at = now(), views_status = 'ok', views_fail_count = 0
                WHERE id = $2
            """, res.views, sub_id)
            
            if row['status'] == 'pending' and row['admin_message_id']:
                settings = await conn.fetchrow("SELECT admin_channel_id FROM guild_settings WHERE guild_id = $1", row['guild_id'])
                if settings and settings['admin_channel_id']:
                    ch = self.bot.get_channel(settings['admin_channel_id'])
                    if ch:
                        try:
                            msg = await ch.fetch_message(row['admin_message_id'])
                            embed = msg.embeds[0]
                            for idx, field in enumerate(embed.fields):
                                if field.name in ("Views", "Views at submit"):
                                    embed.set_field_at(idx, name="Views at submit", value=f"{res.views:,}", inline=True)
                                    break
                            await msg.edit(embed=embed)
                        except Exception:
                            pass
            elif row['status'] == 'accepted':
                from bot.services.views.updater import check_and_announce_milestones
                await check_and_announce_milestones(self.bot, conn, row, res.views)
            
        except ViewUnavailable as e:
            log.warning(f"ViewUnavailable for {url}: {e}")
            new_fail_count = fail_count + 1
            new_status = 'unavailable' if new_fail_count >= 8 else 'failed'
            
            await conn.execute("""
                UPDATE submissions
                SET views_updated_at = now(), views_status = $1, views_fail_count = $2
                WHERE id = $3
            """, new_status, new_fail_count, sub_id)
            
        except ViewNotFound as e:
            log.warning(f"ViewNotFound for {url}: {e}")
            if row['views_status'] != 'unavailable':
                await self._notify_admin(conn, row, "appears deleted or private.")
                
            await conn.execute("""
                UPDATE submissions
                SET views_updated_at = now(), views_status = 'unavailable'
                WHERE id = $1
            """, sub_id)
            
        except Exception as e:
            log.exception(f"Unexpected error refreshing views for {url}")
            await conn.execute("""
                UPDATE submissions
                SET views_updated_at = now(), views_status = 'failed', views_fail_count = views_fail_count + 1
                WHERE id = $1
            """, sub_id)
            
    async def _process_youtube_batch(self, conn, rows):
        try:
            fetcher = get_fetcher("youtube")
            
            video_ids = []
            id_to_row = {}
            for r in rows:
                try:
                    vid = fetcher._extract_id(r['url'])
                    video_ids.append(vid)
                    id_to_row[vid] = r
                except Exception as e:
                    log.warning(f"Failed to extract YouTube ID for {r['url']}: {e}")
                    await conn.execute("""
                        UPDATE submissions SET views_updated_at = now(), views_status = 'failed', views_fail_count = views_fail_count + 1
                        WHERE id = $1
                    """, r['id'])

            if not video_ids:
                return

            if not fetcher.api_key:
                raise ViewUnavailable("YOUTUBE_API_KEY is not configured")

            ids_str = ",".join(video_ids)
            resp = await fetcher.client.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "statistics", "id": ids_str, "key": fetcher.api_key}
            )
            resp.raise_for_status()
            data = resp.json()
            
            found_ids = set()
            for item in data.get("items", []):
                vid = item.get("id")
                found_ids.add(vid)
                if vid not in id_to_row:
                    continue
                row = id_to_row[vid]
                
                stats = item.get("statistics", {})
                views = stats.get("viewCount")
                if views is None:
                    views = 0
                else:
                    views = int(views)
                    
                await conn.execute("""
                    UPDATE submissions
                    SET current_views = $1, views_updated_at = now(), views_status = 'ok', views_fail_count = 0
                    WHERE id = $2
                """, views, row['id'])
                
                if row['status'] == 'pending' and row['admin_message_id']:
                    settings = await conn.fetchrow("SELECT admin_channel_id FROM guild_settings WHERE guild_id = $1", row['guild_id'])
                    if settings and settings['admin_channel_id']:
                        ch = self.bot.get_channel(settings['admin_channel_id'])
                        if ch:
                            try:
                                msg = await ch.fetch_message(row['admin_message_id'])
                                embed = msg.embeds[0]
                                for idx, field in enumerate(embed.fields):
                                    if field.name in ("Views", "Views at submit"):
                                        embed.set_field_at(idx, name="Views at submit", value=f"{views:,}", inline=True)
                                        break
                                await msg.edit(embed=embed)
                            except Exception:
                                pass
                elif row['status'] == 'accepted':
                    from bot.services.views.updater import check_and_announce_milestones
                    await check_and_announce_milestones(self.bot, conn, row, views)
                
            for vid in video_ids:
                if vid not in found_ids:
                    row = id_to_row[vid]
                    if row['views_status'] != 'unavailable':
                        await self._notify_admin(conn, row, "appears deleted or private on YouTube.")
                    
                    await conn.execute("""
                        UPDATE submissions
                        SET views_updated_at = now(), views_status = 'unavailable'
                        WHERE id = $1
                    """, row['id'])
                    
        except Exception as e:
            log.exception(f"Error processing YouTube batch: {e}")
            for r in rows:
                await conn.execute("""
                    UPDATE submissions
                    SET views_updated_at = now(), views_status = 'failed', views_fail_count = views_fail_count + 1
                    WHERE id = $1
                """, r['id'])

    async def _notify_admin(self, conn, row, reason: str):
        settings = await conn.fetchrow("SELECT admin_channel_id FROM guild_settings WHERE guild_id = $1", row['guild_id'])
        if settings and settings['admin_channel_id']:
            channel = self.bot.get_channel(settings['admin_channel_id'])
            if channel:
                embed = discord.Embed(
                    title="Clip Unavailable",
                    description=f"The clip {row['url']} (Submission #{row['id']}) {reason}",
                    color=discord.Color.orange()
                )
                try:
                    await channel.send(embed=embed)
                except Exception:
                    pass

async def setup(bot):
    await bot.add_cog(ViewsJobCog(bot))
