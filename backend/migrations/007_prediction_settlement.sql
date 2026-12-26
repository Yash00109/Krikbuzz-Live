BEGIN;

ALTER TABLE public.predictions
    ADD COLUMN IF NOT EXISTS actual_bucket text CHECK (actual_bucket IN ('0-5', '6-10', '11+')),
    ADD COLUMN IF NOT EXISTS points integer CHECK (points IN (0, 3, 10)),
    ADD COLUMN IF NOT EXISTS settled_at timestamptz;

INSERT INTO public.schema_migrations (version) VALUES (7)
ON CONFLICT (version) DO NOTHING;

COMMIT;
