import discord
from bot.db import db
from bot.config import SUPER_ADMIN_IDS
import logging
import re

log = logging.getLogger(__name__)

async def is_admin(interaction: discord.Interaction, guild_id: int) -> bool:
    if interaction.user.id in SUPER_ADMIN_IDS:
        return True
    if interaction.user.guild_permissions.manage_guild or interaction.user.guild_permissions.administrator:
        return True
    
    async with db.pool.acquire() as conn:
        settings = await conn.fetchrow("SELECT admin_role_id FROM guild_settings WHERE guild_id = $1", guild_id)
        
    if settings and settings['admin_role_id']:
        if settings['admin_role_id'] in [r.id for r in interaction.user.roles]:
            return True
            
    return False

class ReviewView(discord.ui.View):
    def __init__(self, sub_id: int):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, custom_id=f"clip:accept:{sub_id}"))
        self.add_item(discord.ui.Button(label="Request Changes", style=discord.ButtonStyle.primary, custom_id=f"clip:reqchanges:{sub_id}"))
        self.add_item(discord.ui.Button(label="Reject", style=discord.ButtonStyle.danger, custom_id=f"clip:reject:{sub_id}"))

class RejectModal(discord.ui.Modal, title="Reject Clip"):
    reason = discord.ui.TextInput(
        label="Reason",
        style=discord.TextStyle.short,
        max_length=500,
        required=True
    )
    
    def __init__(self, sub_id: int, message: discord.Message):
        super().__init__()
        self.sub_id = sub_id
        self.message = message
        
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        if not await is_admin(interaction, interaction.guild_id):
            await interaction.followup.send("Only admins can review clips.", ephemeral=True)
            return
            
        async with db.pool.acquire() as conn:
            res = await conn.execute("""
                UPDATE submissions 
                SET status = 'rejected', reject_reason = $1, reviewed_by = $2, reviewed_at = now(), updated_at = now()
                WHERE id = $3 AND status = 'pending'
            """, self.reason.value, interaction.user.id, self.sub_id)
            
            if res == "UPDATE 0":
                await interaction.followup.send("This submission was already handled.", ephemeral=True)
                return
                
            await conn.execute("""
                INSERT INTO audit_log (guild_id, actor_id, action, submission_id, details)
                VALUES ($1, $2, $3, $4, $5)
            """, interaction.guild_id, interaction.user.id, "rejected", self.sub_id, f'{{"reason": "{self.reason.value}"}}')
            
            sub = await conn.fetchrow("SELECT user_id, url FROM submissions WHERE id = $1", self.sub_id)
            
        embed = self.message.embeds[0]
        embed.color = discord.Color.red()
        embed.set_footer(text=f"Rejected by {interaction.user.display_name}")
        
        view = discord.ui.View()
        accept = discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, disabled=True)
        reject = discord.ui.Button(label="Reject", style=discord.ButtonStyle.danger, disabled=True)
        view.add_item(accept)
        view.add_item(reject)
        
        await self.message.edit(embed=embed, view=view)
        
        try:
            clipper = await interaction.client.fetch_user(sub['user_id'])
            await clipper.send(f"❌ Your clip submission ({sub['url']}) in **{interaction.guild.name}** was rejected. Reason: {self.reason.value}")
        except Exception:
            pass

        # Post review notification in stats/notifications channel for clippers
        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT stats_channel_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
        if gs and gs['stats_channel_id']:
            stats_ch = interaction.guild.get_channel(gs['stats_channel_id'])
            if stats_ch:
                embed_notify = discord.Embed(
                    title="❌ Clip Submission Rejected",
                    description=f"<@{sub['user_id']}> your clip submission was rejected.\n\n**Reason:** {self.reason.value}\n**Link:** {sub['url']}",
                    color=discord.Color.red()
                )
                try:
                    await stats_ch.send(content=f"<@{sub['user_id']}>", embed=embed_notify)
                except Exception as e:
                    log.warning(f"Failed to send rejection to stats channel: {e}")
            
        await interaction.followup.send("Clip rejected.", ephemeral=True)

async def _handle_accept(interaction: discord.Interaction, sub_id: int, feedback: str = None):
    """Shared accept logic used by both Accept and Accept+Feedback buttons."""
    async with db.pool.acquire() as conn:
        res = await conn.execute("""
            UPDATE submissions 
            SET status = 'accepted', reviewed_by = $1, reviewed_at = now(), updated_at = now()
            WHERE id = $2 AND status = 'pending'
        """, interaction.user.id, sub_id)
        
        if res == "UPDATE 0":
            await interaction.followup.send("This submission was already handled.", ephemeral=True)
            return
            
        await conn.execute("""
            INSERT INTO audit_log (guild_id, actor_id, action, submission_id, details)
            VALUES ($1, $2, $3, $4, '{}')
        """, interaction.guild_id, interaction.user.id, "accepted", sub_id)
        
        sub = await conn.fetchrow("SELECT user_id, url, platform FROM submissions WHERE id = $1", sub_id)

    from bot.services.views.updater import fetch_views_on_accept
    views_text = await fetch_views_on_accept(interaction.client, sub_id, sub['url'], sub['platform'])

    msg = interaction.message
    embed = msg.embeds[0]
    embed.color = discord.Color.green()
    embed.add_field(name="Views at accept", value=views_text, inline=True)
    if feedback:
        embed.add_field(name="Feedback", value=feedback, inline=False)
    embed.set_footer(text=f"Accepted by {interaction.user.display_name}")
    
    view = discord.ui.View()
    accept = discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, disabled=True)
    reject = discord.ui.Button(label="Reject", style=discord.ButtonStyle.danger, disabled=True)
    view.add_item(accept)
    view.add_item(reject)
    
    await msg.edit(embed=embed, view=view)
    
    try:
        clipper = await interaction.client.fetch_user(sub['user_id'])
        dm_msg = f"✅ Your clip submission ({sub['url']}) in **{interaction.guild.name}** was accepted! (Views at accept: {views_text})"
        if feedback:
            dm_msg += f"\n\n💬 **Feedback:** {feedback}"
        await clipper.send(dm_msg)
    except Exception:
        pass

    # Post review notification in stats/notifications channel for clippers
    async with db.pool.acquire() as conn:
        gs = await conn.fetchrow("SELECT stats_channel_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
    if gs and gs['stats_channel_id']:
        stats_ch = interaction.guild.get_channel(gs['stats_channel_id'])
        if stats_ch:
            embed_notify = discord.Embed(
                title="✅ Clip Submission Accepted",
                description=f"<@{sub['user_id']}> your clip submission has been accepted!\n\n**Views at accept:** {views_text}\n**Link:** {sub['url']}" + (f"\n\n💬 **Feedback:** {feedback}" if feedback else ""),
                color=discord.Color.green()
            )
            try:
                await stats_ch.send(content=f"<@{sub['user_id']}>", embed=embed_notify)
            except Exception as e:
                log.warning(f"Failed to send accept to stats channel: {e}")
            
    await interaction.followup.send("Clip accepted.", ephemeral=True)

class AcceptButton(discord.ui.DynamicItem[discord.ui.Button], template=r'clip:accept:(?P<id>[0-9]+)'):
    def __init__(self, sub_id: str):
        super().__init__(discord.ui.Button(
            label="Accept",
            style=discord.ButtonStyle.success,
            custom_id=f"clip:accept:{sub_id}"
        ))
        self.sub_id = int(sub_id)

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str], /):
        return cls(match['id'])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        if not await is_admin(interaction, interaction.guild_id):
            await interaction.followup.send("Only admins can review clips.", ephemeral=True)
            return
        
        await _handle_accept(interaction, self.sub_id)

class RequestChangesModal(discord.ui.Modal, title="Request Changes"):
    feedback = discord.ui.TextInput(
        label="Feedback for the clipper",
        style=discord.TextStyle.paragraph,
        max_length=500,
        required=True,
        placeholder="e.g. The watermark needs to be cropped."
    )
    
    def __init__(self, sub_id: int, message: discord.Message):
        super().__init__()
        self.sub_id = sub_id
        self.message = message
        
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        if not await is_admin(interaction, interaction.guild_id):
            await interaction.followup.send("Only admins can review clips.", ephemeral=True)
            return
        
        feedback_text = self.feedback.value.strip()
        
        async with db.pool.acquire() as conn:
            await conn.execute("""
                UPDATE submissions 
                SET feedback = $1, updated_at = now()
                WHERE id = $2 AND status = 'pending'
            """, feedback_text, self.sub_id)
            
            sub = await conn.fetchrow("SELECT user_id, url, platform FROM submissions WHERE id = $1", self.sub_id)
            
            await conn.execute("""
                INSERT INTO audit_log (guild_id, actor_id, action, submission_id, details)
                VALUES ($1, $2, $3, $4, $5)
            """, interaction.guild_id, interaction.user.id, "requested_changes", self.sub_id, f'{{"feedback": "{feedback_text}"}}')
            
        embed = self.message.embeds[0]
        embed.color = discord.Color.gold()
        
        found = False
        for i, field in enumerate(embed.fields):
            if field.name == "Feedback":
                embed.set_field_at(i, name="Feedback", value=feedback_text, inline=False)
                found = True
                break
        if not found:
            embed.add_field(name="Feedback", value=feedback_text, inline=False)
            
        embed.set_footer(text=f"Changes requested by {interaction.user.display_name}")
        
        await self.message.edit(embed=embed)
        
        try:
            clipper = await interaction.client.fetch_user(sub['user_id'])
            
            dm_view = discord.ui.View(timeout=None)
            dm_view.add_item(discord.ui.Button(
                label="✅ Done, Re-review", 
                style=discord.ButtonStyle.success, 
                custom_id=f"clip:rereview:{self.sub_id}:{interaction.guild_id}"
            ))
            
            await clipper.send(
                f"⚠️ An admin in **{interaction.guild.name}** has requested changes on your {sub['platform'].title()} clip:\n"
                f"> {feedback_text}\n\n"
                f"Clip: {sub['url']}\n\n"
                f"*Click the button below when you have fixed the issue.*",
                view=dm_view
            )
        except Exception:
            pass

        # Post review notification in stats/notifications channel for clippers
        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT stats_channel_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
        if gs and gs['stats_channel_id']:
            stats_ch = interaction.guild.get_channel(gs['stats_channel_id'])
            if stats_ch:
                embed_notify = discord.Embed(
                    title="⚠️ Changes Requested on Clip",
                    description=f"<@{sub['user_id']}> an admin requested changes on your clip submission.\n\n**Feedback:** {feedback_text}\n**Link:** {sub['url']}",
                    color=discord.Color.gold()
                )
                try:
                    await stats_ch.send(content=f"<@{sub['user_id']}>", embed=embed_notify)
                except Exception as e:
                    log.warning(f"Failed to send changes requested to stats channel: {e}")
            
        await interaction.followup.send("Changes requested and user notified.", ephemeral=True)

class RequestChangesButton(discord.ui.DynamicItem[discord.ui.Button], template=r'clip:reqchanges:(?P<id>[0-9]+)'):
    def __init__(self, sub_id: str):
        super().__init__(discord.ui.Button(
            label="Request Changes",
            style=discord.ButtonStyle.primary,
            custom_id=f"clip:reqchanges:{sub_id}"
        ))
        self.sub_id = int(sub_id)

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str], /):
        return cls(match['id'])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(RequestChangesModal(self.sub_id, interaction.message))

class ReReviewButton(discord.ui.DynamicItem[discord.ui.Button], template=r'clip:rereview:(?P<id>[0-9]+):(?P<guild>[0-9]+)'):
    def __init__(self, sub_id: str, guild_id: str):
        super().__init__(discord.ui.Button(
            label="✅ Done, Re-review",
            style=discord.ButtonStyle.success,
            custom_id=f"clip:rereview:{sub_id}:{guild_id}"
        ))
        self.sub_id = int(sub_id)
        self.target_guild_id = int(guild_id)

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str], /):
        return cls(match['id'], match['guild'])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(ReReviewModal(self.sub_id, self.target_guild_id, interaction.message))

class ReReviewModal(discord.ui.Modal, title="Request Re-review"):
    clipper_note = discord.ui.TextInput(
        label="Message to Admins (Optional)",
        style=discord.TextStyle.paragraph,
        max_length=500,
        required=False,
        placeholder="e.g. I have cropped the watermark as requested!"
    )
    
    def __init__(self, sub_id: int, guild_id: int, message: discord.Message):
        super().__init__()
        self.sub_id = sub_id
        self.target_guild_id = guild_id
        self.message = message
        
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            sub = await conn.fetchrow(
                "SELECT status, feedback, url, platform, admin_message_id FROM submissions WHERE id = $1", 
                self.sub_id
            )
            if not sub:
                await interaction.followup.send("Submission not found.", ephemeral=True)
                return
                
            if sub['status'] != 'pending':
                await interaction.followup.send("This submission has already been accepted or rejected.", ephemeral=True)
                return
                
            settings = await conn.fetchrow("SELECT admin_channel_id FROM guild_settings WHERE guild_id = $1", self.target_guild_id)
            
        if settings and settings['admin_channel_id']:
            admin_channel = interaction.client.get_channel(settings['admin_channel_id'])
            if admin_channel:
                if sub['admin_message_id']:
                    try:
                        old_msg = await admin_channel.fetch_message(sub['admin_message_id'])
                        await old_msg.delete()
                    except (discord.NotFound, discord.Forbidden):
                        pass

                embed = discord.Embed(title="🔄 Re-Review Requested", color=discord.Color.purple())
                embed.add_field(name="Clipper", value=f"{interaction.user.display_name}\n({interaction.user.mention})", inline=True)
                embed.add_field(name="Platform", value=sub['platform'].title(), inline=True)
                embed.add_field(name="Submission ID", value=self.sub_id, inline=True)
                embed.add_field(name="Link", value=sub['url'], inline=False)
                if sub['feedback']:
                    embed.add_field(name="Original Feedback", value=sub['feedback'], inline=False)
                    
                note = self.clipper_note.value.strip()
                if note:
                    embed.add_field(name="Clipper's Note", value=note, inline=False)
                    
                embed.set_footer(text="Clippex Campaign Manager")
                
                new_msg = await admin_channel.send(
                    content=f"🔔 **<@{interaction.user.id}>** has addressed the feedback and requested a re-review!",
                    embed=embed, 
                    view=ReviewView(self.sub_id)
                )
                
                async with db.pool.acquire() as conn:
                    await conn.execute("UPDATE submissions SET admin_message_id = $1 WHERE id = $2", new_msg.id, self.sub_id)
                    
                import asyncio
                from bot.services.views.updater import fetch_views_background
                asyncio.create_task(fetch_views_background(self.sub_id, sub['url'], sub['platform'], new_msg))
        
        view = discord.ui.View()
        btn = discord.ui.Button(label="✅ Re-review Requested", style=discord.ButtonStyle.secondary, disabled=True)
        view.add_item(btn)
        await self.message.edit(view=view)
        
        await interaction.followup.send("The admins have been notified and your clip is back in the review queue!", ephemeral=True)

class RejectButton(discord.ui.DynamicItem[discord.ui.Button], template=r'clip:reject:(?P<id>[0-9]+)'):
    def __init__(self, sub_id: str):
        super().__init__(discord.ui.Button(
            label="Reject",
            style=discord.ButtonStyle.danger,
            custom_id=f"clip:reject:{sub_id}"
        ))
        self.sub_id = int(sub_id)

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str], /):
        return cls(match['id'])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(RejectModal(self.sub_id, interaction.message))
