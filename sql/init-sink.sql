\getenv sink_password SINK_PASSWORD
SELECT 'CREATE ROLE sink_user LOGIN' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='sink_user') \gexec
ALTER ROLE sink_user PASSWORD :'sink_password';
GRANT CONNECT ON DATABASE commandes_cible TO sink_user;
GRANT USAGE ON SCHEMA public TO sink_user;

CREATE TABLE IF NOT EXISTS public.commandes (
    id BIGINT PRIMARY KEY,
    client_id INTEGER NOT NULL,
    montant NUMERIC(10, 2) NOT NULL,
    statut VARCHAR(20) NOT NULL,
    date_creation TIMESTAMPTZ NOT NULL
);

GRANT SELECT, INSERT, UPDATE, DELETE ON public.commandes TO sink_user;
