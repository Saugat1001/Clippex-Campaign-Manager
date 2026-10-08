import discord
from discord.ext import commands
import logging
import traceback
from bot.config import DISCORD_TOKEN, DEV_GUILD_ID, ERROR_WEBHOOK_URL
from bot.db import db
from bot.views.review_view import AcceptButton, RequestChangesButton, ReReviewButton, RejectButton

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("clippex")

class ClippexBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.presences = True
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        # Connect to DB and run migrations
        await db.connect()
        await db.run_migrations()

        # Load cogs
        cogs = ['bot.cogs.setup', 'bot.cogs.submit', 'bot.cogs.mysubmissions', 'bot.cogs.admin', 'bot.cogs.jobs', 'bot.cogs.views_job', 'bot.cogs.web', 'bot.cogs.leveling', 'bot.cogs.help', 'bot.cogs.payments']
        for cog in cogs:
            await self.load_extension(cog)

        self.add_dynamic_items(AcceptButton)
        self.add_dynamic_items(RequestChangesButton)
        self.add_dynamic_items(ReReviewButton)
        self.add_dynamic_items(RejectButton)

        # Sync slash commands
        if DEV_GUILD_ID:
            guild = discord.Object(id=int(DEV_GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info(f"Synced commands to dev guild {DEV_GUILD_ID}")
        else:
            await self.tree.sync()
            log.info("Synced commands globally")

    async def close(self):
        await db.close()
        await super().close()

bot = ClippexBot()

@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
    log.error(f"Command error in {interaction.command.name if interaction.command else 'unknown'}: {error}")
    traceback.print_exception(type(error), error, error.__traceback__)
    
    msg = "An error occurred while processing your command."
    if isinstance(error, discord.app_commands.CheckFailure):
        msg = "You don't have permission to use this command or a check failed."
    elif isinstance(error, discord.app_commands.CommandOnCooldown):
        msg = str(error)
    
    if not interaction.response.is_done():
        await interaction.response.send_message(msg, ephemeral=True)
    else:
        await interaction.followup.send(msg, ephemeral=True)

def run():
    bot.run(DISCORD_TOKEN)

if __name__ == "__main__":
    run()
