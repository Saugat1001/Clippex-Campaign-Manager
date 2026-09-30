CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id BIGINT PRIMARY KEY,
    admin_channel_id BIGINT,
    stats_channel_id BIGINT,
    backup_channel_id BIGINT NULL,
    clipper_role_id BIGINT,
    admin_role_id BIGINT NULL,
    last_stats_week DATE NULL,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS submissions (
    id BIGSERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    user_name TEXT,
    url TEXT NOT NULL,
    normalized_url TEXT NOT NULL,
    platform TEXT NOT NULL CHECK (platform IN ('youtube', 'tiktok', 'instagram')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected', 'withdrawn')),
    reject_reason TEXT NULL,
    reviewed_by BIGINT NULL,
    reviewed_at TIMESTAMPTZ NULL,
    admin_message_id BIGINT NULL,
    reminded_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- Partial unique index to enforce one pending/accepted per normalized_url per guild
CREATE UNIQUE INDEX IF NOT EXISTS unq_guild_normalized_url 
ON submissions (guild_id, normalized_url) 
WHERE status IN ('pending', 'accepted');

CREATE INDEX IF NOT EXISTS idx_submissions_guild_status_date 
ON submissions (guild_id, status, created_at);

CREATE INDEX IF NOT EXISTS idx_submissions_guild_user 
ON submissions (guild_id, user_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id BIGSERIAL PRIMARY KEY,
    guild_id BIGINT,
    actor_id BIGINT,
    action TEXT,
    submission_id BIGINT NULL,
    details JSONB,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Row Level Security setup (no public policies, just restricted to the bot user)
ALTER TABLE guild_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
