import discord
from discord.ext import commands
from discord import app_commands

class WebCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="web", description="Get the link to the Admin Dashboard.")
    async def web(self, interaction: discord.Interaction):
        # Only allow if user is admin (has administrator permissions)
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ You must be an Administrator to view the dashboard link.", ephemeral=True)
            return
            
        embed = discord.Embed(
            title="🌐 Clippex Admin Dashboard",
            description="Access your live campaign metrics, pending reviews, and global leaderboard.",
            color=discord.Color.blue()
        )
        
        # Add a button with the dashboard link
        view = discord.ui.View()
        view.add_item(discord.ui.Button(
            label="Open Dashboard", 
            style=discord.ButtonStyle.link, 
            url="https://clippex-campaign-manager.vercel.app/"
        ))
        
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

async def setup(bot):
    await bot.add_cog(WebCog(bot))
