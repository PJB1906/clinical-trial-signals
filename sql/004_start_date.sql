-- When a trial started, or is planned to start. The type is ACTUAL or ESTIMATED.
ALTER TABLE trials ADD COLUMN IF NOT EXISTS start_date DATE;
ALTER TABLE trials ADD COLUMN IF NOT EXISTS start_date_type TEXT;
