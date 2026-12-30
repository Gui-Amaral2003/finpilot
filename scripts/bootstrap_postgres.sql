-- FinPilot local. Executar como finpilot, pelo psql do Compose.
-- Nao habilita logins nem altera senhas. O Alembic gerencia as tabelas depois.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog;

DO $bootstrap$
DECLARE
    role_name text;
    marker constant text := 'finpilot local bootstrap v1';
BEGIN
    IF current_database() <> 'finpilot' OR current_user <> 'finpilot' THEN
        RAISE EXCEPTION 'Expected finpilot local administrator and database';
    END IF;

    FOREACH role_name IN ARRAY ARRAY['finpilot_migrator', 'finpilot_app'] LOOP
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format(
                'CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',
                role_name
            );
            EXECUTE format('COMMENT ON ROLE %I IS %L', role_name, marker);
        ELSIF EXISTS (
            SELECT FROM pg_roles r WHERE r.rolname = role_name AND (
                shobj_description(r.oid, 'pg_authid') IS DISTINCT FROM marker
                OR r.rolsuper OR r.rolcreatedb OR r.rolcreaterole
                OR r.rolreplication OR r.rolbypassrls
                OR EXISTS (SELECT FROM pg_auth_members m WHERE m.member = r.oid)
            )
        ) THEN
            RAISE EXCEPTION 'Unmanaged or privileged role: %', role_name;
        END IF;

        IF has_database_privilege(role_name, current_database(), 'CREATE')
           OR EXISTS (SELECT FROM pg_namespace n WHERE n.nspname = 'public'
                      AND has_schema_privilege(role_name, n.oid, 'CREATE')) THEN
            RAISE EXCEPTION 'Unexpected CREATE privilege: %', role_name;
        END IF;
    END LOOP;

    IF NOT EXISTS (SELECT FROM pg_namespace WHERE nspname = 'metadata') THEN
        CREATE SCHEMA metadata AUTHORIZATION finpilot_migrator;
    ELSIF NOT EXISTS (
        SELECT FROM pg_namespace
        WHERE nspname = 'metadata' AND nspowner = 'finpilot_migrator'::regrole
    ) THEN
        RAISE EXCEPTION 'Unexpected metadata owner';
    END IF;

    IF has_schema_privilege('finpilot_app', 'metadata', 'CREATE') THEN
        RAISE EXCEPTION 'Unexpected CREATE privilege in metadata';
    END IF;
END
$bootstrap$;

GRANT CONNECT ON DATABASE finpilot TO finpilot_migrator, finpilot_app;
GRANT USAGE ON SCHEMA metadata TO finpilot_app;

SELECT rolname AS role_name, rolcanlogin AS can_login,
       has_database_privilege(rolname, current_database(), 'CONNECT') AS db_connect,
       has_schema_privilege(rolname, 'metadata', 'USAGE') AS schema_usage,
       has_schema_privilege(rolname, 'metadata', 'CREATE') AS schema_create
FROM pg_roles
WHERE rolname IN ('finpilot_migrator', 'finpilot_app')
ORDER BY rolname;
COMMIT;
