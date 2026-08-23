-- Per-database Postgres settings.
--
-- This machine runs one Postgres instance shared by several projects. That is
-- deliberate: `shared_buffers` is a single cache pool serving every database,
-- so one instance with a large pool is strictly more memory-efficient than N
-- instances each reserving their own. Separate *databases* already give the
-- isolation that matters — schema, permissions, backup, and DROP DATABASE.
--
-- What sharing an instance should NOT mean is that one project's appetite sets
-- everyone's defaults. postgresql.conf therefore holds modest per-query limits
-- plus the machine-wide facts (buffer pool size, disk speed), and each database
-- that needs something different asks for it here.
--
-- Settings apply to NEW connections; existing sessions keep what they started
-- with. No restart or reload is needed.
--
--   psql -d postgres -f scripts/tune_databases.sql
--
-- Inspect what is set:  SELECT datname, setconfig FROM pg_db_role_setting s
--                       JOIN pg_database d ON d.oid = s.setdatabase;
-- Undo one:             ALTER DATABASE x RESET work_mem;

-- ---------------------------------------------------------------------------
-- property_cortex — 16GB, 29.6m sales, heavy analytical queries
-- ---------------------------------------------------------------------------
-- The 15.8m-row GROUP BY that builds H3 cell centroids spilled to 8 disk
-- partitions at the old 4MB work_mem. Sorts and hash joins at this row count
-- are the normal case here, not the exception.
ALTER DATABASE property_cortex SET work_mem = '64MB';

-- Index builds over 15.7m properties and VACUUM after a 29.6m-row load.
ALTER DATABASE property_cortex SET maintenance_work_mem = '1GB';

-- Table scans here are genuinely large enough for extra workers to pay for
-- themselves; on a 16MB database they would just add coordination overhead.
ALTER DATABASE property_cortex SET max_parallel_workers_per_gather = 4;

-- A stray unbounded analytical query should not be able to occupy the machine
-- indefinitely. Generous, because legitimate work here does run for minutes —
-- the amenity feature build is measured in tens of minutes — but not unbounded.
ALTER DATABASE property_cortex SET statement_timeout = '4h';

-- ---------------------------------------------------------------------------
-- Everything else — small databases that inherit the modest global defaults
-- ---------------------------------------------------------------------------
-- npi_dev (16MB), mlflow (7MB) and property_cortex_test (16MB) are three orders
-- of magnitude smaller and need nothing special. They are named explicitly with
-- a tighter timeout rather than left implicit, so that a runaway query in a
-- scratch database cannot sit on the shared buffer pool for hours.
ALTER DATABASE npi_dev SET statement_timeout = '10min';
ALTER DATABASE mlflow SET statement_timeout = '5min';

-- The test database is recreated by the suite, so it wants fast, small
-- operations and no patience for a hung query.
ALTER DATABASE property_cortex_test SET work_mem = '16MB';
ALTER DATABASE property_cortex_test SET statement_timeout = '2min';
