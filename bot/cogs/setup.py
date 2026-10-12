import asyncio
import logging
from datetime import datetime, timezone
import discord
from discord import app_commands
from discord.ext import commands
from bot.db import db

log = logging.getLogger("clippex.broadcast")

def format_duration(seconds: float) -> str:
    s = int(seconds)
    if s < 60:
        return f"{s}s"
    m = s // 60
    s = s % 60
    if m < 60:
        return f"{m}m {s}s"
    h = m // 60
    m = m % 60
    return f"{h}h {m}m"

def make_progress_bar(current: int, total: int, length: int = 14) -> str:
    if total <= 0:
        return "░" * length
    frac = min(max(current / total, 0.0), 1.0)
    filled = int(frac * length)
    return "█" * filled + "░" * (length - filled)

class BroadcastTracker:
    def __init__(self, message, total, campaign_name, target_role_name, hub_name):
        self.message = message
        self.total = total
        self.campaign_name = campaign_name
        self.target_role_name = target_role_name
        self.hub_name = hub_name
        self.sent = 0
        self.failed = 0
        self.recent = []
        self.start_time = datetime.now(timezone.utc)
        self.last_edit = 0.0

    def add_result(self, member_name: str, success: bool, reason: str = ""):
        if success:
            self.sent += 1
            tag = "✅ Sent"
        else:
            self.failed += 1
            tag = f"🚫 {reason}" if reason else "🚫 Closed"
        
        self.recent.append(f"• **{member_name}** ({tag})")
        if len(self.recent) > 5:
            self.recent.pop(0)

    def build_embed(self, finished: bool = False):
        current = self.sent + self.failed
        percent = (current / self.total * 100) if self.total > 0 else 0
        bar = make_progress_bar(current, self.total, length=14)

        elapsed = datetime.now(timezone.utc) - self.start_time
        elapsed_str = format_duration(elapsed.total_seconds())

        if current > 0 and not finished:
            avg_per_item = elapsed.total_seconds() / current
            remaining_sec = avg_per_item * (self.total - current)
            remaining_str = format_duration(remaining_sec)
        else:
            remaining_str = "Done" if finished else "Estimating..."

        embed = discord.Embed(
            title=f"📡 Broadcast Live Tracker: {self.campaign_name}",
            color=discord.Color.green() if finished else discord.Color.blue(),
            timestamp=datetime.now(timezone.utc)
        )
        embed.description = (
            f"**Status**: {'✅ **Completed!**' if finished else '🟢 **Broadcasting Live...**'}\n"
            f"**Hub**: {self.hub_name} (`@{self.target_role_name}`)\n\n"
            f"`[{bar}]` **{current:,} / {self.total:,}** ({percent:.1f}%)\n"
        )

        embed.add_field(name="Delivered DMs", value=f"✅ **{self.sent:,}**", inline=True)
        embed.add_field(name="Skipped (Closed)", value=f"🚫 **{self.failed:,}**", inline=True)
        embed.add_field(name="Elapsed / Est. Left", value=f"⏱️ {elapsed_str} / {remaining_str}", inline=True)

        if self.recent:
            embed.add_field(
                name="Recent Live Activity",
                value="\n".join(self.recent[-5:]),
                inline=False
            )

        embed.set_footer(text="Updates live every ~5 seconds • Clippex Manager")
        return embed

    async def update(self, force: bool = False):
        now = asyncio.get_event_loop().time()
        if not force and (now - self.last_edit < 5.0):
            return
        if not self.message:
            return
        try:
            self.last_edit = now
            await self.message.edit(embed=self.build_embed(finished=force))
        except Exception as e:
            log.warning(f"Could not edit broadcast tracker message: {e}")

async def send_broadcast_worker(bot, hub_guild, target_role, eligible_members, campaign_name, guild_name, icon_url, invite_url, notes, announcement_channel_id, admin_user, tracker_msg=None):
    sent_count = 0
    failed_count = 0

    embed = discord.Embed(
        title=f"🚀 New Clipper Campaign: {campaign_name}",
        description=notes if notes else f"A new clipper campaign has launched on **{guild_name}**! Join now to start submitting clips.",
        color=discord.Color.gold(),
        timestamp=datetime.now(timezone.utc)
    )
    if icon_url:
        embed.set_thumbnail(url=icon_url)
    embed.add_field(name="Campaign Server", value=guild_name, inline=True)
    if invite_url:
        embed.add_field(name="Invite Link", value=f"[Click Here to Join]({invite_url})", inline=True)
    embed.set_footer(text="Clippex Campaign Manager • Clipper Direct Alerts")

    view = None
    if invite_url:
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Join Campaign Server", style=discord.ButtonStyle.link, url=invite_url))

    log.info(f"Starting broadcast for '{campaign_name}' to {len(eligible_members)} clippers.")

    tracker = BroadcastTracker(
        tracker_msg,
        len(eligible_members),
        campaign_name,
        target_role.name if target_role else "Clippers",
        hub_guild.name
    )
    await tracker.update(force=True)

    for idx, member in enumerate(eligible_members, 1):
        member_name = member.display_name or member.name
        success = False
        fail_reason = ""
        try:
            if view:
                await member.send(embed=embed, view=view)
            else:
                await member.send(embed=embed)
            success = True
            sent_count += 1
            log.info(f"[{idx}/{len(eligible_members)}] DM to {member_name} ({member.id}) -> ✅ SENT")
        except discord.Forbidden:
            failed_count += 1
            fail_reason = "Closed DMs"
            log.info(f"[{idx}/{len(eligible_members)}] DM to {member_name} ({member.id}) -> 🚫 CLOSED DMS")
        except Exception as e:
            failed_count += 1
            fail_reason = "Error"
            log.warning(f"[{idx}/{len(eligible_members)}] DM to {member_name} ({member.id}) -> ⚠️ {e}")
        
        tracker.add_result(member_name, success, fail_reason)
        await tracker.update(force=False)
        
        # 1.5 second throttle to avoid Discord DM spam flags
        await asyncio.sleep(1.5)

    # Final update for tracker
    await tracker.update(force=True)

    # Post in Hub announcement channel if configured
    if announcement_channel_id and hub_guild:
        try:
            ch = hub_guild.get_channel(announcement_channel_id)
            if ch:
                role_ping = target_role.mention if target_role else ""
                await ch.send(content=f"📢 {role_ping} A new clipper campaign is live!", embed=embed, view=view)
        except Exception as e:
            log.error(f"Failed to post to hub announcement channel: {e}")

    # Report back to the admin who initiated the broadcast
    try:
        report_embed = discord.Embed(
            title=f"✅ Broadcast Complete: {campaign_name}",
            description=(
                f"• **Successfully Delivered**: {sent_count:,} DMs\n"
                f"• **Skipped (Closed DMs / Blocked)**: {failed_count:,}\n"
                f"• **Total Targeted**: {len(eligible_members):,} clippers with {target_role.mention}"
            ),
            color=discord.Color.green(),
            timestamp=datetime.now(timezone.utc)
        )
        await admin_user.send(embed=report_embed)
    except Exception:
        pass


class BroadcastModal(discord.ui.Modal, title="Broadcast to Clippers"):
    def __init__(self, bot, hub_guild, target_role, eligible_members, campaign_name, guild_name, icon_url, default_invite, announcement_channel_id):
        super().__init__()
        self.bot = bot
        self.hub_guild = hub_guild
        self.target_role = target_role
        self.eligible_members = eligible_members
        self.campaign_name = campaign_name
        self.guild_name = guild_name
        self.icon_url = icon_url
        self.announcement_channel_id = announcement_channel_id

        self.invite_input = discord.ui.TextInput(
            label="Campaign Server Invite Link",
            placeholder="https://discord.gg/...",
            default=default_invite or "",
            required=False,
            max_length=200
        )
        self.add_item(self.invite_input)

        self.notes_input = discord.ui.TextInput(
            label="Campaign Info / Instructions",
            placeholder="e.g. Budget: $1.50 CPM. YouTube Shorts & TikTok accepted! Payouts weekly.",
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=1000
        )
        self.add_item(self.notes_input)

    async def on_submit(self, interaction: discord.Interaction):
        invite_url = self.invite_input.value.strip() or None
        notes = self.notes_input.value.strip() or None

        # Create tracker message in admin's DM (fallback to interaction.channel)
        init_embed = discord.Embed(
            title=f"📡 Broadcast Live Tracker: {self.campaign_name}",
            description="🔄 Initializing broadcast feed...",
            color=discord.Color.blue()
        )
        tracker_msg = None
        feed_location = "your DMs"
        try:
            tracker_msg = await interaction.user.send(embed=init_embed)
        except Exception:
            try:
                tracker_msg = await interaction.channel.send(content=f"{interaction.user.mention} Live Broadcast Tracker:", embed=init_embed)
                feed_location = f"#{interaction.channel.name}"
            except Exception:
                feed_location = "the background"

        await interaction.response.send_message(
            f"🚀 **Broadcast Started!** Delivering DMs to **{len(self.eligible_members)}** clippers in **{self.hub_guild.name}**.\n"
            f"📊 Live status tracker is updating in **{feed_location}**.",
            ephemeral=True
        )

        asyncio.create_task(
            send_broadcast_worker(
                self.bot,
                self.hub_guild,
                self.target_role,
                self.eligible_members,
                self.campaign_name,
                self.guild_name,
                self.icon_url,
                invite_url,
                notes,
                self.announcement_channel_id,
                interaction.user,
                tracker_msg
            )
        )


class BroadcastPromptView(discord.ui.View):
    def __init__(self, bot, hub_guild, target_role, eligible_members, campaign_name, guild_name, icon_url, default_invite, announcement_channel_id):
        super().__init__(timeout=180)
        self.bot = bot
        self.hub_guild = hub_guild
        self.target_role = target_role
        self.eligible_members = eligible_members
        self.campaign_name = campaign_name
        self.guild_name = guild_name
        self.icon_url = icon_url
        self.default_invite = default_invite
        self.announcement_channel_id = announcement_channel_id

    @discord.ui.button(label="📢 Broadcast DMs to Clippers", style=discord.ButtonStyle.success)
    async def broadcast_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = BroadcastModal(
            self.bot,
            self.hub_guild,
            self.target_role,
            self.eligible_members,
            self.campaign_name,
            self.guild_name,
            self.icon_url,
            self.default_invite,
            self.announcement_channel_id
        )
        await interaction.response.send_modal(modal)
        self.stop()

    @discord.ui.button(label="⏭️ Skip", style=discord.ButtonStyle.secondary)
    async def skip_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="⏭️ Campaign broadcast skipped.",
            view=None,
            embed=None
        )
        self.stop()


class SetupCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="setup_hub", description="Configure this server as the Main Clipper Hub for campaign broadcasts.")
    @app_commands.default_permissions(manage_guild=True)
    async def setup_hub_cmd(self, interaction: discord.Interaction, 
                            clipper_role: discord.Role,
                            announcement_channel: discord.TextChannel = None):
        async with db.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO hub_settings (guild_id, role_id, announcement_channel_id, updated_at)
                VALUES ($1, $2, $3, now())
                ON CONFLICT (guild_id) DO UPDATE SET
                    role_id = EXCLUDED.role_id,
                    announcement_channel_id = EXCLUDED.announcement_channel_id,
                    updated_at = now()
            """, interaction.guild_id, clipper_role.id, announcement_channel.id if announcement_channel else None)

        clippers_count = len([m for m in interaction.guild.members if clipper_role in m.roles and not m.bot])
        
        embed = discord.Embed(
            title="🏢 Main Clipper Hub Configured!",
            description=(
                f"This server (**{interaction.guild.name}**) is now registered as the **Main Clipper Hub**.\n\n"
                f"• **Target Role**: {clipper_role.mention} ({clippers_count} members)\n"
                f"• **Announcement Channel**: {announcement_channel.mention if announcement_channel else 'None'}\n\n"
                f"Whenever an admin runs `/setup` in any campaign server, the bot will prompt them with an option to automatically DM all clippers holding the **{clipper_role.name}** role!"
            ),
            color=discord.Color.blue()
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="broadcast_campaign", description="Manually broadcast an active campaign to clippers in the Main Hub.")
    @app_commands.default_permissions(manage_guild=True)
    async def broadcast_campaign_cmd(self, interaction: discord.Interaction):
        # Fetch hub settings
        hub_row = None
        async with db.pool.acquire() as conn:
            hub_row = await conn.fetchrow("SELECT * FROM hub_settings LIMIT 1")

        if not hub_row:
            await interaction.response.send_message(
                "❌ No Main Clipper Hub is configured yet. Run `/setup_hub` in your main hub server first.",
                ephemeral=True
            )
            return

        hub_guild = self.bot.get_guild(hub_row['guild_id'])
        if not hub_guild:
            await interaction.response.send_message(
                "❌ The bot is not in the configured Main Clipper Hub server.",
                ephemeral=True
            )
            return

        target_role = hub_guild.get_role(hub_row['role_id'])
        if not target_role:
            await interaction.response.send_message(
                "❌ The configured clipper role was not found in the Main Hub.",
                ephemeral=True
            )
            return

        eligible_members = [m for m in hub_guild.members if target_role in m.roles and not m.bot]
        if not eligible_members:
            await interaction.response.send_message(
                f"⚠️ No clippers found with role {target_role.mention} in **{hub_guild.name}**.",
                ephemeral=True
            )
            return

        # Fetch current campaign details
        async with db.pool.acquire() as conn:
            campaign_row = await conn.fetchrow("SELECT guild_name, guild_icon FROM guild_settings WHERE guild_id = $1", interaction.guild_id)

        campaign_name = (campaign_row['guild_name'] if campaign_row and campaign_row['guild_name'] else interaction.guild.name)
        icon_url = (campaign_row['guild_icon'] if campaign_row and campaign_row['guild_icon'] else (str(interaction.guild.icon.url) if interaction.guild.icon else None))

        default_invite = None
        try:
            inv = await interaction.channel.create_invite(max_age=0, max_uses=0, reason="Campaign broadcast")
            default_invite = inv.url
        except Exception:
            pass

        embed = discord.Embed(
            title="📢 Broadcast Campaign to Clippers",
            description=(
                f"Campaign: **{campaign_name}**\n"
                f"Hub Server: **{hub_guild.name}**\n"
                f"Target: {target_role.mention} (**{len(eligible_members)}** clippers)\n\n"
                f"Click **Broadcast DMs to Clippers** to send Direct Message alerts to all clippers."
            ),
            color=discord.Color.gold()
        )
        view = BroadcastPromptView(
            self.bot,
            hub_guild,
            target_role,
            eligible_members,
            campaign_name,
            interaction.guild.name,
            icon_url,
            default_invite,
            hub_row['announcement_channel_id']
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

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

        # Check if Main Clipper Hub is configured
        hub_row = None
        async with db.pool.acquire() as conn:
            hub_row = await conn.fetchrow("SELECT * FROM hub_settings LIMIT 1")

        hub_guild = self.bot.get_guild(hub_row['guild_id']) if hub_row else None
        target_role = hub_guild.get_role(hub_row['role_id']) if hub_guild and hub_row else None

        eligible_members = []
        if hub_guild and target_role and hub_guild.id != interaction.guild_id:
            eligible_members = [m for m in hub_guild.members if target_role in m.roles and not m.bot]

        # Auto-create invite link if possible
        default_invite = None
        try:
            target_ch = submit_channel or admin_channel or interaction.channel
            if target_ch and hasattr(target_ch, 'create_invite'):
                inv = await target_ch.create_invite(max_age=0, max_uses=0, reason="New campaign broadcast")
                default_invite = inv.url
        except Exception:
            pass

        if eligible_members:
            embed = discord.Embed(
                title="✅ Campaign Setup Complete!",
                description=(
                    f"Campaign **{final_campaign_name}** has been successfully configured and synced to the web dashboard.\n\n"
                    f"📢 **Would you like to broadcast this new campaign to your clippers?**\n"
                    f"• Main Hub: **{hub_guild.name}**\n"
                    f"• Target Role: {target_role.mention} (**{len(eligible_members)}** clippers)\n\n"
                    f"Click **Broadcast DMs to Clippers** to alert your clippers right now, or **Skip** to continue without broadcasting."
                ),
                color=discord.Color.green()
            )
            view = BroadcastPromptView(
                self.bot,
                hub_guild,
                target_role,
                eligible_members,
                final_campaign_name,
                interaction.guild.name,
                guild_icon,
                default_invite,
                hub_row['announcement_channel_id']
            )
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.response.send_message(
                f"✅ Campaign **{final_campaign_name}** setup complete and synced to web dashboard!",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(SetupCog(bot))
