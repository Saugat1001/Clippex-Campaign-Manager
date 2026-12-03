import discord
from discord.ext import commands
from discord import app_commands
from bot.db import db
from bot.config import SUPER_ADMIN_IDS

async def is_admin(interaction: discord.Interaction) -> bool:
    if interaction.user.id in SUPER_ADMIN_IDS:
        return True
    if interaction.user.guild_permissions.administrator or interaction.user.guild_permissions.manage_guild:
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
            "**/submit** - Submit a video clip for review.\n"
            "**/bulksubmit** - Submit up to 10 video clips at once.\n"
            "**/mysubmissions** - View and manage your submissions.\n"
            "**/myearnings** - Check your campaign earnings & views progress.\n"
            "**/payment add** - Add a payment method (Bank, eSewa, etc.).\n"
            "**/payment manage** - View, delete, or set default payment methods.\n"
            "**/profile** - View your profile, level, and stats!\n"
            "**/rank** - Check your global rank based on total views!\n"
            "**/help** - Show this help menu."
        )
        embed.add_field(name="🎥 Clipper Commands", value=clipper_cmds, inline=False)

        # Admin Commands (Only Admins can see these)
        if admin:
            admin_cmds1 = (
                "**/setup** - Configure the bot for this server.\n"
                "**/setup_hub** - Register this server as the Main Clipper Hub.\n"
                "**/broadcast_campaign** - Broadcast active campaign to clippers.\n"
                "**/web** - Get the secure link to the Admin Dashboard.\n"
                "**/leaderboard** - View the top clippers by total views.\n"
                "**/review** - Review all pending submissions for a specific user.\n"
                "**/videos** - Interactive clip manager (Accept/Reject/Pending).\n"
                "**/user** - View a clipper's stats and all submitted links.\n"
                "**/users** - List all users and their submission stats.\n"
                "**/history** - Browse submission history.\n"
                "**/delete_user** - Delete all submissions from a specific user.\n"
                "**/reset_profile** - Delete all details & reset a clipper profile.\n"
                "**/feedback** - Send a feedback note to a clipper about a clip.\n"
                "**/export** - Export submissions to CSV/XLSX/PDF.\n"
                "**/toggle_submissions** - Enable or disable clip submissions.\n"
                "**/force_update_views** - Force an immediate view count update."
            )
            embed.add_field(name="🛡️ Admin Commands (Management)", value=admin_cmds1, inline=False)

            admin_cmds2 = (
                "**/set_budget** - Set a campaign budget & live tracker channel.\n"
                "**/set_min_views** - Set minimum view threshold for video payout.\n"
                "**/set_min_total_view** - Set min total views per clipper for payout & budget.\n"
                "**/filter_views** - Breakdown views, budget & clippers by view threshold.\n"
                "**/update_budget** - Manually recalculate the budget channel.\n"
                "**/stop_budget** - Declare the budget finished and stop counting views.\n"
                "**/reopen_campaign** - Reopen campaign for a new season with fresh views & budget.\n"
                "**/payouts** - Export campaign payroll spreadsheet with earnings & payment accounts.\n"
                "**/payment list** - List all users' payment methods (masked).\n"
                "**/payment view** - View a specific user's full unmasked payment details.\n"
                "**/payment export** - Export all payment methods to Excel via DM."
            )
            embed.add_field(name="💰 Admin Commands (Budget & Payouts)", value=admin_cmds2, inline=False)

            admin_cmds3 = (
                "**/send** - Send a message to a channel as the bot.\n"
                "**/stop** - Stop users from chatting in a specific channel.\n"
                "**/allow** - Allow users to chat in a restricted channel again.\n"
                "**/hype** - Send an anonymous hype message to the milestone channel.\n"
                "**/talk** - Make the bot join your VC and speak using AI voice.\n"
                "**/leave_voice** - Force the bot to disconnect from the VC.\n"
                "**/impersonate** - Secretly send a message stealing someone's identity.\n"
                "**/stalk** - Join VC and announce what a user is currently playing/doing."
            )
            embed.add_field(name="🪄 Admin Commands (Fun & Utility)", value=admin_cmds3, inline=False)

        embed.set_footer(text="Clippex Campaign Manager")
        await interaction.followup.send(embed=embed)

async def setup(bot):
    await bot.add_cog(HelpCog(bot))
