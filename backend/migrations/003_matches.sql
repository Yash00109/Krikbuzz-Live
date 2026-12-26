BEGIN;

CREATE TABLE IF NOT EXISTS public.matches (
    id text PRIMARY KEY,
    name text NOT NULL
);

INSERT INTO public.matches (id, name) VALUES ('demo', 'Demo Match')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.schema_migrations (version) VALUES (3)
ON CONFLICT (version) DO NOTHING;

COMMIT;
