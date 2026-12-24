-- The day the source last refreshed its data, as the source itself reports it. This can be days
-- before we ran, so the next run starts from this date and not from started_at.
ALTER TABLE runs ADD COLUMN IF NOT EXISTS data_date DATE;
