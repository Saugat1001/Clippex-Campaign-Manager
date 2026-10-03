ALTER TABLE guild_settings ADD COLUMN IF NOT EXISTS milestone_channel_id BIGINT;
ALTER TABLE submissions ADD COLUMN IF NOT EXISTS last_milestone INT DEFAULT 0;
