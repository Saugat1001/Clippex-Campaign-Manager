import os
import discord
from discord.ext import commands
from aiohttp import web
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
        self.web_runner = None

    async def _start_health_server(self):
        """Starts a lightweight web server for platforms requiring open ports (Hugging Face Spaces, Koyeb, Render)."""
        try:
            app = web.Application()
            async def health_handler(request):
                return web.json_response({
                    "status": "online",
                    "bot": str(self.user) if self.user else "starting",
                    "guilds": len(self.guilds) if self.is_ready() else 0
                })

            app.router.add_get("/", health_handler)
            app.router.add_get("/health", health_handler)

            self.web_runner = web.AppRunner(app)
            await self.web_runner.setup()
            port = int(os.environ.get("PORT", 7860))
            site = web.TCPSite(self.web_runner, "0.0.0.0", port)
            await site.start()
            log.info(f"Healthcheck web server started on 0.0.0.0:{port}")
        except Exception as e:
            log.warning(f"Could not start healthcheck web server: {e}")

    async def setup_hook(self):
        # Start keep-alive healthcheck server
        await self._start_health_server()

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

        # Sync slash commands globally
        synced = await self.tree.sync()
        log.info(f"Synced {len(synced)} slash commands globally")

    async def close(self):
        if self.web_runner:
            try:
                await self.web_runner.cleanup()
            except Exception as e:
                log.warning(f"Error cleaning up web runner: {e}")
        await db.close()
        await super().close()

bot = ClippexBot()

@bot.event
async def on_ready():
    log.info(f"Clippex Campaign Manager logged in as {bot.user} (ID: {bot.user.id})")
    
    # Clear any residual guild-level commands to prevent duplicate display in servers
    for guild in bot.guilds:
        try:
            guild_cmds = await bot.tree.fetch_commands(guild=guild)
            if guild_cmds:
                bot.tree.clear_commands(guild=guild)
                await bot.tree.sync(guild=guild)
                log.info(f"Cleared {len(guild_cmds)} duplicate guild-scoped commands in {guild.name}")
        except Exception as e:
            log.warning(f"Could not check guild commands for {guild.name}: {e}")

    try:
        async with db.pool.acquire() as conn:
            for guild in bot.guilds:
                icon_url = str(guild.icon.url) if guild.icon else None
                await conn.execute("""
                    UPDATE guild_settings
                    SET guild_name = COALESCE(guild_name, $1),
                        guild_icon = COALESCE($2, guild_icon),
                        updated_at = now()
                    WHERE guild_id = $3
                """, guild.name, icon_url, guild.id)
        log.info("Synced guild details to database successfully.")
    except Exception as e:
        log.error(f"Error syncing guild details on ready: {e}")

@bot.event
async def on_guild_update(before: discord.Guild, after: discord.Guild):
    try:
        icon_url = str(after.icon.url) if after.icon else None
        async with db.pool.acquire() as conn:
            await conn.execute("""
                UPDATE guild_settings
                SET guild_name = $1,
                    guild_icon = $2,
                    updated_at = now()
                WHERE guild_id = $3
            """, after.name, icon_url, after.id)
    except Exception as e:
        log.error(f"Error updating guild details on change: {e}")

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
