import discord
from discord.ext import commands, tasks
from bot.db import db
from bot.services.stats import get_weekly_stats_comparison
from bot.services.export import generate_csv
from datetime import datetime, timedelta, timezone
import logging

log = logging.getLogger(__name__)

class JobsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.stale_reminders.start()
        self.weekly_stats.start()
        self.daily_backup.start()
        self.keep_alive.start()

    async def cog_unload(self):
        self.stale_reminders.cancel()
        self.weekly_stats.cancel()
        self.daily_backup.cancel()
        self.keep_alive.cancel()

    @tasks.loop(hours=1.0)
    async def stale_reminders(self):
        """Finds pending submissions older than 24h where reminded_at is NULL or older than 24h."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        
        async with db.pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT s.guild_id, array_agg(s.id) as sub_ids, count(*) as count
                FROM submissions s
                JOIN guild_settings gs ON s.guild_id = gs.guild_id
                WHERE s.status = 'pending' 
                  AND s.created_at < $1 
                  AND (s.reminded_at IS NULL OR s.reminded_at < $1)
                  AND (gs.budget_finished = false OR gs.budget_finished IS NULL)
                  AND (gs.submissions_enabled = true OR gs.submissions_enabled IS NULL)
                GROUP BY s.guild_id
            """, cutoff)

            for row in rows:
                guild_id = row['guild_id']
                count = row['count']
                sub_ids = row['sub_ids']
                
                settings = await conn.fetchrow("SELECT admin_channel_id, admin_role_id FROM guild_settings WHERE guild_id = $1", guild_id)
                if not settings or not settings['admin_channel_id']:
                    continue
                    
                guild = self.bot.get_guild(guild_id)
                if not guild:
                    continue
                    
                ch = guild.get_channel(settings['admin_channel_id'])
                if not ch:
                    continue
                
                role_ping = f"<@&{settings['admin_role_id']}>" if settings['admin_role_id'] else "Admins"
                try:
                    await ch.send(f"⏰ **Reminder:** {role_ping}, there are {count} pending clip(s) waiting for review for over 24 hours.")
                    await conn.execute("UPDATE submissions SET reminded_at = now() WHERE id = ANY($1)", sub_ids)
                except Exception as e:
                    log.error(f"Failed to send reminder for guild {guild_id}: {e}")

    @stale_reminders.before_loop
    async def before_stale_reminders(self):
        await self.bot.wait_until_ready()

    @tasks.loop(minutes=30)
    async def weekly_stats(self):
        """Every Sunday at 12:00 UTC post weekly stats."""
        now = datetime.now(timezone.utc)
        if now.weekday() == 6 and now.hour >= 12:
            week_start_date = (now - timedelta(days=6)).date() # Last Monday
            
            async with db.pool.acquire() as conn:
                guilds = await conn.fetch("SELECT guild_id, stats_channel_id, last_stats_week FROM guild_settings WHERE stats_channel_id IS NOT NULL")
                for g in guilds:
                    if g['last_stats_week'] == week_start_date:
                        continue 
                        
                    guild_id = g['guild_id']
                    guild = self.bot.get_guild(guild_id)
                    if not guild: continue
                    ch = guild.get_channel(g['stats_channel_id'])
                    if ch:
                        try:
                            current_start = datetime.combine(week_start_date, datetime.min.time(), tzinfo=timezone.utc)
                            current_end = current_start + timedelta(days=7)
                            curr, prev = await get_weekly_stats_comparison(guild_id, current_start, current_end)
                            
                            embed = discord.Embed(title="📊 Weekly Clip Stats", color=discord.Color.purple())
                            
                            def diff_str(c, p):
                                d = c - p
                                return f"(+{d:,})" if d > 0 else f"({d:,})" if d < 0 else "(=)"
                                
                            embed.add_field(name="Total Submissions", value=f"{curr['total']} {diff_str(curr['total'], prev['total'])}", inline=True)
                            embed.add_field(name="Accepted", value=f"{curr['counts']['accepted']} {diff_str(curr['counts']['accepted'], prev['counts']['accepted'])}", inline=True)
                            embed.add_field(name="Acceptance Rate", value=f"{curr['acceptance_rate']:.1f}%", inline=True)
                            
                            embed.add_field(name="Total Views", value=f"{curr['total_views']:,} {diff_str(curr['total_views'], prev['total_views'])}", inline=False)
                            
                            platforms_str = "\n".join([f"**{p.title()}**: {c}" for p, c in curr['platforms'].items()]) or "None"
                            embed.add_field(name="By Platform", value=platforms_str, inline=False)
                            
                            top_str = "\n".join([f"{i+1}. {r['user_name']} ({r['c']} accepted)" for i, r in enumerate(curr['top_clippers'])]) or "No accepted clips yet."
                            embed.add_field(name="Top Clippers", value=top_str, inline=False)
                            
                            top_clips_str = "\n".join([f"{i+1}. {r['url']} ({r['current_views'] or 0:,} views)" for i, r in enumerate(curr['top_clips_by_views'])]) or "No clips with views yet."
                            embed.add_field(name="Top 3 Clips by Views", value=top_clips_str, inline=False)
                            
                            await ch.send(embed=embed)
                            await conn.execute("UPDATE guild_settings SET last_stats_week = $1 WHERE guild_id = $2", week_start_date, guild_id)
                        except Exception as e:
                            log.error(f"Failed to post weekly stats for guild {guild_id}: {e}")

    @weekly_stats.before_loop
    async def before_weekly_stats(self):
        await self.bot.wait_until_ready()

    @tasks.loop(hours=24)
    async def daily_backup(self):
        """Post a CSV export of the server's submissions to backup_channel."""
        async with db.pool.acquire() as conn:
            guilds = await conn.fetch("SELECT guild_id, backup_channel_id FROM guild_settings WHERE backup_channel_id IS NOT NULL")
            for g in guilds:
                guild = self.bot.get_guild(g['guild_id'])
                if not guild: continue
                ch = guild.get_channel(g['backup_channel_id'])
                if not ch: continue
                
                try:
                    rows = await conn.fetch("SELECT * FROM submissions WHERE guild_id = $1 ORDER BY created_at DESC", g['guild_id'])
                    if rows:
                        file_data = generate_csv(rows)
                        filename = f"backup_{g['guild_id']}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
                        await ch.send(content="Daily backup:", file=discord.File(fp=file_data, filename=filename))
                except Exception as e:
                    log.error(f"Daily backup failed for guild {g['guild_id']}: {e}")

    @daily_backup.before_loop
    async def before_daily_backup(self):
        await self.bot.wait_until_ready()

    @tasks.loop(minutes=30)
    async def keep_alive(self):
        """Run a trivial query so the free Supabase project is never paused."""
        try:
            async with db.pool.acquire() as conn:
                await conn.execute("SELECT 1")
        except Exception as e:
            log.error(f"Keep-alive query failed: {e}")

    @keep_alive.before_loop
    async def before_keep_alive(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(JobsCog(bot))
