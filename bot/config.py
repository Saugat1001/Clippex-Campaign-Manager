import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")
DEV_GUILD_ID = os.getenv("DEV_GUILD_ID")
ERROR_WEBHOOK_URL = os.getenv("ERROR_WEBHOOK_URL")

if not DISCORD_TOKEN:
    raise ValueError("DISCORD_TOKEN is missing in environment variables.")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing in environment variables.")
