import discord
from discord import app_commands
from discord.ext import commands
from bot.db import db
from bot.views.pagination import PaginationView
from bot.services.export import generate_csv, generate_xlsx, generate_pdf
import logging
from datetime import datetime

log = logging.getLogger(__name__)

async def is_admin(interaction: discord.Interaction) -> bool:
    if interaction.user.guild_permissions.manage_guild:
        return True
    async with db.pool.acquire() as conn:
        settings = await conn.fetchrow("SELECT admin_role_id FROM guild_settings WHERE guild_id = $1", interaction.guild_id)
    if settings and settings['admin_role_id'] and settings['admin_role_id'] in [r.id for r in interaction.user.roles]:
        return True
    return False

class AdminCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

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
                SELECT url, status, platform, created_at FROM submissions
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
                    lines.append(f"[{date_str}] {row['platform'].upper()} - {row['status'].upper()}")
                    lines.append(row['url'])
                    lines.append("")
                    
                file_data = io.BytesIO("\n".join(lines).encode('utf-8'))
                file = discord.File(fp=file_data, filename=f"{member.name}_links.txt")
                await interaction.followup.send(embed=embed, file=file)
            else:
                await interaction.followup.send(embed=embed)

    @app_commands.command(name="users", description="List all users and their submission stats.")
    async def users_list(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            count = await conn.fetchval("""
                SELECT COUNT(DISTINCT user_id) 
                FROM submissions 
                WHERE guild_id = $1
            """, interaction.guild_id)
            
            if count == 0:
                await interaction.followup.send("No users have submitted clips yet.")
                return

            async def get_page(page: int):
                offset = (page - 1) * 10
                rows = await db.pool.fetch("""
                    SELECT 
                        user_id,
                        MAX(user_name) as display_name,
                        COUNT(*) as total,
                        COUNT(CASE WHEN status = 'accepted' THEN 1 END) as accepted,
                        COUNT(CASE WHEN status = 'rejected' THEN 1 END) as rejected,
                        COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending
                    FROM submissions
                    WHERE guild_id = $1
                    GROUP BY user_id
                    ORDER BY accepted DESC, total DESC
                    LIMIT 10 OFFSET $2
                """, interaction.guild_id, offset)
                
                embed = discord.Embed(
                    title="🏆 User Submission Leaderboard", 
                    description=f"Total Active Clippers: **{count}**", 
                    color=discord.Color.gold()
                )
                
                for i, r in enumerate(rows):
                    rank = offset + i + 1
                    medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else f"`#{rank}`"
                    
                    val = (
                        f"<@{r['user_id']}>\n"
                        f"✅ **{r['accepted']}** Accepted  |  ❌ **{r['rejected']}** Rejected  |  ⏳ **{r['pending']}** Pending\n"
                        f"📊 **{r['total']}** Total Submissions"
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

    @app_commands.command(name="users", description="List all users and their submission stats.")
    async def users_list(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        async with db.pool.acquire() as conn:
            count = await conn.fetchval("""
                SELECT COUNT(DISTINCT user_id) 
                FROM submissions 
                WHERE guild_id = $1
            """, interaction.guild_id)
            
            if count == 0:
                await interaction.followup.send("No users have submitted clips yet.")
                return

            async def get_page(page: int):
                offset = (page - 1) * 10
                rows = await conn.fetch("""
                    SELECT 
                        user_id,
                        MAX(user_name) as display_name,
                        COUNT(*) as total,
                        COUNT(CASE WHEN status = 'accepted' THEN 1 END) as accepted,
                        COUNT(CASE WHEN status = 'rejected' THEN 1 END) as rejected,
                        COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending
                    FROM submissions
                    WHERE guild_id = $1
                    GROUP BY user_id
                    ORDER BY accepted DESC, total DESC
                    LIMIT 10 OFFSET $2
                """, interaction.guild_id, offset)
                
                embed = discord.Embed(title="User Submission Leaderboard", description=f"Total Users: {count}", color=discord.Color.blurple())
                for r in rows:
                    embed.add_field(
                        name=f"{r['display_name']} (<@{r['user_id']}>)", 
                        value=f"Total: **{r['total']}** | Accepted: **{r['accepted']}** | Rejected: **{r['rejected']}** | Pending: **{r['pending']}**", 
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
    async def export(self, interaction: discord.Interaction, status: str = None, format: app_commands.Choice[str] = None):
        await interaction.response.defer(ephemeral=True)
        
        format_val = format.value if format else "csv"
        
        conds = ["guild_id = $1"]
        args = [interaction.guild_id]
        if status:
            args.append(status)
            conds.append(f"status = $2")
            
        async with db.pool.acquire() as conn:
            rows = await conn.fetch(f"SELECT * FROM submissions WHERE {' AND '.join(conds)} ORDER BY created_at DESC", *args)
            
        if not rows:
            await interaction.followup.send("No data to export.")
            return
            
        if format_val == 'csv':
            file_data = generate_csv(rows)
            filename = f"export_{interaction.guild_id}_{datetime.now().strftime('%Y%m%d')}.csv"
        elif format_val == 'xlsx':
            file_data = generate_xlsx(rows)
            filename = f"export_{interaction.guild_id}_{datetime.now().strftime('%Y%m%d')}.xlsx"
        else:
            file_data = generate_pdf(rows)
            filename = f"export_{interaction.guild_id}_{datetime.now().strftime('%Y%m%d')}.pdf"
            
        file = discord.File(fp=file_data, filename=filename)
        await interaction.followup.send(file=file)

async def setup(bot):
    await bot.add_cog(AdminCog(bot))
