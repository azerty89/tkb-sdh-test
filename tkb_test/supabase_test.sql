-- Only apply in a dedicated TEST project. No access through the public API.
BEGIN;
CREATE SCHEMA IF NOT EXISTS tkb_sdh_test;
REVOKE ALL ON SCHEMA tkb_sdh_test FROM PUBLIC;
CREATE TABLE IF NOT EXISTS tkb_sdh_test.calendar (
    source text PRIMARY KEY,
    rev text NOT NULL,
    body text NOT NULL CHECK (octet_length(body) <= 500000),
    saved_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE tkb_sdh_test.calendar ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON tkb_sdh_test.calendar FROM PUBLIC;
COMMIT;
