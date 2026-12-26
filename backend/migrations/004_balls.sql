BEGIN;

CREATE TABLE IF NOT EXISTS public.match_ball_sequences (
    match_id text PRIMARY KEY REFERENCES public.matches (id),
    last_seq bigint NOT NULL CHECK (last_seq > 0)
);

CREATE TABLE IF NOT EXISTS public.balls (
    match_id text NOT NULL REFERENCES public.matches (id),
    seq bigint NOT NULL CHECK (seq > 0),
    cycle_id bigint NOT NULL CHECK (cycle_id > 0),
    innings integer NOT NULL CHECK (innings > 0),
    over_number integer NOT NULL CHECK (over_number > 0),
    batter text NOT NULL CHECK (btrim(batter) <> ''),
    bowler text NOT NULL CHECK (btrim(bowler) <> ''),
    batter_runs integer NOT NULL CHECK (batter_runs >= 0),
    extra_runs integer NOT NULL CHECK (extra_runs >= 0),
    extra_type text,
    is_legal boolean NOT NULL,
    is_wicket boolean NOT NULL,
    "timestamp" timestamptz NOT NULL,
    PRIMARY KEY (match_id, seq),
    CHECK (
        (extra_runs = 0 AND extra_type IS NULL)
        OR (extra_runs > 0 AND extra_type IS NOT NULL AND btrim(extra_type) <> '')
    )
);

INSERT INTO public.schema_migrations (version) VALUES (4)
ON CONFLICT (version) DO NOTHING;

COMMIT;
