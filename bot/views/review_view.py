import discord
from bot.db import db
import logging
import re

log = logging.getLogger(__name__)

async def is_admin(interaction: discord.Interaction, guild_id: int) -> bool:
    if interaction.user.guild_permissions.manage_guild:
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
        self.add_item(discord.ui.Button(label="Accept + Feedback", style=discord.ButtonStyle.primary, custom_id=f"clip:acceptfb:{sub_id}"))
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
        except discord.Forbidden:
            await interaction.channel.send(f"Notice: Could not DM <@{sub['user_id']}> about their rejection.")
        except discord.NotFound:
            pass
            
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
    except discord.Forbidden:
        pass
    except discord.NotFound:
        pass
            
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

class AcceptFeedbackModal(discord.ui.Modal, title="Accept with Feedback"):
    feedback = discord.ui.TextInput(
        label="Feedback for the clipper (optional)",
        style=discord.TextStyle.paragraph,
        max_length=500,
        required=False,
        placeholder="e.g. Great clip! But crop the watermark next time."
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
        
        feedback_text = self.feedback.value.strip() if self.feedback.value else None
        await _handle_accept(interaction, self.sub_id, feedback=feedback_text)

class AcceptFeedbackButton(discord.ui.DynamicItem[discord.ui.Button], template=r'clip:acceptfb:(?P<id>[0-9]+)'):
    def __init__(self, sub_id: str):
        super().__init__(discord.ui.Button(
            label="Accept + Feedback",
            style=discord.ButtonStyle.primary,
            custom_id=f"clip:acceptfb:{sub_id}"
        ))
        self.sub_id = int(sub_id)

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str], /):
        return cls(match['id'])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(AcceptFeedbackModal(self.sub_id, interaction.message))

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
