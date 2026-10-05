import discord
from discord import app_commands
from discord.ext import commands
from bot.db import db
import logging
from io import BytesIO

try:
    from easy_pil import Editor, load_image_async, Font
except ImportError:
    Editor = None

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

        def get_fallback_embed():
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
            return embed

        # If easy-pil isn't installed, fallback to an embed
        if not Editor:
            await interaction.followup.send(embed=get_fallback_embed())
            return

        # Generate Custom Profile Image
        try:
            try:
                background = Editor(image_url="https://i.imgur.com/Qj04b4q.jpg") # A nice dark background
            except Exception:
                # Fallback if image fetch fails
                from PIL import Image
                img = Image.new("RGB", (900, 300), color="#1e1e2e")
                background = Editor(img)
                
            profile_image = await load_image_async(str(target.display_avatar.replace(format="png", size=256)))
            profile = Editor(profile_image).resize((200, 200)).circle_image()
            
            poppins = Font.poppins(size=40, variant="bold")
            poppins_small = Font.poppins(size=30, variant="regular")
            
            background.paste(profile, (50, 50))
            
            # Draw Name
            background.text((280, 70), target.display_name, font=poppins, color="white")
            background.text((280, 130), f"Views: {views:,}  |  Clips: {clips}", font=poppins_small, color="#a1a1aa")
            
            # Draw Level
            background.text((750, 70), f"Level {current_level}", font=poppins, color="#4ade80", align="center")
            
            # Progress Bar
            background.rectangle((280, 200), width=550, height=40, color="#27272a", radius=20)
            
            # Calculate bar width (min 20px so it's a circle if near 0)
            bar_width = max(20, int((percentage / 100) * 550))
            background.rectangle((280, 200), width=bar_width, height=40, color="#4ade80", radius=20)
            
            # Progress text
            background.text((555, 200), f"{views_into_level:,} / {views_needed:,}", font=Font.poppins(size=20), color="white", align="center")
            
            file = discord.File(fp=background.image_bytes, filename="profile.png")
            await interaction.followup.send(file=file)
            
        except Exception as e:
            log.error(f"Failed to generate profile image: {e}")
            await interaction.followup.send(embed=get_fallback_embed())

async def setup(bot):
    await bot.add_cog(LevelingCog(bot))
