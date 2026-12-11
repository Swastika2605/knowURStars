-- knowUR.STARS PostgreSQL + PostGIS Analytical Warehouse Schema
-- Note: Operational user/auth tables remain logically separate from analytical datasets.

CREATE EXTENSION IF NOT EXISTS postgis;

-- Dimension Tables
\ir dimensions.sql

-- Fact Tables
\ir facts.sql
