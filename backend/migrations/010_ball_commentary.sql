BEGIN;
CREATE TABLE IF NOT EXISTS public.ball_commentary (
    match_id text NOT NULL,
    seq bigint NOT NULL,
    text text CHECK (char_length(text) BETWEEN 1 AND 240),
    attempts integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    PRIMARY KEY (match_id, seq),
    FOREIGN KEY (match_id, seq) REFERENCES public.balls(match_id, seq) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ball_commentary_pending_idx
    ON public.ball_commentary(next_attempt_at, match_id, seq) WHERE text IS NULL;
INSERT INTO public.ball_commentary(match_id, seq)
SELECT match_id, seq FROM public.balls ON CONFLICT DO NOTHING;
INSERT INTO public.schema_migrations(version) VALUES (10) ON CONFLICT DO NOTHING;
COMMIT;
