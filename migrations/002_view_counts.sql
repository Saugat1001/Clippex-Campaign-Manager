-- Add view columns to submissions
ALTER TABLE submissions
ADD COLUMN IF NOT EXISTS views_at_submit bigint null,
ADD COLUMN IF NOT EXISTS views_at_accept bigint null,
ADD COLUMN IF NOT EXISTS current_views bigint null,
ADD COLUMN IF NOT EXISTS views_updated_at timestamptz null,
ADD COLUMN IF NOT EXISTS views_status text not null default 'pending_fetch' check (views_status in ('pending_fetch','ok','failed','unavailable')),
ADD COLUMN IF NOT EXISTS views_fail_count int not null default 0;

CREATE INDEX IF NOT EXISTS idx_submissions_views_refresh ON submissions (status, views_updated_at);
