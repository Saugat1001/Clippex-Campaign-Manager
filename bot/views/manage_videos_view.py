import discord
from discord.ext import commands
from bot.db import db
import logging
from datetime import datetime

log = logging.getLogger(__name__)

class RejectClipModal(discord.ui.Modal, title="Reject Clip"):
    reason = discord.ui.TextInput(
        label="Reason for Rejection",
        style=discord.TextStyle.short,
        placeholder="e.g. Video deleted, duplicate, wrong campaign hashtag...",
        default="Rejected by admin",
        max_length=400,
        required=True
    )

    def __init__(self, view, sub_id: int):
        super().__init__()
        self.parent_view = view
        self.sub_id = sub_id

    async def on_submit(self, interaction: discord.Interaction):
        await self.parent_view.handle_reject(interaction, self.reason.value.strip())

class ManageVideosView(discord.ui.View):
    def __init__(self, records: list, admin_cog, initial_index: int = 0):
        super().__init__(timeout=600)
        self.records = [dict(r) for r in records]
        self.admin_cog = admin_cog
        self.index = max(0, min(initial_index, len(self.records) - 1))
        self.message = None
        self.build_items()

    def get_current_record(self) -> dict:
        return self.records[self.index]

    def get_current_embed(self) -> discord.Embed:
        sub = self.get_current_record()
        total = len(self.records)
        status = sub.get('status', 'pending').lower()

        if status == 'accepted':
            color = discord.Color.green()
            status_display = "🟢 Accepted"
        elif status == 'rejected':
            color = discord.Color.red()
            status_display = "🔴 Rejected"
        elif status == 'withdrawn':
            color = discord.Color.greyple()
            status_display = "⚪ Withdrawn"
        else:
            color = discord.Color.gold()
            status_display = "⏳ Pending"

        embed = discord.Embed(
            title=f"🎬 Manage Clip #{sub['id']} ({self.index + 1} of {total})",
            color=color
        )

        embed.add_field(name="👤 Clipper", value=f"<@{sub['user_id']}>\n`{sub.get('user_name') or 'Unknown'}`", inline=True)
        embed.add_field(name="📱 Platform", value=str(sub.get('platform', 'N/A')).title(), inline=True)
        embed.add_field(name="📊 Status", value=f"**{status_display}**", inline=True)

        views = sub.get('current_views')
        views_str = f"{views:,}" if views is not None else "Not tracked yet"
        if sub.get('views_at_accept') is not None:
            views_str += f"\n*(At accept: {sub['views_at_accept']:,})*"
        embed.add_field(name="👀 Views", value=views_str, inline=True)

        season = sub.get('season') or 1
        embed.add_field(name="🏆 Season", value=f"Season {season}", inline=True)

        created = sub.get('created_at')
        date_str = created.strftime('%Y-%m-%d %H:%M') if isinstance(created, datetime) else str(created or 'N/A')
        embed.add_field(name="📅 Submitted", value=date_str, inline=True)

        embed.add_field(name="🔗 Video URL", value=f"[Open Video Link]({sub['url']})", inline=False)

        if status == 'rejected':
            reason = sub.get('reject_reason') or 'No reason provided'
            reviewer = f"<@{sub['reviewed_by']}>" if sub.get('reviewed_by') else "Admin"
            embed.add_field(name="❌ Rejection Info", value=f"**Reason:** {reason}\n**By:** {reviewer}", inline=False)
        elif status == 'accepted' and sub.get('reviewed_by'):
            embed.add_field(name="✅ Acceptance Info", value=f"**Accepted By:** <@{sub['reviewed_by']}>", inline=False)

        embed.set_footer(text="Use buttons below to Accept, Reject, Reset to Pending, or Navigate.")
        return embed

    def build_items(self):
        self.clear_items()
        total = len(self.records)
        curr = self.get_current_record()
        curr_status = curr.get('status', 'pending').lower()

        # 1. Quick Jump Dropdown (up to 25 items around current position)
        if total > 1:
            start = max(0, min(self.index - 12, total - 25))
            end = min(total, start + 25)
            options = []
            for i in range(start, end):
                r = self.records[i]
                st = r.get('status', 'pending').upper()
                emoji = "🟢" if st == "ACCEPTED" else ("🔴" if st == "REJECTED" else "⏳")
                v = r.get('current_views')
                v_str = f"{v:,} views" if v is not None else "no views"
                options.append(discord.SelectOption(
                    label=f"#{r['id']} | {r['platform'].title()}",
                    description=f"{emoji} {st} • {r.get('user_name', 'Clipper')[:15]} • {v_str}",
                    value=str(i),
                    default=(i == self.index)
                ))

            select = discord.ui.Select(
                placeholder=f"Jump to clip... (Showing #{self.records[start]['id']} - #{self.records[end-1]['id']})",
                options=options,
                row=0
            )
            select.callback = self._on_select_jump
            self.add_item(select)

        # 2. Action Buttons (Accept, Reject, Pending)
        accept_btn = discord.ui.Button(
            label="Accept",
            style=discord.ButtonStyle.success,
            emoji="🟢",
            disabled=(curr_status == 'accepted'),
            row=1
        )
        accept_btn.callback = self._on_click_accept
        self.add_item(accept_btn)

        reject_btn = discord.ui.Button(
            label="Reject",
            style=discord.ButtonStyle.danger,
            emoji="🔴",
            disabled=(curr_status == 'rejected'),
            row=1
        )
        reject_btn.callback = self._on_click_reject
        self.add_item(reject_btn)

        pending_btn = discord.ui.Button(
            label="Set Pending",
            style=discord.ButtonStyle.secondary,
            emoji="⏳",
            disabled=(curr_status == 'pending'),
            row=1
        )
        pending_btn.callback = self._on_click_pending
        self.add_item(pending_btn)

        # 3. Navigation Buttons
        first_btn = discord.ui.Button(label="⏮ First", style=discord.ButtonStyle.secondary, disabled=(self.index == 0), row=2)
        first_btn.callback = self._on_first
        self.add_item(first_btn)

        prev_btn = discord.ui.Button(label="◀ Prev", style=discord.ButtonStyle.secondary, disabled=(self.index == 0), row=2)
        prev_btn.callback = self._on_prev
        self.add_item(prev_btn)

        pos_btn = discord.ui.Button(label=f"{self.index + 1} / {total}", style=discord.ButtonStyle.secondary, disabled=True, row=2)
        self.add_item(pos_btn)

        next_btn = discord.ui.Button(label="Next ▶", style=discord.ButtonStyle.secondary, disabled=(self.index >= total - 1), row=2)
        next_btn.callback = self._on_next
        self.add_item(next_btn)

        last_btn = discord.ui.Button(label="⏭ Last", style=discord.ButtonStyle.secondary, disabled=(self.index >= total - 1), row=2)
        last_btn.callback = self._on_last
        self.add_item(last_btn)

    async def _on_select_jump(self, interaction: discord.Interaction):
        self.index = int(interaction.data['values'][0])
        self.build_items()
        await interaction.response.edit_message(embed=self.get_current_embed(), view=self)

    async def _on_first(self, interaction: discord.Interaction):
        self.index = 0
        self.build_items()
        await interaction.response.edit_message(embed=self.get_current_embed(), view=self)

    async def _on_prev(self, interaction: discord.Interaction):
        self.index = max(0, self.index - 1)
        self.build_items()
        await interaction.response.edit_message(embed=self.get_current_embed(), view=self)

    async def _on_next(self, interaction: discord.Interaction):
        self.index = min(len(self.records) - 1, self.index + 1)
        self.build_items()
        await interaction.response.edit_message(embed=self.get_current_embed(), view=self)

    async def _on_last(self, interaction: discord.Interaction):
        self.index = len(self.records) - 1
        self.build_items()
        await interaction.response.edit_message(embed=self.get_current_embed(), view=self)

    async def _on_click_accept(self, interaction: discord.Interaction):
        await interaction.response.defer()
        curr = self.get_current_record()
        sub_id = curr['id']
        prev_status = curr.get('status')

        async with db.pool.acquire() as conn:
            await conn.execute("""
                UPDATE submissions 
                SET status = 'accepted', reviewed_by = $1, reviewed_at = now(), updated_at = now()
                WHERE id = $2 AND guild_id = $3
            """, interaction.user.id, sub_id, interaction.guild_id)

            await conn.execute("""
                INSERT INTO audit_log (guild_id, actor_id, action, submission_id, details)
                VALUES ($1, $2, 'accepted', $3, '{"via": "manage_videos"}')
            """, interaction.guild_id, interaction.user.id, sub_id)

        # Update local memory
        curr['status'] = 'accepted'
        curr['reviewed_by'] = interaction.user.id
        curr['reject_reason'] = None

        # Sync budget tracker channel
        if self.admin_cog:
            await self.admin_cog._sync_budget_channel(interaction.guild)

        # Trigger view fetch if needed
        views_text = ""
        try:
            from bot.services.views.updater import fetch_views_on_accept
            views_text = await fetch_views_on_accept(interaction.client, sub_id, curr['url'], curr['platform'])
            # Update local views count if changed
            async with db.pool.acquire() as conn:
                updated_sub = await conn.fetchrow("SELECT current_views FROM submissions WHERE id = $1", sub_id)
                if updated_sub and updated_sub['current_views'] is not None:
                    curr['current_views'] = updated_sub['current_views']
        except Exception as e:
            log.warning(f"Error fetching views on accept for #{sub_id}: {e}")

        # Notify clipper
        try:
            clipper = await interaction.client.fetch_user(curr['user_id'])
            v_msg = f" (Current views: {views_text})" if views_text else ""
            await clipper.send(f"✅ Your {curr['platform'].title()} clip submission (#{sub_id}) in **{interaction.guild.name}** was accepted!{v_msg}\n{curr['url']}")
        except Exception:
            pass

        self.build_items()
        await interaction.edit_original_response(embed=self.get_current_embed(), view=self)

    async def _on_click_reject(self, interaction: discord.Interaction):
        curr = self.get_current_record()
        modal = RejectClipModal(self, curr['id'])
        await interaction.response.send_modal(modal)

    async def handle_reject(self, interaction: discord.Interaction, reason: str):
        await interaction.response.defer()
        curr = self.get_current_record()
        sub_id = curr['id']
        prev_status = curr.get('status')

        async with db.pool.acquire() as conn:
            await conn.execute("""
                UPDATE submissions 
                SET status = 'rejected', reject_reason = $1, reviewed_by = $2, reviewed_at = now(), updated_at = now()
                WHERE id = $3 AND guild_id = $4
            """, reason, interaction.user.id, sub_id, interaction.guild_id)

            await conn.execute("""
                INSERT INTO audit_log (guild_id, actor_id, action, submission_id, details)
                VALUES ($1, $2, 'rejected', $3, $4)
            """, interaction.guild_id, interaction.user.id, sub_id, f'{{"reason": "{reason}", "previous_status": "{prev_status}"}}')

        # Update local memory
        curr['status'] = 'rejected'
        curr['reject_reason'] = reason
        curr['reviewed_by'] = interaction.user.id

        # Recalculate budget if previously accepted
        if prev_status == 'accepted' and self.admin_cog:
            await self.admin_cog._sync_budget_channel(interaction.guild)

        # Notify clipper
        try:
            clipper = await interaction.client.fetch_user(curr['user_id'])
            await clipper.send(
                f"❌ Your {curr['platform'].title()} clip submission (#{sub_id}) in **{interaction.guild.name}** was rejected.\n\n"
                f"**Reason:** {reason}\n"
                f"**Clip:** {curr['url']}"
            )
        except Exception:
            # Fallback to stats channel
            try:
                async with db.pool.acquire() as conn:
                    gs = await conn.fetchrow("SELECT stats_channel_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
                if gs and gs['stats_channel_id']:
                    stats_ch = interaction.guild.get_channel(gs['stats_channel_id'])
                    if stats_ch:
                        embed_notify = discord.Embed(
                            title="❌ Clip Submission Rejected",
                            description=f"<@{curr['user_id']}> your clip submission (#{sub_id}) was rejected by an admin.\n\n**Reason:** {reason}\n**Link:** {curr['url']}",
                            color=discord.Color.red()
                        )
                        await stats_ch.send(content=f"<@{curr['user_id']}>", embed=embed_notify)
            except Exception:
                pass

        self.build_items()
        await interaction.edit_original_response(embed=self.get_current_embed(), view=self)

    async def _on_click_pending(self, interaction: discord.Interaction):
        await interaction.response.defer()
        curr = self.get_current_record()
        sub_id = curr['id']
        prev_status = curr.get('status')

        async with db.pool.acquire() as conn:
            await conn.execute("""
                UPDATE submissions 
                SET status = 'pending', reject_reason = NULL, reviewed_by = NULL, reviewed_at = NULL, updated_at = now()
                WHERE id = $1 AND guild_id = $2
            """, sub_id, interaction.guild_id)

            await conn.execute("""
                INSERT INTO audit_log (guild_id, actor_id, action, submission_id, details)
                VALUES ($1, $2, 'reset_to_pending', $3, $4)
            """, interaction.guild_id, interaction.user.id, sub_id, f'{{"previous_status": "{prev_status}"}}')

        # Update local memory
        curr['status'] = 'pending'
        curr['reject_reason'] = None
        curr['reviewed_by'] = None

        # Recalculate budget if previously accepted
        if prev_status == 'accepted' and self.admin_cog:
            await self.admin_cog._sync_budget_channel(interaction.guild)

        self.build_items()
        await interaction.edit_original_response(embed=self.get_current_embed(), view=self)
