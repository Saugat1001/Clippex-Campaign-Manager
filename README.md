---
title: Clippex Campaign Manager
emoji: 🎬
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
---

# Clippex Campaign Manager

A complete, production-ready Discord bot for managing video clip submissions across multiple servers. Features persistent review queues, analytics, deduplication, and automated background jobs.

## 1. Create the Discord Application

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications).
2. Click **New Application** and name it "Clippex Campaign Manager".
3. Navigate to the **Bot** tab on the left.
4. **Privileged Gateway Intents**: Do not enable any. This bot uses only default intents and slash commands.
5. Go to **OAuth2 > URL Generator**.
6. Check `bot` and `applications.commands`.
7. Under Bot Permissions, check:
   - Read Messages/View Channels
   - Send Messages
   - Embed Links
   - Attach Files
   - Read Message History
8. Copy the generated URL and use it to invite the bot to your server.
9. Go back to the **Bot** tab and click **Reset Token**. Copy this token; you will need it later as `DISCORD_TOKEN`.

## 2. Setup Database (Supabase)

1. Go to [Supabase](https://supabase.com/) and create a new free project.
2. Wait for the database to provision.
3. Go to **Project Settings > Database**.
4. Under **Connection string**, make sure "Use connection pooling" is checked, and select **Session** mode.
5. Copy the URI. It will look something like `postgresql://postgres.[project-ref]:[password]@aws-0-[region].pooler.supabase.com:5432/postgres`.
6. Replace `[password]` with your database password. This is your `DATABASE_URL`.

## 3. GitHub Setup

1. Create a private repository on GitHub.
2. Push this code to the repository. The included `.github/workflows/tests.yml` will automatically run tests on every push.

## 4. Deploy to Railway

1. Go to [Railway](https://railway.app/) and create a new project.
2. Select **Deploy from GitHub repo** and choose your private repository.
3. Once added, click on the service in Railway, go to **Variables**, and add:
   - `DISCORD_TOKEN` = (Your Discord Bot Token)
   - `DATABASE_URL` = (Your Supabase connection string)
   - `YOUTUBE_API_KEY` = (Google Cloud API Key with YouTube Data API v3 enabled)
   - `VIEW_REFRESH_HOURS` = (Optional, defaults to 3. How often accepted clips check for new views)
   - `VIEW_REFRESH_MAX_AGE_DAYS` = (Optional, defaults to 0 (no limit). Stops checking views for clips older than this)

4. Go to **Settings > Deployments** and ensure the Region is as close to your Supabase region as possible to reduce latency.
5. Railway will automatically build the Dockerfile and deploy the bot. Check the **View Logs** button to confirm it connected successfully and synced commands.

## 5. Usage & Setup in Discord

Once the bot is online in your server:
1. Ensure your server has roles for clippers (e.g., `@Clipper`) and admins, as well as channels for `#review-queue` and `#stats`.
2. Run `/setup` (requires Manage Server permission).
3. The bot is ready! Users with the clipper role can now use `/submit`.

## 6. Railway Resource Management & Redeploys

- **Cost Management**: Railway bills by resource usage. This bot is extremely lightweight (idle memory < 60MB). To avoid surprises, go to Railway **Billing** and set a **Usage Limit**.
- **Redeploys**: To update the bot, push code changes to GitHub. Railway will automatically build and redeploy. The database migration lock ensures smooth rollouts.
- **Rollbacks**: If a deploy fails, go to Railway **Deployments**, find the previous successful deploy, click the three dots, and select **Redeploy**.

## 7. Troubleshooting

- **Slash commands not showing up**: They can take up to an hour to sync globally. For instant syncing during development, set a `DEV_GUILD_ID` environment variable. Also, ensure you authorized the bot with the `applications.commands` scope.
- **Database Connection Errors**: Verify your Supabase URL is the **Session pooler** string (port 5432) and includes the correct password.
- **Bot cannot send DMs**: If a user has Server DMs disabled, the bot will post a fallback message in the admin channel when a clip is rejected.
- **Supabase Paused**: Free Supabase projects pause after a week of inactivity. The bot includes an automated keep-alive job to prevent this, but if it happens, go to the Supabase dashboard and click "Restore".
