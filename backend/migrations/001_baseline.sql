BEGIN;

CREATE TABLE IF NOT EXISTS public.schema_migrations (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO public.schema_migrations (version) VALUES (1)
ON CONFLICT (version) DO NOTHING;

COMMIT;
