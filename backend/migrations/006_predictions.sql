BEGIN;

CREATE TABLE IF NOT EXISTS public.predictions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_id text NOT NULL REFERENCES public.matches (id) ON DELETE CASCADE,
    user_id bigint NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
    cycle_id bigint NOT NULL CHECK (cycle_id > 0),
    innings integer NOT NULL CHECK (innings > 0),
    over_number integer NOT NULL CHECK (over_number > 0),
    bucket text NOT NULL CHECK (bucket IN ('0-5', '6-10', '11+')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (match_id, cycle_id, innings, over_number, user_id)
);

INSERT INTO public.schema_migrations (version) VALUES (6)
ON CONFLICT (version) DO NOTHING;

COMMIT;
