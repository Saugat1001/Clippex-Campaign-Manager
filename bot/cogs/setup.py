import discord
from discord import app_commands
from discord.ext import commands
from bot.db import db

class SetupCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="setup", description="Configure Clippex Campaign Manager for this server.")
    @app_commands.default_permissions(manage_guild=True)
    async def setup_cmd(self, interaction: discord.Interaction, 
                    admin_channel: discord.TextChannel,
                    stats_channel: discord.TextChannel,
                    clipper_role: discord.Role,
                    milestone_channel: discord.TextChannel = None,
                    backup_channel: discord.TextChannel = None,
                    admin_role: discord.Role = None,
                    submit_channel: discord.TextChannel = None,
                    campaign_name: str = None):
        
        # Check permissions for bot in channels
        missing = []
        for ch in [admin_channel, stats_channel, milestone_channel, backup_channel, submit_channel]:
            if ch:
                perms = ch.permissions_for(interaction.guild.me)
                if not perms.view_channel or not perms.send_messages or not perms.embed_links:
                    missing.append(ch.mention)
        
        if missing:
            await interaction.response.send_message(
                f"I am missing permissions (View Channel, Send Messages, Embed Links) in: {', '.join(missing)}",
                ephemeral=True
            )
            return

        final_campaign_name = campaign_name.strip() if campaign_name else interaction.guild.name
        guild_icon = str(interaction.guild.icon.url) if interaction.guild.icon else None

        async with db.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO guild_settings (
                    guild_id, 
                    guild_name, 
                    guild_icon, 
                    admin_channel_id, 
                    stats_channel_id, 
                    backup_channel_id, 
                    clipper_role_id, 
                    admin_role_id, 
                    milestone_channel_id, 
                    submit_channel_id
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                ON CONFLICT (guild_id) DO UPDATE SET
                    guild_name = EXCLUDED.guild_name,
                    guild_icon = EXCLUDED.guild_icon,
                    admin_channel_id = EXCLUDED.admin_channel_id,
                    stats_channel_id = EXCLUDED.stats_channel_id,
                    backup_channel_id = EXCLUDED.backup_channel_id,
                    clipper_role_id = EXCLUDED.clipper_role_id,
                    admin_role_id = EXCLUDED.admin_role_id,
                    milestone_channel_id = EXCLUDED.milestone_channel_id,
                    submit_channel_id = EXCLUDED.submit_channel_id,
                    updated_at = now()
            """, interaction.guild_id, final_campaign_name, guild_icon,
                 admin_channel.id, stats_channel.id, 
                 backup_channel.id if backup_channel else None, 
                 clipper_role.id, 
                 admin_role.id if admin_role else None,
                 milestone_channel.id if milestone_channel else None,
                 submit_channel.id if submit_channel else None)
            
        await interaction.response.send_message(f"✅ Campaign **{final_campaign_name}** setup complete and synced to web dashboard!", ephemeral=True)

async def setup(bot):
    await bot.add_cog(SetupCog(bot))
