-- AyurSutra Phase 0: Database Roles and Least-Privilege Setup
-- PRD Section 6.2 (P0-DB-2)
-- Two roles:
-- 1. ayursutra_owner: Runs migrations, owns schema and tables.
-- 2. ayursutra_app: Application runtime role, no ALTER/DROP rights.

DO $$
BEGIN
    -- Create owner role for running migrations
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ayursutra_owner') THEN
        CREATE ROLE ayursutra_owner WITH LOGIN PASSWORD 'ayursutra_owner_pass';
    END IF;

    -- Create application role with least privileges
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ayursutra_app') THEN
        CREATE ROLE ayursutra_app WITH LOGIN PASSWORD 'ayursutra_app_pass';
    END IF;
END $$;

-- Allow connections to the database
GRANT CONNECT ON DATABASE ayursutra TO ayursutra_owner;
GRANT CONNECT ON DATABASE ayursutra TO ayursutra_app;

-- Grant schema ownership and migration permissions to owner
ALTER SCHEMA public OWNER TO ayursutra_owner;
GRANT USAGE, CREATE ON SCHEMA public TO ayursutra_owner;

-- Application role: USAGE only on schema, no CREATE (cannot create tables)
GRANT USAGE ON SCHEMA public TO ayursutra_app;
REVOKE CREATE ON SCHEMA public FROM ayursutra_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Default privileges for tables created by owner in schema public
ALTER DEFAULT PRIVILEGES FOR ROLE ayursutra_owner IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ayursutra_app;

ALTER DEFAULT PRIVILEGES FOR ROLE ayursutra_owner IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO ayursutra_app;

ALTER DEFAULT PRIVILEGES FOR ROLE ayursutra_owner IN SCHEMA public
    GRANT EXECUTE ON FUNCTIONS TO ayursutra_app;
