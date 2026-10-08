import discord
from discord.ext import commands
from discord import app_commands
from bot.db import db
from bot.cogs.admin import is_admin
import csv
import io
import datetime
import openpyxl

PAYMENT_OPTIONS = ["Esewa", "Khalti", "Ime Pay", "Bank Transfer"]

def mask_account(acc: str) -> str:
    if not acc:
        return ""
    if len(acc) <= 4:
        return "*" * len(acc)
    return "*" * (len(acc) - 4) + acc[-4:]

class PaymentMethodDropdown(discord.ui.Select):
    def __init__(self, methods, action: str):
        self.action = action
        options = []
        for m in methods:
            lbl = f"{m['platform']} - {mask_account(m['account_number'])}"
            if m['is_default']:
                lbl = f"⭐ {lbl}"
            options.append(discord.SelectOption(label=lbl, value=str(m['id']), description=m['account_name'][:50]))
        
        super().__init__(placeholder=f"Select a method to {action}...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        method_id = int(self.values[0])
        async with db.pool.acquire() as conn:
            if self.action == "delete":
                await conn.execute("DELETE FROM payment_methods WHERE id = $1 AND user_id = $2", method_id, interaction.user.id)
                await interaction.response.send_message("✅ Payment method deleted.", ephemeral=True)
            elif self.action == "set_default":
                await conn.execute("UPDATE payment_methods SET is_default = false WHERE user_id = $1", interaction.user.id)
                await conn.execute("UPDATE payment_methods SET is_default = true WHERE id = $1 AND user_id = $2", method_id, interaction.user.id)
                await interaction.response.send_message("✅ Payment method set as default.", ephemeral=True)

class ManagePaymentsView(discord.ui.View):
    def __init__(self, methods):
        super().__init__(timeout=300)
        if methods:
            self.add_item(PaymentMethodDropdown(methods, "set_default"))
            self.add_item(PaymentMethodDropdown(methods, "delete"))

class PaymentsCog(commands.GroupCog, group_name="payment"):
    def __init__(self, bot):
        self.bot = bot

    async def platform_autocomplete(self, interaction: discord.Interaction, current: str):
        return [
            app_commands.Choice(name=opt, value=opt)
            for opt in PAYMENT_OPTIONS if current.lower() in opt.lower()
        ][:25]

    @app_commands.command(name="add", description="Add a new payment method")
    @app_commands.autocomplete(platform=platform_autocomplete)
    @app_commands.describe(
        platform="Platform (Esewa, Khalti, Ime Pay, Bank Transfer, or type your own)",
        account_name="Name on the account",
        account_number="Account number, ID, or Email",
        qr_image="Optional QR Code image",
        notes="Any optional notes (e.g. Bank name)"
    )
    async def add(self, interaction: discord.Interaction, platform: str, account_name: str, account_number: str, qr_image: discord.Attachment = None, notes: str = None):
        await interaction.response.defer(ephemeral=True)
        
        qr_url = None
        if qr_image:
            if not qr_image.content_type or not qr_image.content_type.startswith('image/'):
                await interaction.followup.send("❌ QR Code must be an image file.")
                return
            if qr_image.size > 5 * 1024 * 1024:
                await interaction.followup.send("❌ QR Code image is too large (max 5MB).")
                return
            qr_url = qr_image.url

        async with db.pool.acquire() as conn:
            # Check if this is their first method to make it default automatically
            count = await conn.fetchval("SELECT COUNT(*) FROM payment_methods WHERE user_id = $1", interaction.user.id)
            is_default = (count == 0)
            
            await conn.execute("""
                INSERT INTO payment_methods (user_id, user_name, platform, account_name, account_number, qr_url, notes, is_default)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """, interaction.user.id, interaction.user.name, platform, account_name, account_number, qr_url, notes, is_default)
            
        await interaction.followup.send(f"✅ Added {platform} payment method successfully! Account: {mask_account(account_number)}")

    @app_commands.command(name="manage", description="View and manage your saved payment methods")
    async def manage(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            methods = await conn.fetch("SELECT * FROM payment_methods WHERE user_id = $1 ORDER BY is_default DESC, created_at DESC", interaction.user.id)
            
        if not methods:
            await interaction.followup.send("You have no saved payment methods. Use `/payment add` to add one.")
            return
            
        embed = discord.Embed(title="💳 Your Payment Methods", color=discord.Color.blue())
        for m in methods:
            title = f"{'⭐ ' if m['is_default'] else ''}{m['platform']}"
            desc = f"**Name:** {m['account_name']}\n**Account:** {mask_account(m['account_number'])}"
            if m['notes']:
                desc += f"\n**Notes:** {m['notes']}"
            if m['qr_url']:
                desc += "\n📷 *Has QR Code*"
            embed.add_field(name=title, value=desc, inline=False)
            
        view = ManagePaymentsView(methods)
        await interaction.followup.send(embed=embed, view=view)

    @app_commands.command(name="list", description="[Admin] List all user payment methods (masked)")
    @app_commands.default_permissions(manage_guild=True)
    async def list_methods(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return

        async with db.pool.acquire() as conn:
            methods = await conn.fetch("SELECT * FROM payment_methods ORDER BY created_at DESC LIMIT 50")
            
        if not methods:
            await interaction.followup.send("No payment methods found.")
            return
            
        embed = discord.Embed(title="💳 User Payment Methods (Masked)", color=discord.Color.green())
        for m in methods:
            title = f"{m['user_name']} ({m['platform']})"
            if m['is_default']:
                title += " ⭐"
            desc = f"**Name:** {m['account_name']}\n**Account:** {mask_account(m['account_number'])}"
            if m['qr_url']:
                desc += "\n📷 *Has QR Code*"
            embed.add_field(name=title, value=desc, inline=False)
            
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="view", description="[Admin] View a specific user's full unmasked payment details")
    @app_commands.default_permissions(manage_guild=True)
    async def view_method(self, interaction: discord.Interaction, user: discord.Member):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return

        async with db.pool.acquire() as conn:
            await conn.execute("INSERT INTO audit_log (guild_id, actor_id, action, details) VALUES ($1, $2, $3, $4)",
                               interaction.guild_id, interaction.user.id, "view_payment", f'{{"target_user": {user.id}}}')
            methods = await conn.fetch("SELECT * FROM payment_methods WHERE user_id = $1 ORDER BY is_default DESC, created_at DESC", user.id)
            
        if not methods:
            await interaction.followup.send(f"❌ {user.display_name} has no saved payment methods.")
            return
            
        embed = discord.Embed(title=f"💳 {user.display_name}'s Payment Methods", description="⚠️ UNMASKED DATA", color=discord.Color.red())
        for m in methods:
            title = f"{'⭐ ' if m['is_default'] else ''}{m['platform']}"
            desc = f"**Name:** {m['account_name']}\n**Account:** {m['account_number']}"
            if m['notes']:
                desc += f"\n**Notes:** {m['notes']}"
            if m['qr_url']:
                desc += f"\n📷 **QR Code:** [Click to view]({m['qr_url']})"
            embed.add_field(name=title, value=desc, inline=False)
            
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="export", description="[Admin] Export all payment methods to Excel via DM")
    @app_commands.default_permissions(manage_guild=True)
    async def export_methods(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return

        async with db.pool.acquire() as conn:
            await conn.execute("INSERT INTO audit_log (guild_id, actor_id, action, details) VALUES ($1, $2, $3, $4)",
                               interaction.guild_id, interaction.user.id, "export_payments", "{}")
            methods = await conn.fetch("SELECT * FROM payment_methods ORDER BY created_at DESC")
            
        if not methods:
            await interaction.followup.send("No payment methods found to export.")
            return
            
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Payment Methods"
        
        # 'Discord Name', 'Payment option', 'Payment Name', 'Payment Number', 'QR', 'Notes'
        ws.append(['Discord Name', 'Payment option', 'Payment Name', 'Payment Number', 'QR', 'Notes'])
        
        for m in methods:
            ws.append([
                m['user_name'],
                m['platform'],
                m['account_name'],
                m['account_number'],
                "Link" if m['qr_url'] else "",
                m['notes'] or ''
            ])
            
            if m['qr_url']:
                qr_cell = ws.cell(row=ws.max_row, column=5)
                qr_cell.hyperlink = m['qr_url']
                qr_cell.style = "Hyperlink"
            
        # Auto-adjust column widths
        for col in ws.columns:
            max_length = 0
            column = col[0].column_letter # Get the column name
            for cell in col:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = (max_length + 2)
            ws.column_dimensions[column].width = adjusted_width
            
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        
        file = discord.File(fp=output, filename=f"payments_export_{datetime.datetime.now().strftime('%Y%m%d')}.xlsx")
        
        try:
            await interaction.user.send("📦 Here is the payment methods export in Excel.", file=file)
            await interaction.followup.send("✅ Export sent to your DMs!")
        except discord.Forbidden:
            await interaction.followup.send("❌ I cannot send you a DM. Please enable DMs from server members.")

async def setup(bot):
    await bot.add_cog(PaymentsCog(bot))
