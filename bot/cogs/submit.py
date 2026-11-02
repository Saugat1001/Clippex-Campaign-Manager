import discord
from discord import app_commands
from discord.ext import commands
from bot.db import db
from bot.config import SUPER_ADMIN_IDS
from bot.services.urls import normalize_url
from bot.views.review_view import ReviewView
import asyncpg
import logging

log = logging.getLogger(__name__)

async def get_guild_settings(guild_id: int):
    async with db.pool.acquire() as conn:
        return await conn.fetchrow("SELECT * FROM guild_settings WHERE guild_id = $1", guild_id)

async def check_clipper(interaction: discord.Interaction) -> bool:
    settings = await get_guild_settings(interaction.guild_id)
    if not settings:
        msg = "This server is not set up yet. Ask an admin to run `/setup`."
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return False
    
    # 1. Super admins and server administrators always have permission
    if interaction.user.id in SUPER_ADMIN_IDS:
        return True
    if getattr(getattr(interaction.user, 'guild_permissions', None), 'administrator', False):
        return True
    
    if not settings.get('submissions_enabled', True):
        msg = "🔒 Submissions are currently **disabled** for this server."
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return False
    
    user_roles = getattr(interaction.user, 'roles', [])
    user_role_ids = {r.id for r in user_roles}
    user_role_names = {r.name.lower().strip() for r in user_roles}
    
    clipper_role_id = settings.get('clipper_role_id')
    configured_role = interaction.guild.get_role(clipper_role_id) if (clipper_role_id and interaction.guild) else None
    
    # Direct role ID match
    is_clipper = bool(clipper_role_id and clipper_role_id in user_role_ids)

    # If the configured role was deleted or recreated in Discord, check by role name
    if not is_clipper and configured_role:
        if configured_role.name.lower().strip() in user_role_names:
            is_clipper = True

    # Fallback: Check if user has any role named 'clipper', 'clippers', or a leveling rank role
    if not is_clipper:
        rank_names = {"grandmaster", "diamond clipper", "platinum clipper", "gold clipper", "silver clipper", "bronze clipper"}
        if "clipper" in user_role_names or "clippers" in user_role_names or bool(user_role_names & rank_names):
            is_clipper = True

    # If still not found and configured role is deleted/missing in guild, try to self-heal
    if not is_clipper and not configured_role and interaction.guild:
        found_role = discord.utils.find(lambda r: r.name.lower().strip() in ["clipper", "clippers"], interaction.guild.roles)
        if found_role:
            configured_role = found_role
            if found_role.id in user_role_ids:
                is_clipper = True
            # Update database with the valid role ID
            try:
                async with db.pool.acquire() as conn:
                    await conn.execute("UPDATE guild_settings SET clipper_role_id = $1 WHERE guild_id = $2", found_role.id, interaction.guild_id)
            except Exception as e:
                log.warning(f"Failed to auto-update clipper_role_id: {e}")

    if not is_clipper:
        role_mention = configured_role.mention if configured_role else (f"<@&{clipper_role_id}>" if clipper_role_id else "Clipper")
        msg = (
            f"❌ You do not have the required Clipper role ({role_mention}).\n"
            f"💡 *If an admin recently changed, deleted, or re-created the role, ask them to re-run `/setup`.*"
        )
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return False
        
    if settings.get('submit_channel_id') and interaction.channel_id != settings['submit_channel_id']:
        msg = f"❌ You can only submit clips in <#{settings['submit_channel_id']}>!"
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return False
        
    return True

async def process_submission(interaction: discord.Interaction, url: str, settings: dict) -> str:
    try:
        platform, norm_url = normalize_url(url)
    except ValueError as e:
        return f"❌ {url}: {e}"

    current_season = settings.get('current_season') or 1

    async with db.pool.acquire() as conn:
        try:
            row = await conn.fetchrow("""
                INSERT INTO submissions (guild_id, user_id, user_name, url, normalized_url, platform, season)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id
            """, interaction.guild_id, interaction.user.id, interaction.user.name, url, norm_url, platform, current_season)
            sub_id = row['id']
        except asyncpg.UniqueViolationError:
            existing = await conn.fetchrow("""
                SELECT user_id, status FROM submissions 
                WHERE guild_id = $1 AND normalized_url = $2 AND status IN ('pending', 'accepted')
            """, interaction.guild_id, norm_url)
            if existing:
                return f"❌ {url}: Already submitted (Status: {existing['status']}, User: <@{existing['user_id']}>)"
            return f"❌ {url}: Already submitted."
            
    admin_channel = interaction.guild.get_channel(settings['admin_channel_id'])
    if admin_channel:
        embed = discord.Embed(title="New Clip Submission", color=discord.Color.blurple())
        embed.add_field(name="Clipper", value=f"{interaction.user.display_name}\n({interaction.user.mention})", inline=True)
        embed.add_field(name="Platform", value=platform.title(), inline=True)
        embed.add_field(name="Submission ID", value=sub_id, inline=True)
        embed.add_field(name="Link", value=url, inline=False)
        embed.set_footer(text="Clippex Campaign Manager")
        
        view = ReviewView(sub_id)
        msg = await admin_channel.send(embed=embed, view=view)
        
        async with db.pool.acquire() as conn:
            await conn.execute("UPDATE submissions SET admin_message_id = $1 WHERE id = $2", msg.id, sub_id)
            
        import asyncio
        from bot.services.views.updater import fetch_views_background
        asyncio.create_task(fetch_views_background(sub_id, url, platform, msg))
            
    return f"✅ {url}: Sent for review (ID: {sub_id})."

class BulkSubmitModal(discord.ui.Modal, title="Bulk Submit Clips"):
    links = discord.ui.TextInput(
        label="Video Links (one per line, max 10)",
        style=discord.TextStyle.paragraph,
        placeholder="https://youtube.com/watch?v=...\nhttps://tiktok.com/...",
        max_length=2000
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        settings = await get_guild_settings(interaction.guild_id)
        
        lines = [line.strip() for line in self.links.value.split('\n') if line.strip()]
        if len(lines) > 10:
            await interaction.followup.send("Too many links! Maximum 10 per bulk submission.", ephemeral=True)
            return
            
        results = []
        for url in lines:
            res = await process_submission(interaction, url, settings)
            results.append(res)
            
        await interaction.followup.send("\n".join(results), ephemeral=True)

class SubmitCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
            
        settings = await get_guild_settings(message.guild.id)
        if not settings:
            return
            
        restricted_channels = []
        if settings.get('submit_channel_id'):
            restricted_channels.append(settings['submit_channel_id'])
        if settings.get('milestone_channel_id'):
            restricted_channels.append(settings['milestone_channel_id'])
        if settings.get('strict_channels'):
            restricted_channels.extend(settings['strict_channels'])
            
        if message.channel.id in restricted_channels:
            try:
                await message.delete()
            except discord.Forbidden:
                pass


    @app_commands.command(name="submit", description="Submit a video clip for review.")
    @app_commands.describe(link="The YouTube, TikTok, or Instagram video link")
    async def submit_cmd(self, interaction: discord.Interaction, link: str):
        await interaction.response.defer(ephemeral=True)
        if not await check_clipper(interaction):
            return
        
        settings = await get_guild_settings(interaction.guild_id)
        res = await process_submission(interaction, link, settings)
        await interaction.followup.send(res, ephemeral=True)

    @app_commands.command(name="bulksubmit", description="Submit up to 10 video clips at once.")
    @app_commands.checks.cooldown(5, 60.0, key=lambda i: (i.guild_id, i.user.id))
    async def bulksubmit_cmd(self, interaction: discord.Interaction):
        if not await check_clipper(interaction):
            return
        
        await interaction.response.send_modal(BulkSubmitModal())

async def setup(bot):
    await bot.add_cog(SubmitCog(bot))
