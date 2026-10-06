import discord
from discord import app_commands
from discord.ext import commands
from bot.db import db
from bot.views.pagination import PaginationView
from bot.services.urls import normalize_url
import asyncpg
import logging
from bot.cogs.admin import is_admin

log = logging.getLogger(__name__)

class EditLinkModal(discord.ui.Modal, title="Edit Submission Link"):
    link = discord.ui.TextInput(label="New Video Link", style=discord.TextStyle.short, required=True)

    def __init__(self, sub_id: int):
        super().__init__()
        self.sub_id = sub_id

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        url = self.link.value.strip()
        try:
            platform, norm_url = normalize_url(url)
        except ValueError as e:
            await interaction.followup.send(f"❌ Invalid link: {e}", ephemeral=True)
            return

        async with db.pool.acquire() as conn:
            existing = await conn.fetchrow("""
                SELECT id FROM submissions 
                WHERE guild_id = $1 AND normalized_url = $2 AND status IN ('pending', 'accepted') AND id != $3
            """, interaction.guild_id, norm_url, self.sub_id)
            if existing:
                await interaction.followup.send("❌ This link has already been submitted.", ephemeral=True)
                return

            res = await conn.fetchrow("""
                UPDATE submissions 
                SET url = $1, normalized_url = $2, platform = $3, updated_at = now()
                WHERE id = $4 AND status = 'pending' AND user_id = $5
                RETURNING admin_message_id
            """, url, norm_url, platform, self.sub_id, interaction.user.id)
            
            if not res:
                await interaction.followup.send("❌ Could not edit. It may no longer be pending.", ephemeral=True)
                return

        if res['admin_message_id']:
            async with db.pool.acquire() as conn:
                settings = await conn.fetchrow("SELECT admin_channel_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            if settings and settings['admin_channel_id']:
                ch = interaction.guild.get_channel(settings['admin_channel_id'])
                if ch:
                    try:
                        msg = await ch.fetch_message(res['admin_message_id'])
                        embed = msg.embeds[0]
                        for idx, field in enumerate(embed.fields):
                            if field.name == "Link":
                                embed.set_field_at(idx, name="Link", value=url, inline=False)
                                break
                        await msg.edit(embed=embed)
                    except Exception as e:
                        log.error(f"Failed to edit admin message: {e}")

        await interaction.followup.send("✅ Submission updated.", ephemeral=True)

class ManageSubmissionView(discord.ui.View):
    def __init__(self, sub_id: int):
        super().__init__(timeout=60)
        self.sub_id = sub_id

    @discord.ui.button(label="Edit Link", style=discord.ButtonStyle.primary)
    async def edit_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(EditLinkModal(self.sub_id))

    @discord.ui.button(label="Withdraw", style=discord.ButtonStyle.danger)
    async def withdraw_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        async with db.pool.acquire() as conn:
            res = await conn.fetchrow("""
                UPDATE submissions SET status = 'withdrawn', updated_at = now()
                WHERE id = $1 AND status = 'pending' AND user_id = $2
                RETURNING admin_message_id
            """, self.sub_id, interaction.user.id)
            if not res:
                await interaction.followup.send("Could not withdraw (maybe already reviewed?).", ephemeral=True)
                return
            
            if res['admin_message_id']:
                settings = await conn.fetchrow("SELECT admin_channel_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
                if settings and settings['admin_channel_id']:
                    ch = interaction.guild.get_channel(settings['admin_channel_id'])
                    if ch:
                        try:
                            msg = await ch.fetch_message(res['admin_message_id'])
                            embed = msg.embeds[0]
                            embed.color = discord.Color.dark_gray()
                            embed.set_footer(text="Withdrawn by user")
                            view = discord.ui.View()
                            view.add_item(discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, disabled=True))
                            view.add_item(discord.ui.Button(label="Reject", style=discord.ButtonStyle.danger, disabled=True))
                            await msg.edit(embed=embed, view=view)
                        except Exception:
                            pass
        await interaction.followup.send("✅ Submission withdrawn.", ephemeral=True)

class ActionSelect(discord.ui.Select):
    def __init__(self, options):
        super().__init__(placeholder="Select a pending submission to manage...", options=options)

    async def callback(self, interaction: discord.Interaction):
        sub_id = int(self.values[0])
        action_view = ManageSubmissionView(sub_id)
        await interaction.response.send_message(f"Managing Submission #{sub_id}", view=action_view, ephemeral=True)

class MySubmissionsPaginationView(PaginationView):
    def __init__(self, get_page, total_items, pending_subs):
        super().__init__(get_page, total_items, per_page=5)
        if pending_subs:
            opts = [discord.SelectOption(label=f"ID: {sub['id']} ({sub['platform']})", description=sub['url'][:50], value=str(sub['id'])) for sub in pending_subs[:25]]
            self.add_item(ActionSelect(opts))

class MySubmissionsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="mysubmissions", description="View and manage your submissions.")
    async def mysubmissions(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        async with db.pool.acquire() as conn:
            count = await conn.fetchval("SELECT count(*) FROM submissions WHERE guild_id = $1 AND user_id = $2", interaction.guild_id, interaction.user.id)
            if count == 0:
                await interaction.followup.send("You have no submissions.")
                return

            pending_subs = await conn.fetch("SELECT id, platform, url FROM submissions WHERE guild_id = $1 AND user_id = $2 AND status = 'pending' ORDER BY created_at DESC LIMIT 25", interaction.guild_id, interaction.user.id)

            async def get_page(page: int):
                offset = (page - 1) * 5
                rows = await conn.fetch("""
                    SELECT id, platform, url, status, created_at, reject_reason, views_at_submit, current_views, views_status, views_updated_at
                    FROM submissions
                    WHERE guild_id = $1 AND user_id = $2
                    ORDER BY created_at DESC
                    LIMIT 5 OFFSET $3
                """, interaction.guild_id, interaction.user.id, offset)
                
                embed = discord.Embed(title="Your Submissions", color=discord.Color.blue())
                from bot.services.views.formatter import format_views
                from datetime import datetime, timezone
                now = datetime.now(timezone.utc)
                for r in rows:
                    status_emoji = {'pending': '⏳', 'accepted': '✅', 'rejected': '❌', 'withdrawn': '🗑️'}[r['status']]
                    desc = f"**Platform:** {r['platform'].title()}\n**Status:** {status_emoji} {r['status'].title()}\n**Date:** <t:{int(r['created_at'].timestamp())}:f>"
                    if r['status'] == 'rejected' and r['reject_reason']:
                        desc += f"\n**Reason:** {r['reject_reason']}"
                        
                    views_str = format_views(r['current_views'], r['views_status'])
                    if r['status'] == 'pending':
                        views_str = format_views(r['views_at_submit'], r['views_status'])
                        
                    updated_ago = ""
                    if r['views_updated_at']:
                        diff = now - r['views_updated_at']
                        if diff.days > 0:
                            updated_ago = f" (updated {diff.days}d ago)"
                        else:
                            hours = diff.seconds // 3600
                            mins = (diff.seconds % 3600) // 60
                            if hours > 0:
                                updated_ago = f" (updated {hours}h {mins}m ago)"
                            else:
                                updated_ago = f" (updated {mins}m ago)"
                                
                    desc += f"\n**Views:** {views_str}{updated_ago}"
                    embed.add_field(name=f"#{r['id']} - {r['url']}", value=desc, inline=False)
                return embed

            embed = await get_page(1)
            view = MySubmissionsPaginationView(get_page, count, pending_subs)
            await interaction.followup.send(embed=embed, view=view)

    @app_commands.command(name="leaderboard", description="[Admin] View the top clippers by total views!")
    @app_commands.default_permissions(manage_guild=True)
    async def leaderboard(self, interaction: discord.Interaction):
        await interaction.response.defer()
        
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return
        
        async with db.pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT 
                    user_id,
                    MAX(user_name) as display_name,
                    COUNT(*) as total_clips,
                    SUM(current_views) as total_views
                FROM submissions
                WHERE guild_id = $1 AND status = 'accepted'
                GROUP BY user_id
                ORDER BY total_views DESC NULLS LAST
                LIMIT 10
            """, interaction.guild_id)
            
        if not rows:
            await interaction.followup.send("No accepted clips yet! Be the first to get on the board! 🚀")
            return
            
        embed = discord.Embed(
            title="🏆 Global View Leaderboard 🏆", 
            description="The top 10 clippers with the most views in this server!",
            color=discord.Color.gold()
        )
        
        for i, r in enumerate(rows):
            rank = i + 1
            medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else f"`#{rank}`"
            
            views = r['total_views'] or 0
            val = f"👀 **{views:,} Views** across {r['total_clips']} clips"
            
            embed.add_field(
                name=f"{medal} {r['display_name']}", 
                value=val, 
                inline=False
            )
            
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="rank", description="Check your global rank based on total views!")
    async def rank(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        async with db.pool.acquire() as conn:
            row = await conn.fetchrow("""
                WITH user_stats AS (
                    SELECT 
                        user_id,
                        MAX(user_name) as display_name,
                        SUM(current_views) as total_views,
                        COUNT(*) as total_clips
                    FROM submissions
                    WHERE guild_id = $1 AND status = 'accepted'
                    GROUP BY user_id
                ),
                ranked_users AS (
                    SELECT 
                        user_id,
                        display_name,
                        total_views,
                        total_clips,
                        RANK() OVER(ORDER BY total_views DESC NULLS LAST) as rank
                    FROM user_stats
                )
                SELECT * FROM ranked_users WHERE user_id = $2
            """, interaction.guild_id, interaction.user.id)

        if not row:
            await interaction.followup.send("You don't have any accepted clips yet! Keep clipping! 🎬")
            return

        rank = row['rank']
        views = row['total_views'] or 0
        clips = row['total_clips'] or 0

        medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else "🏅"
        
        embed = discord.Embed(
            title=f"{medal} Your Global Rank",
            description=f"You are currently ranked **#{rank}** in the server!",
            color=discord.Color.blurple()
        )
        embed.add_field(name="Total Views", value=f"{views:,}", inline=True)
        embed.add_field(name="Total Clips", value=f"{clips}", inline=True)
        
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="hype", description="Generate some hype with current campaign progress and a random quote!")
    async def hype(self, interaction: discord.Interaction):
        import random
        
        quotes = [
            "LFG! We're crushing it! Keep the clips rolling! 🔥",
            "Every view counts! Let's get this bread! 🥖🚀",
            "The grind never stops. Keep clipping, keep winning! 💯",
            "We're on fire! Drop those clips and let's go viral! 📈🔥",
            "They aren't ready for what we're about to do! Keep it up! 👑"
        ]
        quote = random.choice(quotes)
        
        await interaction.response.defer()
        
        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT budget_limit, budget_cpm, budget_currency FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            
            row = await conn.fetchrow("SELECT SUM(current_views) as total_views FROM submissions WHERE guild_id = $1 AND status = 'accepted'", interaction.guild_id)
            total_views = float(row['total_views']) if row and row['total_views'] else 0.0
            
            embed = discord.Embed(title="🔥 CAMPAIGN HYPE 🔥", description=f"**{quote}**", color=discord.Color.red())
            
            if gs and gs['budget_limit'] and gs['budget_cpm']:
                limit = gs['budget_limit']
                cpm = gs['budget_cpm']
                curr = gs['budget_currency'] or "$"
                spent = (total_views / 1000.0) * float(cpm)
                
                percentage = min(100.0, (spent / limit) * 100 if limit > 0 else 0)
                filled = int(percentage / 10)
                empty = 10 - filled
                progress_bar = f"[{'█' * filled}{'░' * empty}] {percentage:.1f}%"
                
                embed.add_field(
                    name="💰 Budget Progress", 
                    value=f"**{curr}{spent:,.0f} / {curr}{limit:,.0f}** used!\n`{progress_bar}`", 
                    inline=False
                )
                
            embed.add_field(name="👀 Total Server Views", value=f"**{total_views:,.0f}**", inline=False)
            
            await interaction.followup.send(embed=embed)

async def setup(bot):
    await bot.add_cog(MySubmissionsCog(bot))
