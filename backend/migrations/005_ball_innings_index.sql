BEGIN;

CREATE INDEX IF NOT EXISTS balls_innings_idx
    ON public.balls (match_id, cycle_id, innings, over_number);

INSERT INTO public.schema_migrations (version) VALUES (5)
ON CONFLICT (version) DO NOTHING;

COMMIT;
