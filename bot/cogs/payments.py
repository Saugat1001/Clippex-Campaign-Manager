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

    @app_commands.command(name="payouts", description="[Admin] Export complete campaign payout payroll with earnings & payment methods")
    @app_commands.describe(season="Optional season number (defaults to current season)")
    @app_commands.default_permissions(manage_guild=True)
    async def payouts(self, interaction: discord.Interaction, season: int = None):
        await interaction.response.defer(ephemeral=True)
        if not await is_admin(interaction):
            await interaction.followup.send("❌ Only admins can use this command.")
            return

        async with db.pool.acquire() as conn:
            gs = await conn.fetchrow("SELECT current_season FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
            current_season = gs['current_season'] if gs and gs['current_season'] else 1
            if season is not None:
                if season < 1 or season > current_season:
                    await interaction.followup.send(f"❌ Invalid season. Current season is {current_season}.")
                    return
                target_season = season
            else:
                target_season = current_season

        output, embed, filename_or_msg = await generate_payout_manifest_file(interaction.guild_id, target_season)
        if not output:
            await interaction.followup.send(filename_or_msg)
            return

        file = discord.File(fp=output, filename=filename_or_msg)
        
        # Try sending to DM, fallback to channel
        dm_sent = False
        try:
            output_dm = io.BytesIO(output.getvalue())
            dm_file = discord.File(fp=output_dm, filename=filename_or_msg)
            await interaction.user.send(content="📦 **Here is your Campaign Payout Manifest (Excel):**", embed=embed, file=dm_file)
            dm_sent = True
        except Exception:
            pass

        if dm_sent:
            await interaction.followup.send(content="✅ **Payout Manifest generated and sent to your DMs!** (Also attached below):", embed=embed, file=file)
        else:
            await interaction.followup.send(embed=embed, file=file)


async def generate_payout_manifest_file(guild_id: int, target_season: int):
    async with db.pool.acquire() as conn:
        gs = await conn.fetchrow("""
            SELECT budget_cpm, budget_currency, current_season, min_views_threshold, min_total_views_threshold, guild_name
            FROM guild_settings WHERE guild_id = $1
        """, guild_id)
        
        cpm = float(gs['budget_cpm'] or 0) if gs else 0.0
        curr = gs['budget_currency'] or "$" if gs else "$"
        threshold = gs['min_views_threshold'] or 0 if gs else 0
        total_threshold = gs.get('min_total_views_threshold') or 0 if gs else 0
        guild_name = gs['guild_name'] or "Campaign" if gs else "Campaign"

        rows = await conn.fetch("""
            WITH clipper_stats AS (
                SELECT 
                    s.user_id,
                    MAX(s.user_name) as display_name,
                    COUNT(*) as total_clips,
                    COUNT(CASE WHEN s.status = 'accepted' THEN 1 END) as accepted_clips,
                    COUNT(CASE WHEN s.status = 'accepted' AND ($3 <= 0 OR s.current_views >= $3) THEN 1 END) as qualifying_clips,
                    COALESCE(SUM(CASE WHEN s.status = 'accepted' AND ($3 <= 0 OR s.current_views >= $3) THEN s.current_views ELSE 0 END), 0) as qualifying_views,
                    COALESCE(SUM(CASE WHEN s.status = 'accepted' THEN s.current_views ELSE 0 END), 0) as total_accepted_views
                FROM submissions s
                WHERE s.guild_id = $1 AND COALESCE(s.season, 1) = $2
                GROUP BY s.user_id
                HAVING (
                    $4 > 0 AND COALESCE(SUM(CASE WHEN s.status = 'accepted' AND ($3 <= 0 OR s.current_views >= $3) THEN s.current_views ELSE 0 END), 0) >= $4
                ) OR (
                    $4 <= 0 AND (
                        COALESCE(SUM(CASE WHEN s.status = 'accepted' AND ($3 <= 0 OR s.current_views >= $3) THEN s.current_views ELSE 0 END), 0) > 0
                        OR COALESCE(SUM(CASE WHEN s.status = 'accepted' THEN s.current_views ELSE 0 END), 0) > 0
                    )
                )
            )
            SELECT 
                cs.*,
                pm.platform as payment_platform,
                pm.account_name,
                pm.account_number,
                pm.qr_url,
                pm.notes as payment_notes
            FROM clipper_stats cs
            LEFT JOIN LATERAL (
                SELECT platform, account_name, account_number, qr_url, notes
                FROM payment_methods
                WHERE user_id = cs.user_id
                ORDER BY is_default DESC, created_at DESC
                LIMIT 1
            ) pm ON true
            ORDER BY cs.qualifying_views DESC, cs.accepted_clips DESC
        """, guild_id, target_season, threshold, total_threshold)

    if not rows:
        return None, None, f"No accepted clippers found for Season {target_season}."

    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Season {target_season} Payouts"

    headers = [
        'Rank', 'Discord Username', 'Discord User ID', 'Qualifying Clips',
        'Total Accepted Clips', 'Qualifying Views', f'Rate CPM ({curr})',
        f'Total Payout Due ({curr})', 'Currency', 'Payment Method',
        'Account Name', 'Account Number', 'QR Code Link', 'Payment Notes', 'Payment Status'
    ]
    ws.append(headers)

    header_fill = PatternFill(start_color="1F2937", end_color="1F2937", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    total_payout = 0.0
    total_q_views = 0
    has_payment = 0
    missing_payment = 0

    for idx, r in enumerate(rows):
        rank = idx + 1
        q_views = int(r['qualifying_views'] or 0)
        total_q_views += q_views
        payout = (q_views / 1000.0) * cpm if cpm > 0 else 0.0
        total_payout += payout

        pm_platform = r['payment_platform'] or "⚠️ NOT CONFIGURED"
        if r['payment_platform']:
            has_payment += 1
        else:
            missing_payment += 1

        ws.append([
            rank,
            r['display_name'],
            str(r['user_id']),
            r['qualifying_clips'],
            r['accepted_clips'],
            q_views,
            cpm,
            round(payout, 2),
            curr,
            pm_platform,
            r['account_name'] or "",
            r['account_number'] or "",
            "Link" if r['qr_url'] else "",
            r['payment_notes'] or "",
            "Pending"
        ])

        if r['qr_url']:
            qr_cell = ws.cell(row=ws.max_row, column=13)
            qr_cell.hyperlink = r['qr_url']
            qr_cell.style = "Hyperlink"

    # Totals row
    tot_row = [
        'TOTAL', f"{len(rows)} Clippers", '', sum(r['qualifying_clips'] for r in rows),
        sum(r['accepted_clips'] for r in rows), total_q_views, cpm, round(total_payout, 2),
        curr, f"{has_payment} Configured / {missing_payment} Missing", '', '', '', '', ''
    ]
    ws.append(tot_row)
    tot_fill = PatternFill(start_color="E5E7EB", end_color="E5E7EB", fill_type="solid")
    tot_font = Font(name="Calibri", size=11, bold=True)
    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=ws.max_row, column=col_num)
        cell.fill = tot_fill
        cell.font = tot_font

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = col[0].column_letter
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = f"payouts_{guild_id}_season{target_season}_{datetime.datetime.now().strftime('%Y%m%d')}.xlsx"

    embed = discord.Embed(
        title=f"💳 Campaign Payout Manifest (Season {target_season})",
        color=discord.Color.green(),
        description=f"Generated payroll manifest for **{guild_name}**."
    )
    embed.add_field(name="👥 Total Eligible Clippers", value=f"**{len(rows)}** clippers", inline=True)
    embed.add_field(name="👀 Total Qualifying Views", value=f"**{total_q_views:,}** views", inline=True)
    embed.add_field(name="💰 Total Payout Due", value=f"**{curr}{total_payout:,.2f}** (@ {curr}{cpm:,.2f} CPM)", inline=True)
    embed.add_field(
        name="📋 Payment Methods Readiness",
        value=f"• ✅ **{has_payment}** clippers have payment info configured\n• ⚠️ **{missing_payment}** clippers missing payment method",
        inline=False
    )
    footer_parts = []
    if threshold > 0:
        footer_parts.append(f"videos ≥ {threshold:,} views")
    if total_threshold > 0:
        footer_parts.append(f"clipper total ≥ {total_threshold:,} views")
    if footer_parts:
        embed.set_footer(text=f"Calculated strictly for {', '.join(footer_parts)}.")

    return output, embed, filename

async def setup(bot):
    await bot.add_cog(PaymentsCog(bot))
