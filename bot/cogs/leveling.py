import discord
from discord import app_commands
from discord.ext import commands
from bot.db import db
import logging

log = logging.getLogger(__name__)

def get_level(views: int) -> int:
    """Calculate level based on total views. Formula: Level = floor((views / 1000) ^ 0.5) + 1"""
    if views <= 0:
        return 1
    return int((views / 1000) ** 0.5) + 1

def get_xp_for_level(level: int) -> int:
    """Calculate total views needed for a specific level"""
    return ((level - 1) ** 2) * 1000

from discord.ext import commands, tasks

RANK_ROLES = [
    {"name": "Grandmaster", "views": 5_000_000, "color": discord.Color.red()},
    {"name": "Diamond Clipper", "views": 1_000_000, "color": discord.Color.teal()},
    {"name": "Platinum Clipper", "views": 500_000, "color": discord.Color.light_grey()},
    {"name": "Gold Clipper", "views": 100_000, "color": discord.Color.gold()},
    {"name": "Silver Clipper", "views": 50_000, "color": discord.Color.dark_grey()},
    {"name": "Bronze Clipper", "views": 10_000, "color": discord.Color.orange()},
]

async def sync_member_rank_role(guild: discord.Guild, member: discord.Member, total_views: int):
    target_role_info = next((r for r in RANK_ROLES if total_views >= r["views"]), None)
            
    target_role = None
    if target_role_info:
        target_role = discord.utils.get(guild.roles, name=target_role_info["name"])
        if not target_role:
            try:
                target_role = await guild.create_role(
                    name=target_role_info["name"], 
                    color=target_role_info["color"],
                    hoist=True,
                    reason="Created missing rank role"
                )
            except discord.Forbidden:
                log.error(f"Missing permissions to create role {target_role_info['name']} in {guild.name}")
                return
                
    rank_role_names = [r["name"] for r in RANK_ROLES]
    roles_to_remove = [r for r in member.roles if r.name in rank_role_names and (not target_role or r.id != target_role.id)]
    has_target = target_role and target_role in member.roles
    
    try:
        if roles_to_remove:
            await member.remove_roles(*roles_to_remove, reason="Rank role update")
            log.info(f"Removed old rank roles from {member.display_name}")
        if target_role and not has_target:
            await member.add_roles(target_role, reason="Rank role update")
            log.info(f"🎉 Awarded {target_role.name} to {member.display_name}!")
            
            async with db.pool.acquire() as conn:
                settings = await conn.fetchrow("SELECT milestone_channel_id FROM guild_settings WHERE guild_id = $1", guild.id)
                
            if settings and settings['milestone_channel_id']:
                channel = guild.get_channel(settings['milestone_channel_id'])
                if channel:
                    embed = discord.Embed(
                        title="🎉 Rank Up!",
                        description=f"Congratulations {member.mention}! You've reached **{total_views:,}** views and earned the **{target_role.name}** rank! 📈",
                        color=target_role.color
                    )
                    try:
                        await channel.send(embed=embed)
                    except discord.Forbidden:
                        pass
    except discord.Forbidden:
        log.error(f"Missing permissions to assign rank roles in {guild.name}")

class LevelingCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.rank_sync_task.start()
        
    def cog_unload(self):
        self.rank_sync_task.cancel()

    @app_commands.command(name="profile", description="View a clipper's profile, level, and stats!")
    @app_commands.describe(user="The clipper whose profile you want to view")
    async def profile(self, interaction: discord.Interaction, user: discord.Member = None):
        target = user or interaction.user
        await interaction.response.defer()

        # Fetch stats
        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT current_season, min_views_threshold, min_total_views_threshold FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            season = gs['current_season'] if gs and gs['current_season'] else 1
            threshold = gs['min_views_threshold'] or 0 if gs else 0
            total_threshold = gs.get('min_total_views_threshold') or 0 if gs else 0

            season_row = await conn.fetchrow("""
                SELECT 
                    SUM(current_views) as season_views,
                    SUM(CASE WHEN $4 <= 0 OR current_views >= $4 THEN current_views ELSE 0 END) as qualifying_views,
                    COUNT(CASE WHEN $4 <= 0 OR current_views >= $4 THEN 1 END) as qualifying_clips,
                    COUNT(*) as season_clips
                FROM submissions
                WHERE guild_id = $1 AND user_id = $2 AND status = 'accepted' AND COALESCE(season, 1) = $3
            """, interaction.guild_id, target.id, season, threshold)

            all_time_row = await conn.fetchrow("""
                SELECT 
                    SUM(current_views) as all_time_views,
                    COUNT(*) as all_time_clips
                FROM submissions
                WHERE guild_id = $1 AND user_id = $2 AND status = 'accepted'
            """, interaction.guild_id, target.id)

        season_views = int(season_row['season_views'] or 0)
        qualifying_views = int(season_row['qualifying_views'] or 0)
        qualifying_clips = int(season_row['qualifying_clips'] or 0)
        season_clips = int(season_row['season_clips'] or 0)
        all_time_views = int(all_time_row['all_time_views'] or 0)
        all_time_clips = int(all_time_row['all_time_clips'] or 0)
        
        current_level = get_level(all_time_views)
        current_level_views = get_xp_for_level(current_level)
        next_level_views = get_xp_for_level(current_level + 1)
        
        # Calculate percentage for progress bar
        views_into_level = all_time_views - current_level_views
        views_needed = next_level_views - current_level_views
        percentage = (views_into_level / views_needed) * 100 if views_needed > 0 else 0

        embed = discord.Embed(
            title=f"📈 {target.display_name}'s Clipper Profile",
            color=discord.Color.blurple()
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Level", value=f"**{current_level}**", inline=True)
        if threshold > 0:
            embed.add_field(name=f"Season {season} Qualifying Views", value=f"**{qualifying_views:,}** ({qualifying_clips} clips ≥ {threshold:,})", inline=True)
            embed.add_field(name=f"Season {season} Total Views", value=f"{season_views:,} ({season_clips} clips)", inline=True)
        else:
            embed.add_field(name=f"Season {season} Views", value=f"**{season_views:,}** ({season_clips} clips)", inline=True)
            embed.add_field(name="All-Time Views", value=f"{all_time_views:,} ({all_time_clips} clips)", inline=True)

        if total_threshold > 0:
            q_check = qualifying_views >= total_threshold
            status_txt = "✅ Qualified for payout" if q_check else f"⏳ Need {total_threshold - qualifying_views:,} more qualifying views"
            embed.add_field(
                name=f"🏆 Campaign Minimum Total ({total_threshold:,} views)",
                value=f"**{qualifying_views:,} / {total_threshold:,}** — {status_txt}",
                inline=False,
            )
        
        # Text progress bar
        filled = int((percentage / 100) * 15)
        empty = 15 - filled
        progress_bar = f"[{'█' * filled}{'░' * empty}] {percentage:.1f}%"
        
        embed.add_field(name=f"Progress to Level {current_level + 1}", value=f"{progress_bar}\n({views_into_level:,} / {views_needed:,} views)", inline=False)
        await interaction.followup.send(embed=embed)
        
        # Also sync their role while they view their profile
        if isinstance(target, discord.Member):
            await sync_member_rank_role(interaction.guild, target, all_time_views)

    @tasks.loop(hours=1.0)
    async def rank_sync_task(self):
        """Periodically syncs rank roles for all clippers across all guilds."""
        async with db.pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT s.guild_id, s.user_id, SUM(s.current_views) as total_views,
                       COALESCE(gs.min_total_views_threshold, 0) as min_total_views_threshold
                FROM submissions s
                JOIN guild_settings gs ON s.guild_id = gs.guild_id
                WHERE s.status = 'accepted' 
                  AND COALESCE(s.season, 1) = COALESCE(gs.current_season, 1)
                  AND (gs.min_views_threshold IS NULL OR gs.min_views_threshold <= 0 OR s.current_views >= gs.min_views_threshold)
                GROUP BY s.guild_id, s.user_id, gs.min_total_views_threshold
            """)
            
            guild_settings = await conn.fetch("""
                SELECT guild_id, budget_limit, budget_cpm, budget_currency, budget_channel_id, budget_finished, clipper_role_id, milestone_channel_id
                FROM guild_settings
                WHERE budget_channel_id IS NOT NULL
            """)
            
        if rows:
            log.info(f"🔄 Background Task: Syncing rank roles for {len(rows)} clippers...")
            
        guild_totals = {}
            
        for row in rows:
            guild_id = row['guild_id']
            views = row['total_views'] or 0
            min_total = row['min_total_views_threshold'] or 0
            
            if guild_id not in guild_totals:
                guild_totals[guild_id] = 0
            if min_total <= 0 or views >= min_total:
                guild_totals[guild_id] += views
            
            guild = self.bot.get_guild(guild_id)
            if not guild:
                continue
                
            member = guild.get_member(row['user_id'])
            if not member:
                try:
                    member = await guild.fetch_member(row['user_id'])
                except discord.NotFound:
                    continue
                
            await sync_member_rank_role(guild, member, views)
            
        # Update budget channels
        for gs in guild_settings:
            guild_id = gs['guild_id']
            channel_id = gs['budget_channel_id']
            limit = gs['budget_limit']
            cpm = gs['budget_cpm']
            curr = gs['budget_currency'] or "$"
            finished = gs.get('budget_finished', False)
            clipper_role = gs.get('clipper_role_id')
            milestone_channel = gs.get('milestone_channel_id')
            
            if not limit or not cpm:
                continue
                
            guild = self.bot.get_guild(guild_id)
            if not guild:
                continue
                
            channel = guild.get_channel(channel_id)
            if not channel:
                try:
                    channel = await self.bot.fetch_channel(channel_id)
                except Exception:
                    channel = None
            if not channel:
                continue
                
            total_views = float(guild_totals.get(guild_id, 0))
            spent = (total_views / 1000.0) * float(cpm)
            
            # If spent is less than limit, unfreeze budget_finished so views resume scraping
            if spent < limit:
                if finished:
                    async with db.pool.acquire() as conn:
                        await conn.execute("UPDATE guild_settings SET budget_finished = false WHERE guild_id = $1", guild_id)
                    finished = False
            else:
                spent = limit
            
            new_name = f"💰 Budget ({curr}) : {spent:,.0f} / {limit:,.0f}"
            
            if channel.name != new_name:
                try:
                    await channel.edit(name=new_name)
                    log.info(f"Updated budget channel in {guild.name} to {new_name}")
                except Exception as e:
                    log.error(f"Cannot edit budget channel in {guild.name}: {e}")
                    
            if spent >= limit and not finished and milestone_channel:
                m_channel = guild.get_channel(milestone_channel)
                if not m_channel:
                    try:
                        m_channel = await self.bot.fetch_channel(milestone_channel)
                    except Exception:
                        m_channel = None
                if m_channel:
                    role_mention = f"<@&{clipper_role}>" if clipper_role else "@everyone"
                    try:
                        await m_channel.send(f"🚨 **Attention {role_mention}!** 🚨\n\nThe Total Budget for this Campaign ({curr}{limit:,.0f}) has been completely used up! Thank you everyone for your amazing clips! 🎉")
                        async with db.pool.acquire() as conn:
                            await conn.execute("UPDATE guild_settings SET budget_finished = true WHERE guild_id = $1", guild_id)
                            await conn.execute("""
                                UPDATE submissions
                                SET status = 'rejected',
                                    reject_reason = 'Season ended',
                                    updated_at = now()
                                WHERE guild_id = $1 AND status = 'pending'
                            """, guild_id)
                    except discord.Forbidden:
                        pass

    @rank_sync_task.before_loop
    async def before_rank_sync(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(LevelingCog(bot))
