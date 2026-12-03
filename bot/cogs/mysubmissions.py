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

    @app_commands.command(name="leaderboard", description="View the top clippers by qualifying or total views!")
    @app_commands.describe(season="Optional season number (defaults to current season)")
    @app_commands.default_permissions(manage_guild=True)
    async def leaderboard(self, interaction: discord.Interaction, season: int = None):
        await interaction.response.defer()
        
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return
        
        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT current_season, min_views_threshold, min_total_views_threshold FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            current_season = gs['current_season'] if gs and gs['current_season'] else 1
            if season is not None:
                if season < 1 or season > current_season:
                    await interaction.followup.send(f"❌ Invalid season. Please enter a season between 1 and {current_season}.", ephemeral=True)
                    return
                target_season = season
            else:
                target_season = current_season

            threshold = gs['min_views_threshold'] or 0 if gs else 0
            total_threshold = gs.get('min_total_views_threshold') or 0 if gs else 0

            rows = await conn.fetch("""
                SELECT 
                    user_id,
                    MAX(user_name) as display_name,
                    COUNT(CASE WHEN $3 <= 0 OR current_views >= $3 THEN 1 END) as qualifying_clips,
                    COUNT(*) as total_clips,
                    COALESCE(SUM(CASE WHEN $3 <= 0 OR current_views >= $3 THEN current_views ELSE 0 END), 0) as qualifying_views,
                    COALESCE(SUM(current_views), 0) as total_views
                FROM submissions
                WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
                GROUP BY user_id
                HAVING ($3 <= 0 OR COALESCE(SUM(CASE WHEN $3 <= 0 OR current_views >= $3 THEN current_views ELSE 0 END), 0) > 0)
                   AND ($4 <= 0 OR COALESCE(SUM(CASE WHEN $3 <= 0 OR current_views >= $3 THEN current_views ELSE 0 END), 0) >= $4)
                ORDER BY qualifying_views DESC NULLS LAST
                LIMIT 10
            """, interaction.guild_id, target_season, threshold, total_threshold)
            
        if not rows:
            if total_threshold > 0 and threshold > 0:
                await interaction.followup.send(f"No clippers have reached **{threshold:,}+ views/clip** and **{total_threshold:,}+ total views** for Season {target_season} yet! 🚀")
            elif total_threshold > 0:
                await interaction.followup.send(f"No clippers have reached **{total_threshold:,}+ total views** for Season {target_season} yet! 🚀")
            elif threshold > 0:
                await interaction.followup.send(f"No clippers have reached the **{threshold:,}+ views** threshold for Season {target_season} yet! 🚀")
            else:
                await interaction.followup.send(f"No accepted clips found for Season {target_season}! 🚀")
            return
            
        title = f"🏆 View Leaderboard (Season {target_season}) 🏆"
        if threshold > 0 and total_threshold > 0:
            desc = f"Top 10 clippers with **≥ {total_threshold:,} total views** (from clips ≥ {threshold:,} views)!"
        elif total_threshold > 0:
            desc = f"Top 10 clippers who have reached **≥ {total_threshold:,} total views** in Season {target_season}!"
        elif threshold > 0:
            desc = f"Top 10 clippers ranked strictly by qualifying views (**≥ {threshold:,} views** per clip)!"
        else:
            desc = f"The top 10 clippers with the most views in Season {target_season}!"

        embed = discord.Embed(
            title=title, 
            description=desc,
            color=discord.Color.gold()
        )
        
        for i, r in enumerate(rows):
            rank = i + 1
            medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else f"`#{rank}`"
            
            if threshold > 0:
                q_views = r['qualifying_views'] or 0
                total_views = r['total_views'] or 0
                val = f"👀 **{q_views:,} Qualifying Views** ({r['qualifying_clips']} clips ≥ {threshold:,})\n📊 Total: {total_views:,} views ({r['total_clips']} clips)"
            else:
                views = r['total_views'] or 0
                val = f"👀 **{views:,} Views** across {r['total_clips']} clips"
            
            embed.add_field(
                name=f"{medal} {r['display_name']}", 
                value=val, 
                inline=False
            )
            
        embed.set_footer(text=f"Season {target_season} of {current_season} • Clippex Campaign Manager")
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="rank", description="Check your global rank based on total views!")
    @app_commands.describe(season="Optional season number (defaults to current season)")
    async def rank(self, interaction: discord.Interaction, season: int = None):
        await interaction.response.defer(ephemeral=True)

        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT current_season, min_views_threshold, min_total_views_threshold FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            current_season = gs['current_season'] if gs and gs['current_season'] else 1
            if season is not None:
                if season < 1 or season > current_season:
                    await interaction.followup.send(f"❌ Invalid season. Please enter a season between 1 and {current_season}.", ephemeral=True)
                    return
                target_season = season
            else:
                target_season = current_season

            threshold = gs['min_views_threshold'] or 0 if gs else 0
            total_threshold = gs.get('min_total_views_threshold') or 0 if gs else 0

            row = await conn.fetchrow("""
                WITH user_stats AS (
                    SELECT 
                        user_id,
                        MAX(user_name) as display_name,
                        COALESCE(SUM(CASE WHEN $4 <= 0 OR current_views >= $4 THEN current_views ELSE 0 END), 0) as score,
                        COALESCE(SUM(current_views), 0) as total_views,
                        COUNT(CASE WHEN $4 <= 0 OR current_views >= $4 THEN 1 END) as qualifying_clips,
                        COUNT(*) as total_clips
                    FROM submissions
                    WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
                    GROUP BY user_id
                    HAVING (COALESCE(SUM(CASE WHEN $4 <= 0 OR current_views >= $4 THEN current_views ELSE 0 END), 0) > 0 OR $4 <= 0)
                       AND ($5 <= 0 OR COALESCE(SUM(CASE WHEN $4 <= 0 OR current_views >= $4 THEN current_views ELSE 0 END), 0) >= $5)
                ),
                ranked_users AS (
                    SELECT 
                        user_id,
                        display_name,
                        score,
                        total_views,
                        qualifying_clips,
                        total_clips,
                        RANK() OVER(ORDER BY score DESC NULLS LAST) as rank
                    FROM user_stats
                )
                SELECT * FROM ranked_users WHERE user_id = $3
            """, interaction.guild_id, target_season, interaction.user.id, threshold, total_threshold)

        if not row:
            if total_threshold > 0:
                await interaction.followup.send(f"You haven't reached the **{total_threshold:,}+ total qualifying views** requirement in Season {target_season} yet! Use `/myearnings` to track your progress! 🎬")
            elif threshold > 0:
                await interaction.followup.send(f"You don't have any accepted clips reaching the **{threshold:,}+ views** threshold in Season {target_season} yet! Keep clipping! 🎬")
            else:
                await interaction.followup.send(f"You don't have any accepted clips in Season {target_season} yet! Keep clipping! 🎬")
            return

        rank = row['rank']
        score = row['score'] or 0
        total_views = row['total_views'] or 0
        q_clips = row['qualifying_clips'] or 0
        clips = row['total_clips'] or 0

        medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else "🏅"
        
        embed = discord.Embed(
            title=f"{medal} Your Global Rank (Season {target_season})",
            description=f"You are currently ranked **#{rank}** in Season {target_season}!",
            color=discord.Color.blurple()
        )
        if threshold > 0:
            embed.add_field(name=f"Qualifying Views (≥ {threshold:,})", value=f"**{score:,}** ({q_clips} clips)", inline=True)
            embed.add_field(name="Total Views", value=f"{total_views:,} ({clips} clips)", inline=True)
        else:
            embed.add_field(name="Total Views", value=f"{total_views:,}", inline=True)
            embed.add_field(name="Total Clips", value=f"{clips}", inline=True)
        
        embed.set_footer(text=f"Season {target_season} of {current_season} • Clippex Campaign Manager")
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="myearnings", description="Check your estimated campaign payout, qualifying clips & threshold progress.")
    @app_commands.describe(season="Optional season number (defaults to current season)")
    async def myearnings(self, interaction: discord.Interaction, season: int = None):
        await interaction.response.defer(ephemeral=True)

        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("""
                SELECT budget_cpm, budget_currency, current_season, min_views_threshold, min_total_views_threshold, budget_limit
                FROM guild_settings WHERE guild_id = $1
            """, interaction.guild_id)
            
            current_season = gs['current_season'] if gs and gs['current_season'] else 1
            if season is not None:
                if season < 1 or season > current_season:
                    await interaction.followup.send(f"❌ Invalid season. Please enter a season between 1 and {current_season}.", ephemeral=True)
                    return
                target_season = season
            else:
                target_season = current_season

            threshold = gs['min_views_threshold'] or 0 if gs else 0
            total_threshold = gs.get('min_total_views_threshold') or 0 if gs else 0
            cpm = float(gs['budget_cpm'] or 0) if gs else 0.0
            curr = gs['budget_currency'] or "$" if gs else "$"

            # Fetch user clips in target season
            clips = await conn.fetch("""
                SELECT id, url, platform, status, current_views, created_at
                FROM submissions
                WHERE guild_id = $1 AND user_id = $2 AND COALESCE(season, 1) = $3
                ORDER BY current_views DESC NULLS LAST, created_at DESC
            """, interaction.guild_id, interaction.user.id, target_season)

            # Fetch user's default payment method
            payment = await conn.fetchrow("""
                SELECT platform, account_name, account_number, is_default
                FROM payment_methods
                WHERE user_id = $1
                ORDER BY is_default DESC, created_at DESC
                LIMIT 1
            """, interaction.user.id)

        if not clips:
            await interaction.followup.send(f"You have not submitted any clips in Season {target_season} yet. Use `/submit` to start earning! 🎬", ephemeral=True)
            return

        accepted_clips = [c for c in clips if c['status'] == 'accepted']
        qualifying_clips = [c for c in accepted_clips if (threshold <= 0 or (c['current_views'] or 0) >= threshold)]
        below_threshold_clips = [c for c in accepted_clips if threshold > 0 and (c['current_views'] or 0) < threshold]
        pending_clips = [c for c in clips if c['status'] == 'pending']
        rejected_clips = [c for c in clips if c['status'] == 'rejected']

        qualifying_views = sum((c['current_views'] or 0) for c in qualifying_clips)
        total_accepted_views = sum((c['current_views'] or 0) for c in accepted_clips)
        meets_total_req = (total_threshold <= 0 or qualifying_views >= total_threshold)
        earnings = (qualifying_views / 1000.0) * cpm if (cpm > 0 and meets_total_req) else 0.0

        embed = discord.Embed(
            title=f"💰 Your Campaign Earnings (Season {target_season})",
            color=discord.Color.green() if earnings > 0 else discord.Color.blurple()
        )

        # Estimated Payout
        if cpm > 0:
            if meets_total_req:
                embed.add_field(
                    name="💵 Total Estimated Payout",
                    value=(
                        f"**{curr}{earnings:,.2f}**\n"
                        f"• **{qualifying_views:,}** qualifying views @ {curr}{cpm:,.2f}/1K CPM\n"
                        f"• **{len(qualifying_clips)}** of {len(accepted_clips)} accepted clips qualify"
                    ),
                    inline=False
                )
            else:
                potential = (qualifying_views / 1000.0) * cpm
                needed_total = total_threshold - qualifying_views
                pct_total = min(100.0, (qualifying_views / total_threshold) * 100) if total_threshold > 0 else 0
                filled_t = int(pct_total / 10)
                bar_t = f"[{'█' * filled_t}{'░' * (10 - filled_t)}]"
                embed.add_field(
                    name="🔒 Payout Locked Until Minimum Total Views Reached",
                    value=(
                        f"**Eligible Payout Right Now:** `{curr}0.00` *(would unlock {curr}{potential:,.2f})*\n"
                        f"• `{bar_t}` **{qualifying_views:,} / {total_threshold:,}** qualifying views\n"
                        f"• Need **{needed_total:,}** more views to unlock campaign payout!"
                    ),
                    inline=False
                )
        else:
            embed.add_field(
                name="👀 Qualifying Views",
                value=f"**{qualifying_views:,}** views across **{len(qualifying_clips)}** qualifying clips",
                inline=False
            )

        # Overview Stats
        stats_line = f"✅ **{len(accepted_clips)}** Accepted | ⏳ **{len(pending_clips)}** Pending | ❌ **{len(rejected_clips)}** Rejected"
        embed.add_field(name="📊 Clip Submission Status", value=stats_line, inline=False)

        # Threshold Radar / Close to Qualifying
        if below_threshold_clips and threshold > 0:
            radar_lines = []
            # Sort by highest views first (closest to threshold)
            close_clips = sorted(below_threshold_clips, key=lambda c: (c['current_views'] or 0), reverse=True)[:4]
            for c in close_clips:
                v = c['current_views'] or 0
                needed = threshold - v
                pct = min(100.0, (v / threshold) * 100) if threshold > 0 else 0
                filled = int(pct / 10)
                bar = f"[{'█' * filled}{'░' * (10 - filled)}]"
                radar_lines.append(
                    f"• [Clip #{c['id']}]({c['url']}) ({c['platform'].title()}): `{bar}` **{v:,} / {threshold:,}** views *(need {needed:,} more!)*"
                )
            
            embed.add_field(
                name=f"🚀 Push These Clips To Qualify! (Threshold: {threshold:,}+)",
                value="\n".join(radar_lines),
                inline=False
            )

        # Payment details
        if payment:
            acc = payment['account_number']
            masked = ("*" * (len(acc) - 4) + acc[-4:]) if len(acc) > 4 else ("*" * len(acc))
            embed.add_field(
                name="💳 Saved Payout Method",
                value=f"• **{payment['platform']}**: `{masked}` ({payment['account_name']})\n• To change, use `/payment manage`",
                inline=False
            )
        else:
            embed.add_field(
                name="⚠️ No Payment Method Configured",
                value="You haven't set up a payout method yet! Run **/payment add** to register your eSewa, Khalti, or Bank details.",
                inline=False
            )

        embed.set_footer(text=f"Season {target_season} of {current_season} • Clippex Campaign Manager")
        await interaction.followup.send(embed=embed)

async def setup(bot):
    await bot.add_cog(MySubmissionsCog(bot))
