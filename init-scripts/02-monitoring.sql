-- ==============================================================================
-- Monitoring Users and Permissions for NexaAI Workspace
-- ==============================================================================
-- Creates read-only users for Prometheus, Grafana, and other monitoring tools
-- ==============================================================================

-- Create monitoring user for Prometheus
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'prometheus') THEN
        CREATE ROLE prometheus WITH LOGIN PASSWORD '${PROMETHEUS_PASSWORD:-changeme}';
    END IF;
END
$$;

-- Grant connect permission
GRANT CONNECT ON DATABASE nexaai TO prometheus;

-- Grant usage on schemas
GRANT USAGE ON SCHEMA public TO prometheus;

-- Grant select on all tables in public schema
GRANT SELECT ON ALL TABLES IN SCHEMA public TO prometheus;

-- Grant select on all sequences
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO prometheus;

-- Grant execute on all functions
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO prometheus;

-- Default privileges for future objects
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO prometheus;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON SEQUENCES TO prometheus;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO prometheus;

-- Grant pg_monitor for built-in monitoring views
GRANT pg_monitor TO prometheus;

-- Create monitoring user for Grafana (read-only)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'grafana') THEN
        CREATE ROLE grafana WITH LOGIN PASSWORD '${GRAFANA_DB_PASSWORD:-changeme}';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE nexaai TO grafana;
GRANT USAGE ON SCHEMA public TO grafana;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO grafana;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO grafana;

ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO grafana;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON SEQUENCES TO grafana;

-- Create backup user
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'backup_user') THEN
        CREATE ROLE backup_user WITH LOGIN PASSWORD '${BACKUP_USER_PASSWORD:-changeme}';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE nexaai TO backup_user;
GRANT USAGE ON SCHEMA public TO backup_user;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO backup_user;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO backup_user;

-- Allow backup_user to run pg_dump
GRANT pg_read_all_data TO backup_user;

-- Create replication user (if using streaming replication)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'replicator') THEN
        CREATE ROLE replicator WITH REPLICATION LOGIN PASSWORD '${REPLICATOR_PASSWORD:-changeme}';
    END IF;
END
$$;

-- Set default transaction isolation for monitoring users
ALTER ROLE prometheus SET default_transaction_isolation = 'repeatable read';
ALTER ROLE grafana SET default_transaction_isolation = 'repeatable read';

-- Set statement timeout for monitoring users (prevent long-running queries)
ALTER ROLE prometheus SET statement_timeout = '30s';
ALTER ROLE grafana SET statement_timeout = '30s';

-- Create schema for monitoring views
CREATE SCHEMA IF NOT EXISTS monitoring;
GRANT USAGE ON SCHEMA monitoring TO prometheus, grafana;

-- Create helpful monitoring views
CREATE OR REPLACE VIEW monitoring.database_size AS
SELECT 
    pg_database.datname,
    pg_size_pretty(pg_database_size(pg_database.datname)) AS size,
    pg_database_size(pg_database.datname) AS size_bytes
FROM pg_database
WHERE pg_database.datname = 'nexaai';

CREATE OR REPLACE VIEW monitoring.table_sizes AS
SELECT 
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size,
    pg_total_relation_size(schemaname||'.'||tablename) AS size_bytes
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;

CREATE OR REPLACE VIEW monitoring.index_usage AS
SELECT 
    schemaname,
    tablename,
    indexname,
    idx_tup_read,
    idx_tup_fetch,
    idx_scan
FROM pg_stat_user_indexes
WHERE schemaname = 'public'
ORDER BY idx_scan DESC;

CREATE OR REPLACE VIEW monitoring.long_running_queries AS
SELECT 
    pid,
    now() - pg_stat_activity.query_start AS duration,
    state,
    query
FROM pg_stat_activity
WHERE state = 'active'
  AND now() - pg_stat_activity.query_start > interval '1 minute'
  AND query NOT LIKE '%pg_stat_activity%'
ORDER BY duration DESC;

CREATE OR REPLACE VIEW monitoring.blocking_queries AS
SELECT 
    blocked_locks.pid AS blocked_pid,
    blocked_activity.usename AS blocked_user,
    blocking_locks.pid AS blocking_pid,
    blocking_activity.usename AS blocking_user,
    blocked_activity.query AS blocked_statement,
    blocking_activity.query AS current_statement_in_blocking_process
FROM pg_catalog.pg_locks blocked_locks
JOIN pg_catalog.pg_stat_activity blocked_activity ON blocked_activity.pid = blocked_locks.pid
JOIN pg_catalog.pg_locks blocking_locks 
    ON blocking_locks.locktype = blocked_locks.locktype
    AND blocking_locks.database IS NOT DISTINCT FROM blocked_locks.database
    AND blocking_locks.relation IS NOT DISTINCT FROM blocked_locks.relation
    AND blocking_locks.page IS NOT DISTINCT FROM blocked_locks.page
    AND blocking_locks.tuple IS NOT DISTINCT FROM blocked_locks.tuple
    AND blocking_locks.virtualxid IS NOT DISTINCT FROM blocked_locks.virtualxid
    AND blocking_locks.transactionid IS NOT DISTINCT FROM blocked_locks.transactionid
    AND blocking_locks.classid IS NOT DISTINCT FROM blocked_locks.classid
    AND blocking_locks.objid IS NOT DISTINCT FROM blocked_locks.objid
    AND blocking_locks.objsubid IS NOT DISTINCT FROM blocked_locks.objsubid
    AND blocking_locks.pid != blocked_locks.pid
JOIN pg_catalog.pg_stat_activity blocking_activity ON blocking_activity.pid = blocking_locks.pid
WHERE NOT blocked_locks.granted;

GRANT SELECT ON ALL TABLES IN SCHEMA monitoring TO prometheus, grafana;
ALTER DEFAULT PRIVILEGES IN SCHEMA monitoring GRANT SELECT ON TABLES TO prometheus, grafana;