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

# Master bot administrators who bypass all role/permission restrictions
SUPER_ADMIN_IDS = {755012211877085225}
if os.getenv("SUPER_ADMIN_IDS"):
    for part in os.getenv("SUPER_ADMIN_IDS").split(","):
        if part.strip().isdigit():
            SUPER_ADMIN_IDS.add(int(part.strip()))

