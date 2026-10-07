import discord
from discord.ext import commands
from discord import app_commands
from bot.db import db

async def is_admin(interaction: discord.Interaction) -> bool:
    if interaction.user.guild_permissions.administrator:
        return True
    async with db.pool.acquire() as conn:
        admin_role_id = await conn.fetchval("SELECT admin_role_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
        if admin_role_id:
            role = interaction.guild.get_role(admin_role_id)
            if role and role in interaction.user.roles:
                return True
    return False

class HelpCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="help", description="Show all available commands")
    async def help_command(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        admin = await is_admin(interaction)

        embed = discord.Embed(
            title="📚 Clippex Campaign Manager - Commands",
            color=discord.Color.blue()
        )

        # Clipper Commands (Everyone can see these)
        clipper_cmds = (
            "**/submit** - Submit a new TikTok/YouTube/Reel clip for the campaign.\n"
            "**/mysubmissions** - View all your submitted clips and their statuses.\n"
            "**/leaderboard** - See the top clippers with the most views.\n"
            "**/help** - Show this help menu."
        )
        embed.add_field(name="🎥 Clipper Commands", value=clipper_cmds, inline=False)

        # Admin Commands (Only Admins can see these)
        if admin:
            admin_cmds = (
                "**/setup** - Initial server setup for roles and channels.\n"
                "**/dashboard** - Get a link to the Web Dashboard to review all submissions.\n"
                "**/review** - Generate an interactive list of pending submissions to review here.\n"
                "**/force_refresh** - Force the bot to immediately check all clips for new views.\n"
                "**/export** - Export all clips to an Excel spreadsheet.\n"
                "**/send** - Post an announcement message as the bot.\n"
                "**/hype** - Anonymously hype up the clippers in the milestone channel.\n"
                "**/talk** - Make the bot join your VC and speak using realistic AI voice.\n"
                "**/leave_voice** - Force the bot to disconnect from voice channel.\n"
                "**/impersonate** - Secretly send a message stealing someone's identity.\n"
                "**/stalk** - Join VC and creepily announce what a user is currently playing/doing.\n"
                "**/update_budget** - Manually force the budget voice channel to update its name.\n"
                "**/stop_budget** - Manually freeze the campaign budget and stop scraping views."
            )
            embed.add_field(name="🛡️ Admin Commands", value=admin_cmds, inline=False)

        embed.set_footer(text="Clippex Campaign Manager")
        await interaction.followup.send(embed=embed)

async def setup(bot):
    await bot.add_cog(HelpCog(bot))
