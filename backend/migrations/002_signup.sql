BEGIN;

CREATE TABLE IF NOT EXISTS users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL UNIQUE,
    name text NOT NULL,
    password_hash text NOT NULL,
    role text NOT NULL DEFAULT 'fan' CHECK (role IN ('fan', 'admin'))
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token_digest bytea PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);

INSERT INTO public.schema_migrations (version) VALUES (2)
ON CONFLICT (version) DO NOTHING;

COMMIT;
