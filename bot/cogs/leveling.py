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

class LevelingCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="profile", description="View a clipper's profile, level, and stats!")
    @app_commands.describe(user="The clipper whose profile you want to view")
    async def profile(self, interaction: discord.Interaction, user: discord.Member = None):
        target = user or interaction.user
        await interaction.response.defer()

        # Fetch stats
        async with db.pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT 
                    SUM(current_views) as total_views,
                    COUNT(*) as total_clips
                FROM submissions
                WHERE guild_id = $1 AND user_id = $2 AND status = 'accepted'
            """, interaction.guild_id, target.id)

        views = row['total_views'] or 0
        clips = row['total_clips'] or 0
        
        current_level = get_level(views)
        current_level_views = get_xp_for_level(current_level)
        next_level_views = get_xp_for_level(current_level + 1)
        
        # Calculate percentage for progress bar
        views_into_level = views - current_level_views
        views_needed = next_level_views - current_level_views
        percentage = (views_into_level / views_needed) * 100 if views_needed > 0 else 0

        embed = discord.Embed(
            title=f"📈 {target.display_name}'s Clipper Profile",
            color=discord.Color.blurple()
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Level", value=f"**{current_level}**", inline=True)
        embed.add_field(name="Total Views", value=f"{views:,}", inline=True)
        embed.add_field(name="Total Clips", value=f"{clips}", inline=True)
        
        # Text progress bar
        filled = int((percentage / 100) * 15)
        empty = 15 - filled
        progress_bar = f"[{'█' * filled}{'░' * empty}] {percentage:.1f}%"
        
        embed.add_field(name=f"Progress to Level {current_level + 1}", value=f"{progress_bar}\n({views_into_level:,} / {views_needed:,} views)", inline=False)
        await interaction.followup.send(embed=embed)

async def setup(bot):
    await bot.add_cog(LevelingCog(bot))
