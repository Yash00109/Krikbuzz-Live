BEGIN;
CREATE TABLE IF NOT EXISTS public.match_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_id text NOT NULL REFERENCES public.matches(id) ON DELETE CASCADE,
    kind text NOT NULL,
    after_seq bigint NOT NULL DEFAULT 0,
    payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS match_events_cursor_idx ON public.match_events(match_id, id);
INSERT INTO public.schema_migrations(version) VALUES (8) ON CONFLICT DO NOTHING;
COMMIT;
