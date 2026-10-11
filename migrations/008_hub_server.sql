CREATE TABLE IF NOT EXISTS hub_settings (
    guild_id BIGINT PRIMARY KEY,
    role_id BIGINT NOT NULL,
    announcement_channel_id BIGINT NULL,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);
