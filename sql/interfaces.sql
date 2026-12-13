\getenv lecture CDC_READER
BEGIN;
SET LOCAL lock_timeout='10s';
ALTER TABLE public.commandes
 ADD COLUMN IF NOT EXISTS devise varchar(3),
 ADD COLUMN IF NOT EXISTS date_modification timestamptz,
 ADD COLUMN IF NOT EXISTS cle_test varchar(64);
SELECT 'CREATE ROLE cdc_lecture LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='cdc_lecture') \gexec
ALTER ROLE cdc_lecture PASSWORD :'lecture';
ALTER ROLE cdc_lecture SET default_transaction_read_only = on;
GRANT USAGE ON SCHEMA public TO cdc_lecture;
GRANT SELECT ON public.commandes TO cdc_lecture;
SELECT current_database()='commandes' AS sur_source \gset
\if :sur_source
\getenv boutique CDC_SHOP
CREATE UNIQUE INDEX IF NOT EXISTS commandes_cle_test ON public.commandes(cle_test);
ALTER TABLE public.commandes ALTER COLUMN devise SET DEFAULT 'MAD';
ALTER TABLE public.commandes ALTER COLUMN date_modification SET DEFAULT now();
SELECT 'CREATE ROLE cdc_boutique LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='cdc_boutique') \gexec
ALTER ROLE cdc_boutique PASSWORD :'boutique';
GRANT USAGE ON SCHEMA public TO cdc_boutique;
GRANT USAGE ON SEQUENCE public.commandes_id_seq TO cdc_boutique;
GRANT SELECT, INSERT(client_id,montant,statut,devise,cle_test), UPDATE(statut,montant,date_modification), DELETE ON public.commandes TO cdc_boutique;
CREATE OR REPLACE FUNCTION public.proteger_tests() RETURNS trigger LANGUAGE plpgsql AS $body$
BEGIN
 IF current_user='cdc_boutique' THEN
  IF TG_OP <> 'INSERT' AND (OLD.cle_test IS NULL OR OLD.cle_test NOT LIKE 'ui-%') THEN
   RAISE EXCEPTION 'Commande protegee';
  END IF;
  IF TG_OP <> 'DELETE' AND (NEW.cle_test IS NULL OR NEW.cle_test NOT LIKE 'ui-%' OR NEW.devise IS DISTINCT FROM 'MAD') THEN
   RAISE EXCEPTION 'Reference de test requise';
  END IF;
 END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF;
 NEW.date_modification=now();
 RETURN NEW;
END; $body$;
CREATE OR REPLACE TRIGGER controle_boutique BEFORE INSERT OR UPDATE OR DELETE ON public.commandes
 FOR EACH ROW EXECUTE FUNCTION public.proteger_tests();
\endif
COMMIT;
