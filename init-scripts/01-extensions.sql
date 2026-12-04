-- ==============================================================================
-- Database Extensions for NexaAI Workspace
-- ==============================================================================
-- Enables required PostgreSQL extensions
-- ==============================================================================

-- Enable pgvector for vector similarity search
CREATE EXTENSION IF NOT EXISTS vector;

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enable pgcrypto for cryptographic functions
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Enable pg_trgm for text similarity
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Enable btree_gin for GIN indexes on btree types
CREATE EXTENSION IF NOT EXISTS btree_gin;

-- Enable btree_gist for GiST indexes on btree types
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- Enable citext for case-insensitive text
CREATE EXTENSION IF NOT EXISTS citext;

-- Enable hstore for key-value storage
CREATE EXTENSION IF NOT EXISTS hstore;

-- Enable intarray for integer array operations
CREATE EXTENSION IF NOT EXISTS intarray;

-- Enable ltree for hierarchical data
CREATE EXTENSION IF NOT EXISTS ltree;

-- Enable pg_stat_statements for query statistics
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

-- Configure pg_stat_statements
ALTER SYSTEM SET pg_stat_statements.track = 'all';
ALTER SYSTEM SET pg_stat_statements.max = 10000;
ALTER SYSTEM SET pg_stat_statements.track_utility = off;
ALTER SYSTEM SET pg_stat_statements.save = on;

-- Reload configuration
SELECT pg_reload_conf();