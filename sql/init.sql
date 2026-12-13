\getenv dbz_password DEBEZIUM_PASSWORD
CREATE ROLE debezium WITH LOGIN REPLICATION PASSWORD :'dbz_password';
GRANT CONNECT ON DATABASE commandes TO debezium;
GRANT USAGE ON SCHEMA public TO debezium;

CREATE TABLE public.commandes (
    id BIGSERIAL PRIMARY KEY,
    client_id INTEGER NOT NULL,
    montant NUMERIC(10, 2) NOT NULL CHECK (montant >= 0),
    statut VARCHAR(20) NOT NULL CHECK (statut IN ('EN_ATTENTE', 'PAYEE', 'EXPEDIEE', 'ANNULEE')),
    date_creation TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.commandes REPLICA IDENTITY FULL;
GRANT SELECT ON public.commandes TO debezium;
GRANT USAGE, SELECT ON SEQUENCE public.commandes_id_seq TO debezium;
CREATE PUBLICATION dbz_publication_commandes FOR TABLE public.commandes;

INSERT INTO public.commandes (client_id, montant, statut) VALUES
    (101, 249.90, 'EN_ATTENTE'),
    (102, 89.50, 'PAYEE');
