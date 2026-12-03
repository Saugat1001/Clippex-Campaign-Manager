-- Migration 011: Minimum Total Views Threshold per Clipper
ALTER TABLE guild_settings
ADD COLUMN IF NOT EXISTS min_total_views_threshold BIGINT DEFAULT 0;
