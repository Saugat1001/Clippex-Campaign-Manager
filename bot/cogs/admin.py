import discord
from discord import app_commands
from discord.ext import commands
from bot.db import db
from bot.config import SUPER_ADMIN_IDS
from bot.views.pagination import PaginationView
from bot.services.export import generate_csv, generate_xlsx, generate_pdf
from bot.services.profile import collect_removable_roles, fetch_clipper_profile_summary, wipe_clipper_profile
from bot.views.manage_videos_view import ManageVideosView
from bot.cogs.leveling import RANK_ROLES
import logging
import re
from datetime import datetime, timezone

log = logging.getLogger(__name__)

async def is_admin(interaction: discord.Interaction) -> bool:
    if interaction.user.id in SUPER_ADMIN_IDS:
        return True
    if interaction.guild and interaction.guild.owner_id == interaction.user.id:
        return True
    if interaction.user.guild_permissions.manage_guild or interaction.user.guild_permissions.administrator:
        return True
    async with db.pool.acquire() as conn:
        settings = await conn.fetchrow("SELECT admin_role_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
    if settings and settings['admin_role_id'] and settings['admin_role_id'] in [r.id for r in interaction.user.roles]:
        return True
    return False

class AdminCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="sync")
    async def sync(self, ctx: commands.Context, scope: str = None):
        """
        Syncs slash commands.
        - `!sync` or `!sync global`: Syncs commands globally and clears duplicate guild commands.
        - `!sync guild`: Force-syncs commands directly to this server immediately.
        """
        if ctx.author.id not in SUPER_ADMIN_IDS and not ctx.author.guild_permissions.manage_guild and not ctx.author.guild_permissions.administrator:
            await ctx.send("❌ You don't have permission to use this command.")
            return

        if scope and scope.lower() == "guild":
            self.bot.tree.copy_global_to(guild=ctx.guild)
            synced = await self.bot.tree.sync(guild=ctx.guild)
            await ctx.send(f"⚡ **Instantly synced {len(synced)} slash commands directly to this server!**\nThey will appear immediately in your slash command menu.")
        else:
            self.bot.tree.clear_commands(guild=ctx.guild)
            await self.bot.tree.sync(guild=ctx.guild)
            synced = await self.bot.tree.sync()
            await ctx.send(f"✅ Synced {len(synced)} global slash commands!\nAny duplicate guild commands have been removed.")

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not await is_admin(interaction):
            await interaction.response.send_message("Only admins can use this command.", ephemeral=True)
            return False
        return True

    @app_commands.command(name="history", description="Browse submission history.")
    @app_commands.describe(status="Filter by status", user="Filter by user", platform="Filter by platform")
    @app_commands.choices(
        status=[app_commands.Choice(name=s, value=s) for s in ['pending', 'accepted', 'rejected', 'withdrawn']],
        platform=[app_commands.Choice(name=p, value=p) for p in ['youtube', 'tiktok', 'instagram']],
        sort=[app_commands.Choice(name="Date", value="date"), app_commands.Choice(name="Views", value="views")]
    )
    async def history(self, interaction: discord.Interaction, status: str = None, user: discord.Member = None, platform: str = None, sort: str = "date"):
        await interaction.response.defer(ephemeral=True)
        
        conditions = ["guild_id = $1"]
        args = [interaction.guild_id]
        
        if status:
            args.append(status)
            conditions.append(f"status = ${len(args)}")
        if user:
            args.append(user.id)
            conditions.append(f"user_id = ${len(args)}")
        if platform:
            args.append(platform)
            conditions.append(f"platform = ${len(args)}")
            
        where_clause = " AND ".join(conditions)
        
        order_clause = "ORDER BY created_at DESC"
        if sort == "views":
            order_clause = "ORDER BY current_views DESC NULLS LAST, created_at DESC"
            
        async with db.pool.acquire() as conn:
            count = await conn.fetchval(f"SELECT count(*) FROM submissions WHERE {where_clause}", *args)
            if count == 0:
                await interaction.followup.send("No submissions found.")
                return

            async def get_page(page: int):
                offset = (page - 1) * 10
                rows = await db.pool.fetch(f"""
                    SELECT id, user_name, platform, status, url, created_at, current_views, views_status
                    FROM submissions
                    WHERE {where_clause}
                    {order_clause}
                    LIMIT 10 OFFSET ${len(args) + 1}
                """, *args, offset)
                
                from bot.services.views.formatter import format_views
                embed = discord.Embed(title="Submission History", description=f"Total: {count}", color=discord.Color.blurple())
                for r in rows:
                    views_str = format_views(r['current_views'], r['views_status'])
                    embed.add_field(
                        name=f"#{r['id']} | {r['status'].upper()} | {r['platform'].title()}", 
                        value=f"By: {r['user_name']} - {r['url']}\nDate: <t:{int(r['created_at'].timestamp())}:d> | Views: {views_str}", 
                        inline=False
                    )
                return embed

            embed = await get_page(1)
            view = PaginationView(get_page, count, per_page=10)
            await interaction.followup.send(embed=embed, view=view)

    @app_commands.command(name="user", description="View a clipper's stats and all submitted links.")
    async def user_stats(self, interaction: discord.Interaction, member: discord.Member):
        await interaction.response.defer(ephemeral=True)
        async with db.pool.acquire() as conn:
            counts = await conn.fetch("""
                SELECT platform, count(*) as c, sum(current_views) as total_views FROM submissions
                WHERE guild_id = $1 AND user_id = $2 AND status = 'accepted'
                GROUP BY platform
            """, interaction.guild_id, member.id)
            
            links_data = await conn.fetch("""
                SELECT url, status, platform, created_at, current_views FROM submissions
                WHERE guild_id = $1 AND user_id = $2
                ORDER BY created_at DESC
            """, interaction.guild_id, member.id)
            
            total = sum(r['c'] for r in counts)
            total_views = sum((r['total_views'] or 0) for r in counts)
            stats_str = "\n".join([f"**{r['platform'].title()}**: {r['c']} ({r['total_views'] or 0:,} views)" for r in counts]) or "No accepted clips."
            
            embed = discord.Embed(title=f"Stats for {member.display_name}", color=discord.Color.gold())
            embed.add_field(name="Total Accepted", value=str(total), inline=True)
            embed.add_field(name="Total Views", value=f"{total_views:,}", inline=True)
            embed.add_field(name="Breakdown", value=stats_str, inline=False)
            
            if links_data:
                import io
                lines = [f"All Submissions for {member.display_name}"]
                lines.append("=" * 50)
                for row in links_data:
                    date_str = row['created_at'].strftime("%Y-%m-%d %H:%M:%S")
                    views = f" | Views: {row['current_views']:,}" if row['current_views'] is not None else ""
                    lines.append(f"[{date_str}] {row['platform'].upper()} - {row['status'].upper()}{views}")
                    lines.append(row['url'])
                    lines.append("")
                    
                file_data = io.BytesIO("\n".join(lines).encode('utf-8'))
                file = discord.File(fp=file_data, filename=f"{member.name}_links.txt")
                await interaction.followup.send(embed=embed, file=file)
            else:
                await interaction.followup.send(embed=embed)


    @app_commands.command(name="users", description="List all users and their submission stats.")
    @app_commands.describe(all_time="Show all-time stats across all seasons instead of current season (default: False)")
    async def users_list(self, interaction: discord.Interaction, all_time: bool = False):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT current_season FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            season = gs['current_season'] if gs and gs['current_season'] else 1

            season_clause = ""
            args = [interaction.guild_id]
            if not all_time:
                args.append(season)
                season_clause = f"AND COALESCE(season, 1) = ${len(args)}"

            count = await conn.fetchval(f"""
                SELECT COUNT(DISTINCT user_id) 
                FROM submissions 
                WHERE guild_id = $1 {season_clause}
            """, *args)
            
            if count == 0:
                await interaction.followup.send("No users have submitted clips yet.")
                return

            async def get_page(page: int):
                offset = (page - 1) * 10
                q_args = list(args)
                q_args.append(offset)
                offset_param = f"${len(q_args)}"
                rows = await db.pool.fetch(f"""
                    SELECT 
                        user_id,
                        MAX(user_name) as display_name,
                        COUNT(*) as total,
                        COUNT(CASE WHEN status = 'accepted' THEN 1 END) as accepted,
                        COUNT(CASE WHEN status = 'rejected' THEN 1 END) as rejected,
                        COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending,
                        COALESCE(SUM(CASE WHEN status = 'accepted' THEN current_views ELSE 0 END), 0) as accepted_views,
                        COALESCE(SUM(current_views), 0) as total_views
                    FROM submissions
                    WHERE guild_id = $1 {season_clause}
                    GROUP BY user_id
                    ORDER BY accepted_views DESC NULLS LAST, accepted DESC
                    LIMIT 10 OFFSET {offset_param}
                """, *q_args)
                
                title = f"🏆 User Submission Leaderboard (Season {season})" if not all_time else "🏆 User Submission Leaderboard (All-Time)"
                embed = discord.Embed(
                    title=title, 
                    description=f"Total Active Clippers: **{count}**", 
                    color=discord.Color.gold()
                )
                
                for i, r in enumerate(rows):
                    rank = offset + i + 1
                    medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else f"`#{rank}`"
                    
                    acc_views = r['accepted_views'] or 0
                    tot_views = r['total_views'] or 0
                    if tot_views > acc_views:
                        views_str = f"👀 **{acc_views:,}** Accepted Views *({tot_views:,} all submissions)*"
                    else:
                        views_str = f"👀 **{acc_views:,}** Accepted Views"

                    val = (
                        f"<@{r['user_id']}>\n"
                        f"✅ **{r['accepted']}** Accepted  |  ❌ **{r['rejected']}** Rejected  |  ⏳ **{r['pending']}** Pending\n"
                        f"📊 **{r['total']}** Total Submissions  |  {views_str}"
                    )
                    
                    embed.add_field(
                        name=f"{medal}  {r['display_name']}", 
                        value=val, 
                        inline=False
                    )
                return embed

            embed = await get_page(1)
            view = PaginationView(get_page, count, per_page=10)
            await interaction.followup.send(embed=embed, view=view)

    @app_commands.command(name="export", description="Export submissions to CSV/XLSX/PDF.")
    @app_commands.choices(
        format=[
            app_commands.Choice(name="CSV", value="csv"), 
            app_commands.Choice(name="XLSX", value="xlsx"),
            app_commands.Choice(name="PDF", value="pdf")
        ]
    )
    @app_commands.describe(
        status="Filter by status (accepted, pending, rejected)",
        format="Export file format (CSV, XLSX, PDF)",
        min_views="Only export clips with at least this many views (e.g. 10000)",
        season="Season number to export (e.g. 1, 2). Leave empty for all seasons."
    )
    async def export(
        self, 
        interaction: discord.Interaction, 
        status: str = None, 
        format: app_commands.Choice[str] = None, 
        min_views: int = None,
        season: int = None
    ):
        await interaction.response.defer(ephemeral=True)
        
        format_val = format.value if format else "csv"
        
        conds = ["guild_id = $1"]
        args = [interaction.guild_id]
        if status:
            args.append(status)
            conds.append(f"status = ${len(args)}")
        if min_views is not None and min_views > 0:
            args.append(min_views)
            conds.append(f"current_views >= ${len(args)}")
            
        async with db.pool.acquire() as conn:
            if season is not None:
                gs = await conn.fetchrow("SELECT current_season FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
                current_season = gs['current_season'] if gs and gs['current_season'] else 1
                if season < 1 or season > current_season:
                    await interaction.followup.send(f"❌ Invalid season. Please enter a season between 1 and {current_season}.")
                    return
                args.append(season)
                conds.append(f"COALESCE(season, 1) = ${len(args)}")
                
            rows = await conn.fetch(f"SELECT * FROM submissions WHERE {' AND '.join(conds)} ORDER BY created_at DESC", *args)
            
        if not rows:
            msg = f"No data to export for Season {season}." if season is not None else "No data to export."
            await interaction.followup.send(msg)
            return
            
        season_str = f"_season{season}" if season is not None else ""
        date_str = datetime.now().strftime('%Y%m%d')
        filename = f"export_{interaction.guild_id}{season_str}_{date_str}.{format_val}"
        
        if format_val == 'csv':
            file_data = generate_csv(rows)
        elif format_val == 'xlsx':
            file_data = generate_xlsx(rows)
        else:
            file_data = generate_pdf(rows)
            
        file = discord.File(fp=file_data, filename=filename)
        await interaction.followup.send(file=file)

    @app_commands.command(name="force_update_views", description="Force all accepted clips to update their view counts immediately.")
    async def force_update_views(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            # Mark all accepted clips as needing an update
            res = await conn.execute("""
                UPDATE submissions 
                SET views_updated_at = NULL 
                WHERE guild_id = $1 AND status = 'accepted'
            """, interaction.guild_id)
            
            count = res.split(" ")[-1]
            
        job_cog = self.bot.get_cog('ViewsJobCog')
        if job_cog:
            async def run_and_notify():
                try:
                    # Loop until all clips for this guild that we just marked have been processed.
                    # The job processes 25 at a time to prevent memory spikes.
                    while True:
                        async with db.pool.acquire() as conn:
                            pending = await conn.fetchval(
                                "SELECT COUNT(*) FROM submissions WHERE views_updated_at IS NULL AND guild_id = $1 AND status = 'accepted'", 
                                interaction.guild_id
                            )
                        if pending == 0:
                            break
                        await job_cog._process_batch()
                        
                    await interaction.user.send(f"✅ The manual view update for {count} clips has finished!")
                except Exception as e:
                    try:
                        await interaction.user.send(f"⚠️ The manual view update stopped due to an error: {e}")
                    except:
                        pass
            
            import asyncio
            asyncio.create_task(run_and_notify())
            
        await interaction.followup.send(
            f"✅ Forced an update for {count} accepted clips! The background worker has started fetching them.\n"
            f"*(Note: Since each fetch takes a few seconds, it may take a few minutes to complete all of them depending on how many clips there are.)*", 
            ephemeral=True
        )

    @app_commands.command(name="delete_user", description="Delete all submissions from a specific user.")
    @app_commands.describe(member="The user whose submissions will be deleted")
    async def delete_user(self, interaction: discord.Interaction, member: discord.Member):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM submissions WHERE guild_id = $1 AND user_id = $2",
                interaction.guild_id, member.id
            )
        
        if count == 0:
            await interaction.followup.send(f"❌ **{member.display_name}** has no submissions in this server.", ephemeral=True)
            return

        confirm_view = ConfirmDeleteView(interaction.guild_id, member, count)
        await interaction.followup.send(
            f"⚠️ Are you sure you want to **permanently delete all {count} submissions** from **{member.display_name}**?\n"
            f"This action **cannot be undone**.",
            view=confirm_view,
            ephemeral=True
        )

    @app_commands.command(name="reset_profile", description="[Admin] Completely reset a clipper's profile and delete all their details.")
    @app_commands.describe(
        user="The clipper whose profile will be completely deleted (mention or user ID)",
        delete_payments="Also delete all saved payment methods for this clipper (default: True)",
        remove_clipper_role="Also remove the server's Clipper role from this user (default: False)",
        notify="Notify the clipper via DM that their profile was reset (default: False)"
    )
    @app_commands.default_permissions(manage_guild=True)
    async def reset_profile(
        self,
        interaction: discord.Interaction,
        user: discord.User,
        delete_payments: bool = True,
        remove_clipper_role: bool = False,
        notify: bool = False
    ):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return

        async with db.pool.acquire() as conn:
            summary = await fetch_clipper_profile_summary(conn, interaction.guild_id, user.id)

        member = interaction.guild.get_member(user.id)
        if not member:
            try:
                member = await interaction.guild.fetch_member(user.id)
            except (discord.NotFound, discord.HTTPException):
                member = None

        rank_role_names = [r["name"] for r in RANK_ROLES]
        roles_to_remove = collect_removable_roles(
            member,
            rank_role_names,
            clipper_role_id=summary["clipper_role_id"],
            remove_clipper_role=remove_clipper_role,
        )

        has_any_data = (
            summary["total_submissions"] > 0
            or (delete_payments and summary["payment_count"] > 0)
            or summary["audit_count"] > 0
            or len(roles_to_remove) > 0
        )
        if not has_any_data:
            await interaction.followup.send(
                f"ℹ️ Nothing matching your reset options was found for **{user.display_name}** (`{user.id}`).",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title=f"⚠️ Confirm Full Profile Reset: {user.display_name}",
            description=(
                f"You are about to permanently wipe all stored details for <@{user.id}> (`{user.id}`).\n"
                f"**This action cannot be undone.**"
            ),
            color=discord.Color.red()
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.add_field(
            name="🎬 Submissions & Stats",
            value=(
                f"• **Total Clips:** {summary['total_submissions']} "
                f"(✅ {summary['accepted_count']} | ⏳ {summary['pending_count']} | ❌ {summary['rejected_count']})\n"
                f"• **Tracked Views:** {summary['total_views']:,} views *(resets level to 1)*"
            ),
            inline=False
        )
        if delete_payments:
            pay_text = f"• **{summary['payment_count']}** saved payment method(s) will be deleted *(global across Clippex)*"
        else:
            pay_text = f"• **Kept** ({summary['payment_count']} saved payment method(s) will NOT be deleted)"
        embed.add_field(name="💳 Payment Details", value=pay_text, inline=False)

        role_text = ", ".join(r.mention for r in roles_to_remove) if roles_to_remove else ("None to remove" if member else "User not in server (DB wipe only)")
        embed.add_field(name="🏅 Discord Roles to Remove", value=role_text, inline=False)
        embed.add_field(
            name="🧹 Other Cleanup",
            value=(
                f"• **Audit Log Entries:** {summary['audit_count']} clip/payment record(s)\n"
                f"• **DM Notification:** {'Yes' if notify else 'No'}"
            ),
            inline=False
        )

        confirm_view = ConfirmResetProfileView(
            guild_id=interaction.guild_id,
            requester_id=interaction.user.id,
            target_user=user,
            admin_cog=self,
            delete_payments=delete_payments,
            remove_clipper_role=remove_clipper_role,
            notify=notify,
            summary=summary,
        )
        await interaction.followup.send(embed=embed, view=confirm_view, ephemeral=True)

    @app_commands.command(name="feedback", description="Send a feedback note to a clipper about their submission.")
    @app_commands.describe(submission_id="The submission ID", message="Your feedback message")
    async def feedback(self, interaction: discord.Interaction, submission_id: int, message: str):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            sub = await conn.fetchrow(
                "SELECT user_id, url, platform FROM submissions WHERE id = $1 AND guild_id = $2",
                submission_id, interaction.guild_id
            )
        
        if not sub:
            await interaction.followup.send("❌ Submission not found in this server.", ephemeral=True)
            return
        
        try:
            clipper = await interaction.client.fetch_user(sub['user_id'])
            await clipper.send(
                f"💬 **Feedback** from an admin in **{interaction.guild.name}** on your {sub['platform'].title()} clip:\n"
                f"> {message}\n\n"
                f"Clip: {sub['url']}"
            )
            await interaction.followup.send(f"✅ Feedback sent to <@{sub['user_id']}> for submission #{submission_id}.", ephemeral=True)
        except discord.Forbidden:
            async with db.pool.acquire() as conn:
                gs = await conn.fetchrow("SELECT stats_channel_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            if gs and gs['stats_channel_id']:
                stats_ch = interaction.guild.get_channel(gs['stats_channel_id'])
                if stats_ch:
                    await stats_ch.send(
                        content=f"<@{sub['user_id']}>",
                        embed=discord.Embed(
                            title="💬 Feedback from Admin",
                            description=f"<@{sub['user_id']}> an admin left feedback on your clip:\n> {message}\n\n**Clip:** {sub['url']}",
                            color=discord.Color.blue()
                        )
                    )
                    await interaction.followup.send(f"⚠️ Could not DM <@{sub['user_id']}> (DMs closed), but posted feedback in {stats_ch.mention}.", ephemeral=True)
                    return
            await interaction.followup.send(f"❌ Could not DM <@{sub['user_id']}>. They may have DMs disabled.", ephemeral=True)

    async def _sync_budget_channel(self, guild: discord.Guild):
        """Silently sync and refresh the budget voice channel if configured."""
        try:
            async with db.pool.acquire() as conn:
                gs = await conn.fetchrow("""
                    SELECT budget_limit, budget_cpm, budget_currency, budget_channel_id, budget_finished, current_season, min_views_threshold
                    FROM guild_settings WHERE guild_id = $1
                """, guild.id)
                if not gs or not gs['budget_channel_id'] or not gs['budget_limit'] or not gs['budget_cpm']:
                    return

                season = gs['current_season'] or 1
                threshold = gs['min_views_threshold'] or 0
                row = await conn.fetchrow("""
                    SELECT SUM(current_views) as total_views 
                    FROM submissions 
                    WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
                      AND ($3 <= 0 OR current_views >= $3)
                """, guild.id, season, threshold)
                total_views = float(row['total_views']) if row and row['total_views'] else 0.0

                limit = float(gs['budget_limit'])
                cpm = float(gs['budget_cpm'])
                curr = gs['budget_currency'] or "$"
                spent = (total_views / 1000.0) * cpm

                if spent < limit:
                    if gs.get('budget_finished', False):
                        await conn.execute("UPDATE guild_settings SET budget_finished = false WHERE guild_id = $1", guild.id)
                else:
                    spent = limit

            channel = guild.get_channel(gs['budget_channel_id'])
            if not channel:
                try:
                    channel = await self.bot.fetch_channel(gs['budget_channel_id'])
                except Exception:
                    channel = None

            if channel:
                new_name = f"💰 Budget ({curr}) : {spent:,.0f} / {limit:,.0f}"
                try:
                    await channel.edit(name=new_name)
                except Exception as e:
                    log.warning(f"Failed to update budget channel in {guild.name}: {e}")
        except Exception as e:
            log.warning(f"Error in _sync_budget_channel for guild {guild.id}: {e}")

    @app_commands.command(name="reject_clip", description="[Admin] Reject an accepted or pending clip and deduct its views from campaign.")
    @app_commands.describe(
        submission_id="The ID of the submission to reject",
        reason="Reason for rejecting the clip",
        notify="Whether to send a DM notification to the clipper (default: True)"
    )
    @app_commands.default_permissions(manage_guild=True)
    async def reject_clip(self, interaction: discord.Interaction, submission_id: int, reason: str = "Rejected by admin", notify: bool = True):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return

        async with db.pool.acquire() as conn:
            sub = await conn.fetchrow(
                "SELECT id, user_id, user_name, url, platform, status, current_views FROM submissions WHERE id = $1 AND guild_id = $2",
                submission_id, interaction.guild_id
            )
            if not sub:
                await interaction.followup.send(f"❌ Submission #{submission_id} not found in this server.", ephemeral=True)
                return

            prev_status = sub['status']
            if prev_status == 'rejected':
                await interaction.followup.send(f"⚠️ Submission #{submission_id} is already marked as rejected.", ephemeral=True)
                return

            await conn.execute("""
                UPDATE submissions 
                SET status = 'rejected', reject_reason = $1, reviewed_by = $2, reviewed_at = now(), updated_at = now()
                WHERE id = $3 AND guild_id = $4
            """, reason, interaction.user.id, submission_id, interaction.guild_id)

            await conn.execute("""
                INSERT INTO audit_log (guild_id, actor_id, action, submission_id, details)
                VALUES ($1, $2, 'rejected', $3, $4)
            """, interaction.guild_id, interaction.user.id, submission_id, f'{{"reason": "{reason}", "previous_status": "{prev_status}"}}')

        # Recalculate budget if it was previously accepted
        if prev_status == 'accepted':
            await self._sync_budget_channel(interaction.guild)

        # Notify clipper
        dm_status = "Not notified"
        if notify:
            try:
                clipper = await interaction.client.fetch_user(sub['user_id'])
                await clipper.send(
                    f"❌ Your {sub['platform'].title()} clip submission (#{submission_id}) in **{interaction.guild.name}** was rejected by an admin.\n\n"
                    f"**Reason:** {reason}\n"
                    f"**Clip:** {sub['url']}"
                )
                dm_status = "Clipper notified via DM"
            except discord.Forbidden:
                # Try sending to stats_channel if DMs are closed
                async with db.pool.acquire() as conn:
                    gs = await conn.fetchrow("SELECT stats_channel_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
                if gs and gs['stats_channel_id']:
                    stats_ch = interaction.guild.get_channel(gs['stats_channel_id'])
                    if stats_ch:
                        embed_notify = discord.Embed(
                            title="❌ Clip Submission Rejected",
                            description=f"<@{sub['user_id']}> your clip submission (#{submission_id}) was rejected by an admin.\n\n**Reason:** {reason}\n**Link:** {sub['url']}",
                            color=discord.Color.red()
                        )
                        try:
                            await stats_ch.send(content=f"<@{sub['user_id']}>", embed=embed_notify)
                            dm_status = f"DMs closed; posted to {stats_ch.mention}"
                        except Exception:
                            dm_status = "Failed to deliver (DMs closed)"
                else:
                    dm_status = "Failed to deliver (DMs closed)"
            except Exception:
                dm_status = "Failed to deliver notification"

        views_info = f"{sub['current_views']:,} views" if sub.get('current_views') is not None else "0 views"
        await interaction.followup.send(
            f"✅ **Submission #{submission_id} Rejected**\n"
            f"• **Platform**: {sub['platform'].title()}\n"
            f"• **Clipper**: <@{sub['user_id']}> ({sub['user_name']})\n"
            f"• **Previous Status**: `{prev_status}`\n"
            f"• **Reason**: {reason}\n"
            f"• **Impact**: {views_info} excluded from budget & view updates.\n"
            f"• **Notification**: {dm_status}",
            ephemeral=True
        )

    @app_commands.command(name="reset_clip_to_pending", description="[Admin] Reset a submission back to pending status for re-review.")
    @app_commands.describe(submission_id="The ID of the submission to reset to pending")
    @app_commands.default_permissions(manage_guild=True)
    async def reset_clip_to_pending(self, interaction: discord.Interaction, submission_id: int):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return

        async with db.pool.acquire() as conn:
            sub = await conn.fetchrow(
                "SELECT id, user_id, user_name, url, platform, status, current_views FROM submissions WHERE id = $1 AND guild_id = $2",
                submission_id, interaction.guild_id
            )
            if not sub:
                await interaction.followup.send(f"❌ Submission #{submission_id} not found in this server.", ephemeral=True)
                return

            prev_status = sub['status']
            if prev_status == 'pending':
                await interaction.followup.send(f"⚠️ Submission #{submission_id} is already pending.", ephemeral=True)
                return

            await conn.execute("""
                UPDATE submissions 
                SET status = 'pending', reject_reason = NULL, reviewed_by = NULL, reviewed_at = NULL, updated_at = now()
                WHERE id = $1 AND guild_id = $2
            """, submission_id, interaction.guild_id)

            await conn.execute("""
                INSERT INTO audit_log (guild_id, actor_id, action, submission_id, details)
                VALUES ($1, $2, 'reset_to_pending', $3, $4)
            """, interaction.guild_id, interaction.user.id, submission_id, f'{{"previous_status": "{prev_status}"}}')

        # If it was accepted before, deduct views from budget tracker
        if prev_status == 'accepted':
            await self._sync_budget_channel(interaction.guild)

        await interaction.followup.send(
            f"✅ **Submission #{submission_id} Reset to Pending**\n"
            f"• **Platform**: {sub['platform'].title()}\n"
            f"• **Clipper**: <@{sub['user_id']}> ({sub['user_name']})\n"
            f"• **Previous Status**: `{prev_status}`\n"
            f"• **Now**: Marked as `pending` (can be reviewed with `/review` or admin commands).",
            ephemeral=True
        )

    @app_commands.command(name="videos", description="[Admin] Interactive video manager: browse clips and Accept, Reject, or Set Pending.")
    @app_commands.describe(
        user="Filter videos by a specific clipper (optional)",
        status="Filter by status (all, accepted, pending, rejected)",
        season="Filter by season number (optional)"
    )
    @app_commands.choices(
        status=[
            app_commands.Choice(name="All Statuses", value="all"),
            app_commands.Choice(name="Pending", value="pending"),
            app_commands.Choice(name="Accepted", value="accepted"),
            app_commands.Choice(name="Rejected", value="rejected"),
        ]
    )
    @app_commands.default_permissions(manage_guild=True)
    async def videos(
        self, 
        interaction: discord.Interaction, 
        user: discord.Member = None, 
        status: app_commands.Choice[str] = None,
        season: int = None
    ):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can manage clips.", ephemeral=True)
            return

        conds = ["guild_id = $1"]
        args = [interaction.guild_id]

        if user:
            args.append(user.id)
            conds.append(f"user_id = ${len(args)}")

        status_val = status.value if status else "all"
        if status_val != "all":
            args.append(status_val)
            conds.append(f"status = ${len(args)}")

        if season is not None:
            if season < 1:
                await interaction.followup.send("❌ Season must be 1 or higher.", ephemeral=True)
                return
            args.append(season)
            conds.append(f"COALESCE(season, 1) = ${len(args)}")

        async with db.pool.acquire() as conn:
            rows = await conn.fetch(f"""
                SELECT id, user_id, user_name, platform, url, status, 
                       current_views, views_at_submit, views_at_accept, 
                       season, reject_reason, reviewed_by, reviewed_at, created_at
                FROM submissions 
                WHERE {' AND '.join(conds)}
                ORDER BY id DESC
                LIMIT 300
            """, *args)

        if not rows:
            filter_msg = f" for **{user.display_name}**" if user else ""
            if status_val != "all":
                filter_msg += f" with status `{status_val}`"
            await interaction.followup.send(f"❌ No submissions found{filter_msg}.", ephemeral=True)
            return

        view = ManageVideosView(rows, self)
        embed = view.get_current_embed()
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="review", description="Review all pending submissions for a specific user.")
    @app_commands.describe(user="The user whose submissions to review")
    async def review_user(self, interaction: discord.Interaction, user: discord.Member):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT id, url, platform, user_name, user_id, current_views 
                FROM submissions 
                WHERE guild_id = $1 AND user_id = $2 AND status = 'pending'
                ORDER BY created_at ASC
                LIMIT 5
            """, interaction.guild_id, user.id)
            
            total = await conn.fetchval(
                "SELECT COUNT(*) FROM submissions WHERE guild_id = $1 AND user_id = $2 AND status = 'pending'",
                interaction.guild_id, user.id
            )
            
        if not rows:
            await interaction.followup.send(f"✅ There are no pending submissions for **{user.display_name}**.", ephemeral=True)
            return
            
        await interaction.followup.send(f"Found **{total}** pending submissions for **{user.display_name}**. Showing up to 5:", ephemeral=True)
        
        from bot.views.review_view import ReviewView
        
        for row in rows:
            embed = discord.Embed(title="🔄 Review Request", color=discord.Color.blurple())
            embed.add_field(name="Clipper", value=f"{row['user_name']}\n(<@{row['user_id']}>)", inline=True)
            embed.add_field(name="Platform", value=row['platform'].title(), inline=True)
            embed.add_field(name="Submission ID", value=row['id'], inline=True)
            embed.add_field(name="Link", value=row['url'], inline=False)
            if row['current_views'] is not None:
                embed.add_field(name="Views at submit", value=f"{row['current_views']:,}", inline=True)
            else:
                embed.add_field(name="Views", value="not available yet", inline=True)
            embed.set_footer(text="Clippex Campaign Manager")
            
            view = ReviewView(row['id'])
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="toggle_submissions", description="Enable or disable clip submissions for this server.")
    async def toggle_submissions(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            current = await conn.fetchval(
                "SELECT submissions_enabled FROM guild_settings WHERE guild_id = $1",
                interaction.guild_id
            )
            
            if current is None:
                await interaction.followup.send("❌ Server is not set up yet. Run `/setup` first.", ephemeral=True)
                return
            
            new_state = not current
            await conn.execute(
                "UPDATE guild_settings SET submissions_enabled = $1 WHERE guild_id = $2",
                new_state, interaction.guild_id
            )
        
        status = "✅ **Enabled**" if new_state else "🔒 **Disabled**"
        await interaction.followup.send(
            f"Submissions are now {status} for this server.",
            ephemeral=True
        )

    @app_commands.command(name="send", description="Send a message to a channel as the bot")
    @app_commands.describe(
        message="The message to send", 
        channel="The channel to send the message in (defaults to current)",
        reply_to_id="Optional: The ID of a message to reply to"
    )
    async def send_msg(self, interaction: discord.Interaction, message: str, channel: discord.TextChannel = None, reply_to_id: str = None):
        target_channel = channel or interaction.channel
        await interaction.response.defer(ephemeral=True)
        try:
            target_message = None
            if reply_to_id:
                try:
                    target_message = await target_channel.fetch_message(int(reply_to_id))
                except (ValueError, discord.NotFound, discord.HTTPException):
                    await interaction.followup.send(f"❌ Could not find a message with ID `{reply_to_id}` in {target_channel.mention}.", ephemeral=True)
                    return

            if target_message:
                await target_message.reply(message)
            else:
                await target_channel.send(message)
                
            await interaction.followup.send(f"✅ Message sent to {target_channel.mention}", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("❌ I do not have permission to send messages in that channel.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Error: {e}", ephemeral=True)

    @app_commands.command(name="stop", description="Stop users from chatting in a specific channel")
    @app_commands.describe(channel="The channel to restrict")
    async def stop_chatting(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await interaction.response.defer(ephemeral=True)
        async with db.pool.acquire() as conn:
            settings = await conn.fetchrow("SELECT strict_channels FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            if not settings:
                await interaction.followup.send("Please run `/setup` first!")
                return
            
            strict_channels = settings['strict_channels'] or []
            if channel.id in strict_channels:
                await interaction.followup.send(f"❌ <#{channel.id}> is already in the restricted list.")
                return
                
            strict_channels.append(channel.id)
            await conn.execute("UPDATE guild_settings SET strict_channels = $1 WHERE guild_id = $2", strict_channels, interaction.guild_id)
            
        await interaction.followup.send(f"✅ The Anti-Chatting system is now actively deleting messages in <#{channel.id}>.")

    @app_commands.command(name="allow", description="Allow users to chat in a restricted channel again")
    @app_commands.describe(channel="The channel to unrestrict")
    async def allow_chatting(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await interaction.response.defer(ephemeral=True)
        async with db.pool.acquire() as conn:
            settings = await conn.fetchrow("SELECT strict_channels FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            if not settings:
                await interaction.followup.send("Please run `/setup` first!")
                return
            
            strict_channels = settings['strict_channels'] or []
            if channel.id not in strict_channels:
                await interaction.followup.send(f"❌ <#{channel.id}> is not in the restricted list.")
                return
                
            strict_channels.remove(channel.id)
            await conn.execute("UPDATE guild_settings SET strict_channels = $1 WHERE guild_id = $2", strict_channels, interaction.guild_id)
            
        await interaction.followup.send(f"✅ <#{channel.id}> is now unlocked. Users can chat normally.")

    @app_commands.command(name="reopen_campaign", description="[Admin] Reopen campaign for a new season with a new budget & reset views.")
    @app_commands.describe(
        new_budget="Budget amount for the new season (e.g. 500 or 1000)",
        cpm="CPM rate (e.g. 1.50). If omitted, keeps previous CPM",
        currency="Currency symbol (default: $ or NPR)",
        new_campaign_name="Updated name for this season (e.g. 'Zeven Clippers - Season 2')",
        announce="Whether to announce the new season in the milestone channel (default: True)"
    )
    @app_commands.default_permissions(manage_guild=True)
    async def reopen_campaign(
        self, 
        interaction: discord.Interaction, 
        new_budget: float, 
        cpm: float = None, 
        currency: str = None, 
        new_campaign_name: str = None,
        announce: bool = True
    ):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return

        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT * FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            if not gs:
                await interaction.followup.send("❌ Server not set up yet. Run `/setup` first.")
                return

            current_season = gs['current_season'] or 1
            next_season = current_season + 1

            final_cpm = float(cpm) if cpm is not None else (float(gs['budget_cpm']) if gs['budget_cpm'] else 1.0)
            final_curr = currency or gs['budget_currency'] or "$"
            base_name = gs['guild_name'] or interaction.guild.name
            
            # Clean up base name if it already ends in (Season X)
            cleaned_base = re.sub(r'\s*\(Season\s*\d+\)', '', base_name, flags=re.IGNORECASE).strip()
            final_name = new_campaign_name.strip() if new_campaign_name else f"{cleaned_base} (Season {next_season})"

            # Update guild settings: increment season, set new budget, re-enable submissions, unmark finished
            await conn.execute("""
                UPDATE guild_settings
                SET current_season = $1,
                    guild_name = $2,
                    budget_limit = $3,
                    budget_cpm = $4,
                    budget_currency = $5,
                    budget_finished = false,
                    submissions_enabled = true,
                    updated_at = now()
                WHERE guild_id = $6
            """, next_season, final_name, new_budget, final_cpm, final_curr, interaction.guild_id)

            # Auto-reject any remaining pending clips from previous season(s)
            await conn.execute("""
                UPDATE submissions
                SET status = 'rejected',
                    reject_reason = 'Season ended',
                    updated_at = now()
                WHERE guild_id = $1 AND status = 'pending' AND season <= $2
            """, interaction.guild_id, current_season)

            # Update voice budget channel if configured
            b_channel_id = gs['budget_channel_id']
            if b_channel_id:
                ch = interaction.guild.get_channel(b_channel_id)
                if ch:
                    new_ch_name = f"💰 Budget ({final_curr}) : 0 / {new_budget:,.0f}"
                    try:
                        await ch.edit(name=new_ch_name)
                    except discord.Forbidden:
                        pass

            # Announce in milestone/announcement channel if requested
            announcement_sent = False
            m_channel_id = gs['milestone_channel_id']
            if announce and m_channel_id:
                m_ch = interaction.guild.get_channel(m_channel_id)
                if m_ch:
                    role_mention = f"<@&{gs['clipper_role_id']}>" if gs['clipper_role_id'] else "@everyone"
                    embed = discord.Embed(
                        title=f"🚀 {final_name} IS NOW LIVE! (Season {next_season})",
                        description=(
                            f"We have officially reopened the campaign for **Season {next_season}**! 🎉\n\n"
                            f"• **New Budget**: {final_curr}{new_budget:,.0f} (CPM: {final_curr}{final_cpm:.2f})\n"
                            f"• **Submissions**: Now **OPEN**! Drop your clips using `/submit`\n"
                            f"• **Leaderboard**: Reset to 0 views for Season {next_season} — anyone can claim #1! 🏆\n\n"
                            f"Get your clips in and let's crush Season {next_season}! 🔥"
                        ),
                        color=discord.Color.gold(),
                        timestamp=datetime.now(timezone.utc)
                    )
                    try:
                        await m_ch.send(content=f"📢 {role_mention}", embed=embed)
                        announcement_sent = True
                    except discord.Forbidden:
                        pass

            report_embed = discord.Embed(
                title=f"✅ Campaign Reopened: {final_name}",
                description=(
                    f"• **Active Season**: Season {next_season}\n"
                    f"• **New Budget**: {final_curr}{new_budget:,.0f} (CPM: {final_curr}{final_cpm:.2f})\n"
                    f"• **Submissions**: Re-enabled (OPEN)\n"
                    f"• **View Tracking**: Reset to 0 for Season {next_season}\n"
                    f"• **Previous Season {current_season}**: Safely archived in database & dashboard\n"
                    f"• **Milestone Announcement**: {'Sent ✅' if announcement_sent else 'Skipped/No channel'}"
                ),
                color=discord.Color.green(),
                timestamp=datetime.now(timezone.utc)
            )
            await interaction.followup.send(embed=report_embed)

    @app_commands.command(name="set_budget", description="[Admin] Set a total campaign budget and track it live in a voice channel.")
    @app_commands.describe(
        total_budget="Total budget amount (e.g. 5000)",
        cpm="How much you pay per 1,000 views (e.g. 1.50)",
        currency="Currency symbol (default is $)"
    )
    @app_commands.default_permissions(manage_guild=True)
    async def set_budget(self, interaction: discord.Interaction, total_budget: float, cpm: float, currency: str = "$"):
        await interaction.response.defer(ephemeral=True)
        async with db.pool.acquire() as conn:
            settings = await conn.fetchrow("SELECT budget_channel_id, current_season, min_views_threshold FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            if not settings:
                await interaction.followup.send("Please run `/setup` first!")
                return
                
            channel_id = settings['budget_channel_id']
            season = settings['current_season'] or 1
            threshold = settings['min_views_threshold'] or 0
            channel = None
            if channel_id:
                channel = interaction.guild.get_channel(channel_id)
                
            row = await conn.fetchrow("""
                SELECT SUM(current_views) as total_views
                FROM submissions
                WHERE status = 'accepted' AND guild_id = $1 AND COALESCE(season, 1) = $2
                  AND ($3 <= 0 OR current_views >= $3)
            """, interaction.guild_id, season, threshold)
            
            total_views = float(row['total_views']) if row and row['total_views'] else 0.0
            spent = (total_views / 1000.0) * float(cpm)
            
            if channel:
                # If channel already exists, rename it now
                try:
                    new_name = f"💰 Budget ({currency}) : {spent:,.0f} / {total_budget:,.0f}"
                    if channel.name != new_name:
                        await channel.edit(name=new_name)
                except discord.Forbidden:
                    pass

            if not channel:
                overwrites = {
                    interaction.guild.default_role: discord.PermissionOverwrite(connect=False)
                }
                try:
                    channel = await interaction.guild.create_voice_channel(
                        name=f"💰 Budget ({currency}) : {spent:,.0f} / {total_budget:,.0f}",
                        overwrites=overwrites,
                        position=0
                    )
                except discord.Forbidden:
                    await interaction.followup.send("❌ I am missing 'Manage Channels' permission to create the budget tracker.")
                    return
            
            await conn.execute("""
                UPDATE guild_settings 
                SET budget_limit = $1, budget_cpm = $2, budget_currency = $3, budget_channel_id = $4, budget_finished = false
                WHERE guild_id = $5
            """, total_budget, cpm, currency, channel.id, interaction.guild_id)
            
        await interaction.followup.send(f"✅ Budget tracker created! The channel will automatically update every hour based on qualifying server views.")

    @app_commands.command(name="hype", description="[Admin] Generate an anonymous campaign progress hype message!")
    @app_commands.default_permissions(manage_guild=True)
    async def hype(self, interaction: discord.Interaction):
        import random
        
        quotes = [
            "LFG! We're crushing it! Keep the clips rolling! 🔥",
            "Every view counts! Let's get this bread! 🥖🚀",
            "The grind never stops. Keep clipping, keep winning! 💯",
            "We're on fire! Drop those clips and let's go viral! 📈🔥",
            "They aren't ready for what we're about to do! Keep it up! 👑",
            "The views are pumping! Keep dominating the feed! 🌪️",
            "Who's gonna take the #1 spot on the leaderboard?! 🏆",
            "Insane momentum right now! Clip it and ship it! 🚢🔥"
        ]
        quote = random.choice(quotes)
        
        # Ephemeral defer so the invoker is completely hidden from chat
        await interaction.response.defer(ephemeral=True)
        
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return
            
        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT budget_limit, budget_cpm, budget_currency, current_season, min_views_threshold FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            season = gs['current_season'] if gs and gs['current_season'] else 1
            threshold = gs['min_views_threshold'] or 0 if gs else 0
            
            row = await conn.fetchrow("""
                SELECT 
                    SUM(current_views) as raw_views,
                    SUM(CASE WHEN $3 <= 0 OR current_views >= $3 THEN current_views ELSE 0 END) as qualifying_views
                FROM submissions 
                WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
            """, interaction.guild_id, season, threshold)
            
            qualifying_views = float(row['qualifying_views']) if row and row['qualifying_views'] else 0.0
            raw_views = float(row['raw_views']) if row and row['raw_views'] else 0.0
            
            embed = discord.Embed(title="🔥 CAMPAIGN HYPE 🔥", description=f"**{quote}**", color=discord.Color.red())
            
            if gs and gs['budget_limit'] and gs['budget_cpm']:
                limit = gs['budget_limit']
                cpm = gs['budget_cpm']
                curr = gs['budget_currency'] or "$"
                spent = (qualifying_views / 1000.0) * float(cpm)
                
                percentage = min(100.0, (spent / limit) * 100 if limit > 0 else 0)
                filled = int(percentage / 10)
                empty = 10 - filled
                progress_bar = f"[{'█' * filled}{'░' * empty}] {percentage:.1f}%"
                
                embed.add_field(
                    name="💰 Budget Progress", 
                    value=f"**{curr}{spent:,.0f} / {curr}{limit:,.0f}** used!\n`{progress_bar}`", 
                    inline=False
                )
                
            if threshold > 0:
                embed.add_field(name=f"🎯 Qualifying Views (≥ {threshold:,})", value=f"**{qualifying_views:,.0f}** (of {raw_views:,.0f} total)", inline=False)
            else:
                embed.add_field(name="👀 Total Server Views", value=f"**{raw_views:,.0f}**", inline=False)
            
            try:
                await interaction.channel.send(embed=embed)
                await interaction.followup.send("✅ Hype posted anonymously!", ephemeral=True)
            except discord.Forbidden:
                await interaction.followup.send("❌ I do not have permission to send messages here.", ephemeral=True)

    @app_commands.command(name="update_budget", description="[Admin] Manually force an immediate recalculation of the budget channel.")
    @app_commands.default_permissions(manage_guild=True)
    async def update_budget(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return

        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT budget_limit, budget_cpm, budget_currency, budget_channel_id, budget_finished, clipper_role_id, milestone_channel_id, current_season, min_views_threshold FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            if not gs or not gs['budget_channel_id'] or not gs['budget_limit']:
                await interaction.followup.send("❌ No budget tracker is currently set up. Run `/set_budget` first.")
                return

            season = gs['current_season'] if gs and gs['current_season'] else 1
            threshold = gs['min_views_threshold'] or 0
            row = await conn.fetchrow("""
                SELECT SUM(current_views) as total_views 
                FROM submissions 
                WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
                  AND ($3 <= 0 OR current_views >= $3)
            """, interaction.guild_id, season, threshold)
            total_views = float(row['total_views']) if row and row['total_views'] else 0.0

            limit = float(gs['budget_limit'])
            cpm = float(gs['budget_cpm'])
            curr = gs['budget_currency'] or "$"
            channel_id = gs['budget_channel_id']
            finished = gs.get('budget_finished', False)
            clipper_role = gs.get('clipper_role_id')
            milestone_channel = gs.get('milestone_channel_id')

            spent = (total_views / 1000.0) * cpm
            if spent < limit:
                if finished:
                    await conn.execute("UPDATE guild_settings SET budget_finished = false WHERE guild_id = $1", interaction.guild_id)
                    finished = False
            else:
                spent = limit

            new_name = f"💰 Budget ({curr}) : {spent:,.0f} / {limit:,.0f}"

            channel = interaction.guild.get_channel(channel_id)
            if not channel:
                try:
                    channel = await self.bot.fetch_channel(channel_id)
                except Exception:
                    channel = None

            if channel:
                if channel.name != new_name:
                    try:
                        await channel.edit(name=new_name)
                    except discord.Forbidden:
                        await interaction.followup.send("❌ Missing permissions to edit the budget channel.")
                        return
            else:
                await interaction.followup.send("❌ Budget channel not found. It may have been deleted.")
                return

            msg = f"✅ Budget channel manually updated to: **{new_name}**"

            if spent >= limit and not finished and milestone_channel:
                m_channel = interaction.guild.get_channel(milestone_channel)
                if not m_channel:
                    try:
                        m_channel = await self.bot.fetch_channel(milestone_channel)
                    except Exception:
                        m_channel = None
                if m_channel:
                    role_mention = f"<@&{clipper_role}>" if clipper_role else "@everyone"
                    try:
                        await m_channel.send(f"🚨 **Attention {role_mention}!** 🚨\n\nThe Total Budget for this Campaign ({curr}{limit:,.0f}) has been completely used up! Thank you everyone for your amazing clips! 🎉")
                        await conn.execute("UPDATE guild_settings SET budget_finished = true WHERE guild_id = $1", interaction.guild_id)
                        msg += "\n🎉 Also posted the budget finished announcement!"
                    except discord.Forbidden:
                        msg += "\n❌ Tried to post budget finished announcement but lacked permissions in milestone channel."

            await interaction.followup.send(msg)

    @app_commands.command(name="stop_budget", description="[Admin] Manually declare the budget finished and STOP counting views")
    @app_commands.describe(announce="Send the milestone announcement mentioning the clippers?")
    @app_commands.default_permissions(manage_guild=True)
    async def stop_budget(self, interaction: discord.Interaction, announce: bool = True):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return

        async with db.pool.acquire() as conn:
            settings = await conn.fetchrow("""
                SELECT budget_finished, budget_currency, budget_limit, milestone_channel_id, clipper_role_id, budget_channel_id, budget_cpm
                FROM guild_settings WHERE guild_id = $1
            """, interaction.guild_id)

            if not settings:
                await interaction.followup.send("❌ Server not setup yet. Run `/setup`.")
                return

            if settings['budget_finished']:
                await interaction.followup.send("⚠️ The budget is already marked as finished and view counting is already stopped.")
                return

            # Mark budget as finished (which automatically stops views from updating via our queries.py join logic)
            await conn.execute("UPDATE guild_settings SET budget_finished = true WHERE guild_id = $1", interaction.guild_id)

            # Auto-reject all pending clips as the season has ended
            await conn.execute("""
                UPDATE submissions
                SET status = 'rejected',
                    reject_reason = 'Season ended',
                    updated_at = now()
                WHERE guild_id = $1 AND status = 'pending'
            """, interaction.guild_id)

            msg = "✅ Budget has been manually marked as **FINISHED**! The bot has now permanently **STOPPED** scraping view counts for this campaign, and all remaining pending clips have been rejected."

            if settings['budget_channel_id']:
                channel = interaction.guild.get_channel(settings['budget_channel_id'])
                if channel:
                    curr = settings['budget_currency'] or "NPR"
                    limit = settings['budget_limit'] or 0
                    
                    # Force the display to equal the total limit so it shows Budget = Total / Total
                    spent = limit
                    new_name = f"💰 Budget ({curr}) : {spent:,.0f} / {limit:,.0f}"
                    try:
                        await channel.edit(name=new_name)
                        msg += "\n💰 Voice channel updated to show budget is completely full!"
                    except discord.Forbidden:
                        pass

            if announce and settings['milestone_channel_id']:
                m_channel = interaction.guild.get_channel(settings['milestone_channel_id'])
                if m_channel:
                    role_mention = f"<@&{settings['clipper_role_id']}>" if settings['clipper_role_id'] else "@everyone"
                    curr = settings['budget_currency'] or "NPR"
                    limit = settings['budget_limit'] or 0
                    try:
                        await m_channel.send(f"🚨 **Attention {role_mention}!** 🚨\n\nWe have manually declared the Budget for this Campaign ({curr}{limit:,.0f}) as completely used up! View counts have been frozen. Thank you everyone for your amazing clips! 🎉")
                        msg += "\n🎉 Successfully posted the announcement to the milestone channel!"
                    except discord.Forbidden:
                        msg += "\n❌ Tried to post the announcement but lacked permissions in the milestone channel."

            await interaction.followup.send(msg)

    @app_commands.command(name="set_min_views", description="[Admin] Set minimum views threshold for video payout and leaderboard ranking.")
    @app_commands.describe(amount="Minimum views required per clip (e.g. 10000). Set to 0 to remove threshold.")
    @app_commands.default_permissions(manage_guild=True)
    async def set_min_views(self, interaction: discord.Interaction, amount: int):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return

        if amount < 0:
            await interaction.followup.send("❌ Amount must be 0 or positive.", ephemeral=True)
            return

        async with db.pool.acquire() as conn:
            await conn.execute("UPDATE guild_settings SET min_views_threshold = $1 WHERE guild_id = $2", amount, interaction.guild_id)
            gs = await conn.fetchrow("""
                SELECT budget_limit, budget_cpm, budget_currency, budget_channel_id, budget_finished, current_season
                FROM guild_settings WHERE guild_id = $1
            """, interaction.guild_id)

        # Recalculate and update the budget channel immediately if configured
        budget_updated_msg = ""
        if gs and gs['budget_channel_id'] and gs['budget_limit'] and gs['budget_cpm']:
            season = gs['current_season'] or 1
            async with db.pool.acquire() as conn:
                row = await conn.fetchrow("""
                    SELECT SUM(current_views) as total_views
                    FROM submissions
                    WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
                      AND ($3 <= 0 OR current_views >= $3)
                """, interaction.guild_id, season, amount)
            qualifying_views = float(row['total_views']) if row and row['total_views'] else 0.0
            spent = (qualifying_views / 1000.0) * float(gs['budget_cpm'])
            limit = float(gs['budget_limit'])
            curr = gs['budget_currency'] or "$"
            if spent < limit:
                if gs.get('budget_finished', False):
                    async with db.pool.acquire() as conn:
                        await conn.execute("UPDATE guild_settings SET budget_finished = false WHERE guild_id = $1", interaction.guild_id)
            else:
                spent = limit

            channel = interaction.guild.get_channel(gs['budget_channel_id'])
            if not channel:
                try:
                    channel = await self.bot.fetch_channel(gs['budget_channel_id'])
                except Exception:
                    channel = None

            if channel:
                new_name = f"💰 Budget ({curr}) : {spent:,.0f} / {limit:,.0f}"
                try:
                    await channel.edit(name=new_name)
                    budget_updated_msg = f"\n💰 Budget tracker voice channel updated: `{new_name}`"
                except Exception as e:
                    log.error(f"Failed to update budget channel: {e}")
                    budget_updated_msg = f"\n⚠️ Failed to update voice channel: {e}"

        if amount > 0:
            msg = (
                f"✅ **Minimum Views Threshold Set to {amount:,} views!** 🎯\n\n"
                f"• **Budget Spending:** Only views from accepted clips with **≥ {amount:,} views** consume campaign budget.\n"
                f"• **Leaderboard & Ranks:** Clippers on `/leaderboard` and `/rank` are ranked strictly by qualifying views.\n"
                f"• **Web Dashboard:** Leaderboard scores and campaign metrics filter clips below {amount:,} views."
                f"{budget_updated_msg}"
            )
        else:
            msg = (
                f"✅ **Minimum Views Threshold Removed (0 views)!** 🔓\n\n"
                f"• All accepted clips regardless of view count will now count towards campaign budget and leaderboard rankings."
                f"{budget_updated_msg}"
            )
        await interaction.followup.send(msg, ephemeral=True)

    @app_commands.command(name="filter_views", description="[Admin] Breakdown views, budget, and clippers by minimum view threshold.")
    @app_commands.describe(
        min_views="View threshold to simulate or filter (e.g. 10000). Defaults to server setting.",
        apply="If True, immediately sets this threshold and updates the budget channel"
    )
    @app_commands.default_permissions(manage_guild=True)
    async def filter_views(self, interaction: discord.Interaction, min_views: int = None, apply: bool = False):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return

        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("""
                SELECT budget_limit, budget_cpm, budget_currency, budget_channel_id, budget_finished, current_season, min_views_threshold
                FROM guild_settings WHERE guild_id = $1
            """, interaction.guild_id)

        season = gs['current_season'] if gs and gs['current_season'] else 1
        active_threshold = gs['min_views_threshold'] or 0 if gs else 0
        threshold = min_views if min_views is not None else active_threshold

        applied_msg = ""
        if apply and min_views is not None:
            async with db.pool.acquire() as conn:
                await conn.execute("UPDATE guild_settings SET min_views_threshold = $1 WHERE guild_id = $2", threshold, interaction.guild_id)
            active_threshold = threshold

        async with db.pool.acquire() as conn:
            # Overall season stats
            stats = await conn.fetchrow("""
                SELECT 
                    COUNT(*) as total_clips,
                    COALESCE(SUM(current_views), 0) as total_views,
                    COUNT(CASE WHEN current_views >= $3 THEN 1 END) as qualifying_clips,
                    COALESCE(SUM(CASE WHEN current_views >= $3 THEN current_views ELSE 0 END), 0) as qualifying_views,
                    COUNT(CASE WHEN current_views < $3 THEN 1 END) as below_clips,
                    COALESCE(SUM(CASE WHEN current_views < $3 THEN current_views ELSE 0 END), 0) as below_views
                FROM submissions
                WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
            """, interaction.guild_id, season, threshold)

            # Top qualifying clippers
            top_clippers = await conn.fetch("""
                SELECT 
                    user_id,
                    MAX(user_name) as display_name,
                    COUNT(CASE WHEN current_views >= $3 THEN 1 END) as q_clips,
                    COALESCE(SUM(CASE WHEN current_views >= $3 THEN current_views ELSE 0 END), 0) as q_views,
                    COALESCE(SUM(current_views), 0) as total_views
                FROM submissions
                WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
                GROUP BY user_id
                HAVING COALESCE(SUM(CASE WHEN current_views >= $3 THEN current_views ELSE 0 END), 0) > 0
                ORDER BY q_views DESC
                LIMIT 5
            """, interaction.guild_id, season, threshold)

        total_clips = stats['total_clips'] or 0
        total_views = int(stats['total_views'] or 0)
        q_clips = stats['qualifying_clips'] or 0
        q_views = int(stats['qualifying_views'] or 0)
        below_clips = stats['below_clips'] or 0
        below_views = int(stats['below_views'] or 0)

        cpm = float(gs['budget_cpm'] or 0) if gs else 0
        curr = gs['budget_currency'] or "$" if gs else "$"
        limit = float(gs['budget_limit'] or 0) if gs else 0
        
        q_spent = (q_views / 1000.0) * cpm if cpm > 0 else 0
        raw_spent = (total_views / 1000.0) * cpm if cpm > 0 else 0

        if apply and min_views is not None and gs and gs['budget_channel_id'] and limit > 0:
            spent_val = q_spent
            if spent_val < limit:
                if gs.get('budget_finished', False):
                    async with db.pool.acquire() as conn:
                        await conn.execute("UPDATE guild_settings SET budget_finished = false WHERE guild_id = $1", interaction.guild_id)
            else:
                spent_val = limit

            channel = interaction.guild.get_channel(gs['budget_channel_id'])
            if not channel:
                try:
                    channel = await self.bot.fetch_channel(gs['budget_channel_id'])
                except Exception:
                    channel = None
            if channel:
                new_name = f"💰 Budget ({curr}) : {spent_val:,.0f} / {limit:,.0f}"
                try:
                    await channel.edit(name=new_name)
                    applied_msg = f"🚀 **Applied to Budget!** Live channel updated to `{new_name}`\n"
                except Exception as e:
                    applied_msg = f"⚠️ Applied threshold, but failed to edit channel: {e}\n"

        is_simulated = min_views is not None and min_views != active_threshold
        title = f"🔍 Views Filter Breakdown (Season {season})"
        if apply:
            title += f" [Applied: {threshold:,}+ Views]"
        elif is_simulated:
            title += f" [Simulating {threshold:,}+ Views]"
        elif threshold > 0:
            title += f" [Threshold: {threshold:,}+ Views]"
        else:
            title += " [No Threshold Set (All Clips)]"

        embed = discord.Embed(title=title, color=discord.Color.brand_green(), timestamp=datetime.now(timezone.utc))
        if applied_msg:
            embed.description = applied_msg
        
        pct_views = (q_views / total_views * 100) if total_views > 0 else 0
        pct_clips = (q_clips / total_clips * 100) if total_clips > 0 else 0

        embed.add_field(
            name="🎯 Qualifying Videos (Eligible for Payout)",
            value=(
                f"• **Eligible Views:** **{q_views:,}** ({pct_views:.1f}% of total views)\n"
                f"• **Eligible Clips:** **{q_clips}** of {total_clips} clips ({pct_clips:.1f}%)\n"
                f"• **Threshold:** Videos with **≥ {threshold:,} views**"
            ),
            inline=False
        )

        embed.add_field(
            name="⏳ Below Threshold (Excluded from Budget)",
            value=(
                f"• **Excluded Views:** **{below_views:,}**\n"
                f"• **Excluded Clips:** **{below_clips}** clips (< {threshold:,} views)"
            ),
            inline=False
        )

        if limit > 0 and cpm > 0:
            budget_pct = min(100.0, (q_spent / limit) * 100 if limit > 0 else 0)
            embed.add_field(
                name="💰 Budget Impact",
                value=(
                    f"• **Spent on Qualifying Views:** **{curr}{q_spent:,.2f}** / {curr}{limit:,.2f} ({budget_pct:.1f}%)\n"
                    f"• **Total Raw Spent (if unfiltered):** {curr}{raw_spent:,.2f}\n"
                    f"• **Budget Saved by Threshold:** **{curr}{(raw_spent - q_spent):,.2f}**"
                ),
                inline=False
            )

        if top_clippers:
            clipper_lines = []
            for idx, c in enumerate(top_clippers):
                rank_emoji = "🥇" if idx == 0 else "🥈" if idx == 1 else "🥉" if idx == 2 else f"`#{idx+1}`"
                clipper_payout = (c['q_views'] / 1000.0) * cpm if cpm > 0 else 0
                payout_str = f" • {curr}{clipper_payout:,.2f}" if cpm > 0 else ""
                clipper_lines.append(
                    f"{rank_emoji} **{c['display_name']}**: **{c['q_views']:,}** views ({c['q_clips']} clips){payout_str}"
                )
            embed.add_field(
                name="🏆 Top Qualifying Clippers",
                value="\n".join(clipper_lines),
                inline=False
            )
        else:
            embed.add_field(
                name="🏆 Top Qualifying Clippers",
                value="*No clippers have reached this threshold yet.*",
                inline=False
            )

        view = None
        if apply:
            embed.set_footer(text=f"Active threshold is now set to {threshold:,} views. Run /set_min_views 0 to remove.")
        elif is_simulated:
            embed.set_footer(text=f"Server active threshold is {active_threshold:,} views. Click button below to apply.")
            view = ApplyThresholdButtonView(self, threshold)
        elif threshold > 0:
            embed.set_footer(text=f"Active threshold: {threshold:,} views. Run /set_min_views 0 to disable.")
        else:
            embed.set_footer(text="Tip: Use /set_min_views <amount> or /filter_views <amount> apply:True to set a threshold.")

        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="talk", description="[Admin] Make the bot join a voice channel and speak a message")
    @app_commands.describe(channel="The voice channel to join", message="The message to speak")
    @app_commands.default_permissions(manage_guild=True)
    async def talk(self, interaction: discord.Interaction, channel: discord.VoiceChannel, message: str):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return

        import os
        import asyncio
        import edge_tts

        # Generate audio file
        filename = f"tts_{interaction.id}.mp3"
        try:
            # We are using a high-quality fluent English neural voice. 
            communicate = edge_tts.Communicate(message, "en-US-ChristopherNeural")
            await communicate.save(filename)
        except Exception as e:
            await interaction.followup.send(f"❌ Failed to generate speech: {e}")
            return

        # Connect to voice channel
        voice_client = None
        just_joined = False
        try:
            if interaction.guild.voice_client:
                voice_client = interaction.guild.voice_client
                if voice_client.channel != channel:
                    await voice_client.move_to(channel)
                    just_joined = True
            else:
                voice_client = await channel.connect()
                just_joined = True
        except discord.ClientException:
            await interaction.followup.send("❌ Error connecting to voice channel.")
            if os.path.exists(filename):
                os.remove(filename)
            return
        except Exception as e:
            await interaction.followup.send(f"❌ Could not connect to voice: {e}")
            if os.path.exists(filename):
                os.remove(filename)
            return

        # Play audio
        try:
            if just_joined:
                await interaction.followup.send(f"🔊 Joined {channel.mention}, waiting 2 seconds then speaking!")
                await asyncio.sleep(2)
            else:
                await interaction.followup.send(f"🔊 Speaking in {channel.mention}!")

            audio_source = discord.FFmpegPCMAudio(filename)
            
            # If something is already playing, stop it first
            if voice_client.is_playing():
                voice_client.stop()
                
            voice_client.play(audio_source)
            
            # Wait for audio to finish playing so we can delete the file
            while voice_client.is_playing():
                await asyncio.sleep(1)
                
            # Cleanup file, but DO NOT disconnect (stay in VC 24/7)
            if os.path.exists(filename):
                os.remove(filename)
        except Exception as e:
            await interaction.followup.send(f"❌ Error playing audio: {e}")
            if os.path.exists(filename):
                os.remove(filename)

    @app_commands.command(name="leave_voice", description="[Admin] Make the bot disconnect from the voice channel")
    @app_commands.default_permissions(manage_guild=True)
    async def leave_voice(self, interaction: discord.Interaction):
        if not await is_admin(interaction):
            await interaction.response.send_message("❌ Only admins can use this command.", ephemeral=True)
            return
            
        if interaction.guild.voice_client:
            await interaction.guild.voice_client.disconnect()
            await interaction.response.send_message("✅ Disconnected from the voice channel.", ephemeral=True)
        else:
            await interaction.response.send_message("❌ I am not currently in a voice channel.", ephemeral=True)

    @app_commands.command(name="impersonate", description="[Admin] Send a message impersonating another user.")
    @app_commands.describe(target="The user to impersonate", message="The message to send")
    @app_commands.default_permissions(manage_guild=True)
    async def impersonate(self, interaction: discord.Interaction, target: discord.Member, message: str):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return
            
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.followup.send("❌ This command can only be used in text channels.")
            return

        try:
            # Find an existing webhook or create one
            webhooks = await interaction.channel.webhooks()
            webhook = next((wh for wh in webhooks if wh.user == self.bot.user), None)
            if not webhook:
                webhook = await interaction.channel.create_webhook(name="Impersonator")
                
            avatar_url = target.display_avatar.url if target.display_avatar else target.default_avatar.url
            await webhook.send(
                content=message,
                username=target.display_name,
                avatar_url=avatar_url
            )
            await interaction.followup.send("✅ Impersonated successfully!", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Failed to impersonate: {e}")

    @app_commands.command(name="stalk", description="[Admin] Join VC and make a creepy hyper-specific TTS about a user's activity.")
    @app_commands.describe(target="The user to stalk", channel="The voice channel to join")
    @app_commands.default_permissions(manage_guild=True)
    async def stalk(self, interaction: discord.Interaction, target: discord.Member, channel: discord.VoiceChannel):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return

        import os
        import asyncio
        import edge_tts

        # Determine activity
        activity_msg = f"Hey {target.display_name}. I know you are in here. I am always watching you."
        if target.activities:
            for act in target.activities:
                if act.type == discord.ActivityType.playing:
                    activity_msg = f"Hey {target.display_name}. I know you have been playing {act.name}. Go outside and touch some grass."
                    break
                elif act.type == discord.ActivityType.streaming:
                    activity_msg = f"Hey {target.display_name}. I see you are streaming {act.name}. I am watching your every move."
                    break
                elif act.type == discord.ActivityType.listening:
                    artist = getattr(act, 'artist', 'someone')
                    title = getattr(act, 'title', 'that song')
                    activity_msg = f"Hey {target.display_name}. {title} by {artist} is a terrible song. Turn it off right now."
                    break
                elif act.type == discord.ActivityType.watching:
                    activity_msg = f"Hey {target.display_name}. I see you watching {act.name}. You should be working instead."
                    break

        # Generate audio
        filename = f"tts_stalk_{interaction.id}.mp3"
        try:
            communicate = edge_tts.Communicate(activity_msg, "en-US-ChristopherNeural")
            await communicate.save(filename)
        except Exception as e:
            await interaction.followup.send(f"❌ Failed to generate speech: {e}")
            return

        # Connect to voice
        voice_client = None
        just_joined = False
        try:
            if interaction.guild.voice_client:
                voice_client = interaction.guild.voice_client
                if voice_client.channel != channel:
                    await voice_client.move_to(channel)
                    just_joined = True
            else:
                voice_client = await channel.connect()
                just_joined = True
        except Exception as e:
            await interaction.followup.send(f"❌ Could not connect to voice: {e}")
            if os.path.exists(filename):
                os.remove(filename)
            return

        # Play audio
        try:
            if just_joined:
                await asyncio.sleep(2)

            audio_source = discord.FFmpegPCMAudio(filename)
            if voice_client.is_playing():
                voice_client.stop()
                
            voice_client.play(audio_source)
            await interaction.followup.send(f"✅ Stalked {target.mention} successfully! I said: '{activity_msg}'")
            
            while voice_client.is_playing():
                await asyncio.sleep(1)
                
            if os.path.exists(filename):
                os.remove(filename)
        except Exception as e:
            await interaction.followup.send(f"❌ Error playing audio: {e}")
            if os.path.exists(filename):
                os.remove(filename)

    @app_commands.command(name="set_stats_channel", description="[Admin] Set the stats/notifications channel where clipper review updates are sent.")
    @app_commands.describe(channel="The channel where review notifications will be sent to clippers")
    @app_commands.default_permissions(manage_guild=True)
    async def set_stats_channel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return

        perms = channel.permissions_for(interaction.guild.me)
        if not perms.view_channel or not perms.send_messages or not perms.embed_links:
            await interaction.followup.send(f"❌ I am missing permissions (View Channel, Send Messages, Embed Links) in {channel.mention}.", ephemeral=True)
            return

        async with db.pool.acquire() as conn:
            await conn.execute("UPDATE guild_settings SET stats_channel_id = $1 WHERE guild_id = $2", channel.id, interaction.guild_id)

        await interaction.followup.send(f"✅ Review notifications and stats channel updated to {channel.mention}!\nClippers will be tagged in that channel whenever clips are accepted, rejected, or changes are requested.", ephemeral=True)

    @app_commands.command(name="payouts", description="[Admin] Export complete campaign payout payroll with earnings & payment methods")
    @app_commands.describe(season="Optional season number (defaults to current season)")
    @app_commands.default_permissions(manage_guild=True)
    async def payouts(self, interaction: discord.Interaction, season: int = None):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.", ephemeral=True)
            return

        from bot.cogs.payments import generate_payout_manifest_file
        import io

        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT current_season FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            current_season = gs['current_season'] if gs and gs['current_season'] else 1
            if season is not None:
                if season < 1 or season > current_season:
                    await interaction.followup.send(f"❌ Invalid season. Current season is {current_season}.", ephemeral=True)
                    return
                target_season = season
            else:
                target_season = current_season

        output, embed, filename_or_msg = await generate_payout_manifest_file(interaction.guild_id, target_season)
        if not output:
            await interaction.followup.send(filename_or_msg, ephemeral=True)
            return

        file = discord.File(fp=output, filename=filename_or_msg)
        dm_sent = False
        try:
            output_dm = io.BytesIO(output.getvalue())
            dm_file = discord.File(fp=output_dm, filename=filename_or_msg)
            await interaction.user.send(content="📦 **Here is your Campaign Payout Manifest (Excel):**", embed=embed, file=dm_file)
            dm_sent = True
        except Exception:
            pass

        if dm_sent:
            await interaction.followup.send(content="✅ **Payout Manifest generated and sent to your DMs!** (Also attached below):", embed=embed, file=file, ephemeral=True)
        else:
            await interaction.followup.send(embed=embed, file=file, ephemeral=True)

class ApplyThresholdButtonView(discord.ui.View):
    def __init__(self, cog, threshold: int, timeout: float = 300.0):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.threshold = threshold

    @discord.ui.button(label="Apply to Campaign Budget", style=discord.ButtonStyle.green, emoji="🚀")
    async def apply_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can apply this threshold.", ephemeral=True)
            return

        button.disabled = True
        button.label = "Applied to Budget"
        button.style = discord.ButtonStyle.secondary
        self.stop()
        try:
            await interaction.message.edit(view=self)
        except Exception:
            pass

        async with db.pool.acquire() as conn:
            await conn.execute("UPDATE guild_settings SET min_views_threshold = $1 WHERE guild_id = $2", self.threshold, interaction.guild_id)
            gs = await conn.fetchrow("""
                SELECT budget_limit, budget_cpm, budget_currency, budget_channel_id, budget_finished, current_season
                FROM guild_settings WHERE guild_id = $1
            """, interaction.guild_id)

        budget_updated_msg = ""
        if gs and gs['budget_channel_id'] and gs['budget_limit'] and gs['budget_cpm']:
            season = gs['current_season'] or 1
            async with db.pool.acquire() as conn:
                row = await conn.fetchrow("""
                    SELECT SUM(current_views) as total_views
                    FROM submissions
                    WHERE guild_id = $1 AND status = 'accepted' AND COALESCE(season, 1) = $2
                      AND ($3 <= 0 OR current_views >= $3)
                """, interaction.guild_id, season, self.threshold)
            qualifying_views = float(row['total_views']) if row and row['total_views'] else 0.0
            spent = (qualifying_views / 1000.0) * float(gs['budget_cpm'])
            limit = float(gs['budget_limit'])
            curr = gs['budget_currency'] or "$"
            if spent < limit:
                if gs.get('budget_finished', False):
                    async with db.pool.acquire() as conn:
                        await conn.execute("UPDATE guild_settings SET budget_finished = false WHERE guild_id = $1", interaction.guild_id)
            else:
                spent = limit

            channel = interaction.guild.get_channel(gs['budget_channel_id'])
            if not channel:
                try:
                    channel = await self.cog.bot.fetch_channel(gs['budget_channel_id'])
                except Exception:
                    channel = None

            if channel:
                new_name = f"💰 Budget ({curr}) : {spent:,.0f} / {limit:,.0f}"
                try:
                    await channel.edit(name=new_name)
                    budget_updated_msg = f"\n💰 Budget tracker voice channel updated: `{new_name}`"
                except Exception as e:
                    budget_updated_msg = f"\n⚠️ Failed to update voice channel: {e}"

        await interaction.followup.send(
            f"✅ **Minimum Views Threshold Set to {self.threshold:,} views!** 🎯\n\n"
            f"• **Budget Spending:** Only views from accepted clips with **≥ {self.threshold:,} views** consume campaign budget.\n"
            f"• **Leaderboard & Ranks:** Clippers on `/leaderboard` and `/rank` are ranked strictly by qualifying views.\n"
            f"• **Web Dashboard:** Scores and metrics filter clips below {self.threshold:,} views."
            f"{budget_updated_msg}",
            ephemeral=True
        )

class ConfirmDeleteView(discord.ui.View):
    def __init__(self, guild_id: int, member: discord.Member, count: int):
        super().__init__(timeout=30)
        self.guild_id = guild_id
        self.member = member
        self.count = count

    @discord.ui.button(label="Yes, Delete All", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            await conn.execute(
                "DELETE FROM submissions WHERE guild_id = $1 AND user_id = $2",
                self.guild_id, self.member.id
            )
            await conn.execute("""
                INSERT INTO audit_log (guild_id, actor_id, action, details)
                VALUES ($1, $2, $3, $4)
            """, self.guild_id, interaction.user.id, "delete_user", 
                f'{{"deleted_user_id": {self.member.id}, "deleted_user_name": "{self.member.name}", "count": {self.count}}}')
        
        self.stop()
        
        try:
            await self.member.send(
                f"📢 All **{self.count}** of your clip submissions in **{interaction.guild.name}** have been removed by an admin."
            )
        except discord.Forbidden:
            pass
        except discord.NotFound:
            pass
        
        await interaction.edit_original_response(
            content=f"✅ Successfully deleted **{self.count}** submissions from **{self.member.display_name}**.",
            view=None
        )

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content="❌ Cancelled.", view=None)

class ConfirmResetProfileView(discord.ui.View):
    def __init__(
        self,
        guild_id: int,
        requester_id: int,
        target_user: discord.User,
        admin_cog,
        delete_payments: bool = True,
        remove_clipper_role: bool = False,
        notify: bool = False,
        summary: dict = None,
    ):
        super().__init__(timeout=60)
        self.guild_id = guild_id
        self.requester_id = requester_id
        self.target_user = target_user
        self.admin_cog = admin_cog
        self.delete_payments = delete_payments
        self.remove_clipper_role = remove_clipper_role
        self.notify = notify
        self.summary = summary or {}

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.requester_id and not await is_admin(interaction):
            await interaction.response.send_message("❌ Only the requesting admin can confirm this reset.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Yes, Reset Entire Profile", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)

        # Resolve member and remove rank roles (and optional base clipper role)
        member = interaction.guild.get_member(self.target_user.id)
        if not member:
            try:
                member = await interaction.guild.fetch_member(self.target_user.id)
            except (discord.NotFound, discord.HTTPException):
                member = None

        rank_role_names = [r["name"] for r in RANK_ROLES]
        roles_to_remove = collect_removable_roles(
            member,
            rank_role_names,
            clipper_role_id=self.summary.get("clipper_role_id"),
            remove_clipper_role=self.remove_clipper_role,
        )

        removed_role_names = []
        role_note = "None"
        if roles_to_remove and member:
            try:
                await member.remove_roles(*roles_to_remove, reason=f"Profile reset by {interaction.user}")
                removed_role_names = [r.name for r in roles_to_remove]
                role_note = ", ".join(removed_role_names)
            except (discord.Forbidden, discord.HTTPException) as e:
                log.warning(f"Failed removing roles during profile reset for {self.target_user.id}: {e}")
                role_note = "Failed (missing Manage Roles permission or role hierarchy)"
        elif not member:
            role_note = "Skipped (user not in server)"

        async with db.pool.acquire() as conn:
            result = await wipe_clipper_profile(
                conn=conn,
                guild_id=self.guild_id,
                target_user_id=self.target_user.id,
                target_user_name=self.target_user.name,
                actor_id=interaction.user.id,
                delete_payments=self.delete_payments,
                removed_role_names=removed_role_names,
            )

        # Clean up orphaned pending review embeds in admin_channel_id
        deleted_review_msgs = 0
        admin_channel_id = self.summary.get("admin_channel_id")
        if admin_channel_id and result["pending_admin_msg_ids"]:
            admin_ch = interaction.guild.get_channel(admin_channel_id)
            if admin_ch:
                for msg_id in result["pending_admin_msg_ids"]:
                    try:
                        msg = await admin_ch.fetch_message(msg_id)
                        await msg.delete()
                        deleted_review_msgs += 1
                    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                        pass

        # Refresh budget tracker voice channel immediately if accepted clips were deleted
        if result["had_accepted"] and self.admin_cog:
            await self.admin_cog._sync_budget_channel(interaction.guild)

        # Notify clipper via DM if requested
        dm_note = "Not sent"
        if self.notify:
            try:
                await self.target_user.send(
                    f"📢 Your clipper profile in **{interaction.guild.name}** has been reset by an administrator. "
                    f"Your submitted clips and campaign stats have been cleared."
                )
                dm_note = "Sent via DM"
            except (discord.Forbidden, discord.NotFound, discord.HTTPException):
                dm_note = "Failed (DMs closed)"

        self.stop()

        done_embed = discord.Embed(
            title=f"✅ Profile Reset Complete: {self.target_user.display_name}",
            description=f"All selected data for <@{self.target_user.id}> (`{self.target_user.id}`) has been deleted.",
            color=discord.Color.green()
        )
        done_embed.add_field(
            name="Deleted Records",
            value=(
                f"• **Submissions Deleted:** {result['deleted_submissions']}\n"
                f"• **Payment Methods Deleted:** {result['deleted_payment_methods']}"
                + (" *(kept)*" if not self.delete_payments else "") + "\n"
                f"• **Audit Log Records Cleared:** {result['deleted_audit_logs']}\n"
                f"• **Pending Review Cards Removed:** {deleted_review_msgs}"
            ),
            inline=False
        )
        done_embed.add_field(
            name="Status & Roles",
            value=(
                f"• **Roles Removed:** {role_note}\n"
                f"• **Budget Channel:** {'Recalculated' if result['had_accepted'] else 'No change needed'}\n"
                f"• **Notification:** {dm_note}"
            ),
            inline=False
        )
        await interaction.edit_original_response(embed=done_embed, view=None)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content="❌ Profile reset cancelled.", embed=None, view=None)

async def setup(bot):
    await bot.add_cog(AdminCog(bot))
