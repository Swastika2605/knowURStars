-- knowUR.STARS PostgreSQL + PostGIS Analytical Warehouse Schema
-- Note: Operational user/auth tables remain logically separate from analytical datasets.

CREATE EXTENSION IF NOT EXISTS postgis;

-- Dimension Tables
\i dimensions.sql

-- Fact Tables
\i facts.sql
