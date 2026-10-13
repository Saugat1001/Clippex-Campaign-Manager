-- Migration 009: Campaign Seasons & Reopening
ALTER TABLE guild_settings 
ADD COLUMN IF NOT EXISTS current_season INT NOT NULL DEFAULT 1;

ALTER TABLE submissions 
ADD COLUMN IF NOT EXISTS season INT NOT NULL DEFAULT 1;

CREATE INDEX IF NOT EXISTS idx_submissions_guild_season_status 
ON submissions (guild_id, season, status);
