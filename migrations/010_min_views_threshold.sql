-- Migration 010: Minimum Views Threshold for Video Payout & Leaderboard Ranking
ALTER TABLE guild_settings 
ADD COLUMN IF NOT EXISTS min_views_threshold BIGINT DEFAULT 0;
