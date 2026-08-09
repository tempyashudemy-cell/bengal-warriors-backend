-- =============================================================================
-- Migration: 001_tournament_foundation
-- Created:   2026-08-09
-- Tables:    teams, points_table, tournament_settings
-- Helpers:   public.get_my_role()  (SECURITY DEFINER, not a public RPC)
--            public.set_updated_at() trigger function
-- RLS:       enabled + policies on all three tables
-- Seed:      5 teams (guarded), 5 points rows, 4 settings rows
-- Safe to inspect: no credentials, tokens, or private data referenced.
-- =============================================================================


-- -----------------------------------------------------------------------------
-- SECTION 1 — RLS HELPER FUNCTION: get_my_role()
--
-- Returns the role of the currently authenticated Supabase user by looking up
-- profiles.id = auth.uid().
--
-- profiles.id  — the Supabase Auth UUID (maps directly to auth.uid())
-- profiles.user_id — application login ID (e.g. SUPER001); NOT used here.
--
-- SECURITY DEFINER: executes as the function owner so it can read profiles
--                   even when called from within an RLS policy context.
-- SET search_path:  fixed to `public` to prevent search-path injection.
-- REVOKE FROM PUBLIC: not callable as an anonymous PostgREST RPC endpoint.
-- GRANT TO authenticated: permits invocation inside RLS checks for JWT sessions.
-- -----------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.get_my_role()
RETURNS TEXT
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT role
    FROM   public.profiles
    WHERE  id = auth.uid()
    LIMIT  1;
$$;

REVOKE EXECUTE ON FUNCTION public.get_my_role() FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION public.get_my_role() TO authenticated;


-- -----------------------------------------------------------------------------
-- SECTION 2 — SHARED TRIGGER FUNCTION: set_updated_at()
--
-- Keeps updated_at current on any table that attaches this trigger.
-- -----------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;


-- -----------------------------------------------------------------------------
-- SECTION 3 — teams TABLE
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.teams (
    id               UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    name             TEXT        NOT NULL,
    captain_name     TEXT,
    captain_category TEXT,
    initial_budget   NUMERIC     NOT NULL DEFAULT 0,
    remaining_budget NUMERIC     NOT NULL DEFAULT 0,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- name has NO UNIQUE constraint — team names are editable tournament data.

DROP TRIGGER IF EXISTS trg_teams_updated_at ON public.teams;
CREATE TRIGGER trg_teams_updated_at
    BEFORE UPDATE ON public.teams
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


-- -----------------------------------------------------------------------------
-- SECTION 4 — points_table TABLE
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.points_table (
    id             UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id        UUID        NOT NULL REFERENCES public.teams(id) ON DELETE RESTRICT,
    matches_played INTEGER     NOT NULL DEFAULT 0,
    matches_lost   INTEGER     NOT NULL DEFAULT 0,
    points         INTEGER     NOT NULL DEFAULT 0,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT points_table_team_id_unique UNIQUE (team_id)
);

DROP TRIGGER IF EXISTS trg_points_table_updated_at ON public.points_table;
CREATE TRIGGER trg_points_table_updated_at
    BEFORE UPDATE ON public.points_table
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


-- -----------------------------------------------------------------------------
-- SECTION 5 — tournament_settings TABLE
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.tournament_settings (
    id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    key         TEXT        NOT NULL UNIQUE,
    value       TEXT        NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

DROP TRIGGER IF EXISTS trg_tournament_settings_updated_at ON public.tournament_settings;
CREATE TRIGGER trg_tournament_settings_updated_at
    BEFORE UPDATE ON public.tournament_settings
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


-- -----------------------------------------------------------------------------
-- SECTION 6 — ENABLE RLS
-- -----------------------------------------------------------------------------

ALTER TABLE public.teams               ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.points_table        ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tournament_settings ENABLE ROW LEVEL SECURITY;


-- -----------------------------------------------------------------------------
-- SECTION 7 — RLS POLICIES: teams
-- -----------------------------------------------------------------------------

-- Public read: tournament standings are public information.
DROP POLICY IF EXISTS teams_select_public ON public.teams;
CREATE POLICY teams_select_public
    ON public.teams
    FOR SELECT
    TO anon, authenticated
    USING (true);

-- Admin write: insert
DROP POLICY IF EXISTS teams_insert_admin ON public.teams;
CREATE POLICY teams_insert_admin
    ON public.teams
    FOR INSERT
    TO authenticated
    WITH CHECK (public.get_my_role() IN ('superadmin', 'admin'));

-- Admin write: update
DROP POLICY IF EXISTS teams_update_admin ON public.teams;
CREATE POLICY teams_update_admin
    ON public.teams
    FOR UPDATE
    TO authenticated
    USING      (public.get_my_role() IN ('superadmin', 'admin'))
    WITH CHECK (public.get_my_role() IN ('superadmin', 'admin'));

-- Admin write: delete
DROP POLICY IF EXISTS teams_delete_admin ON public.teams;
CREATE POLICY teams_delete_admin
    ON public.teams
    FOR DELETE
    TO authenticated
    USING (public.get_my_role() IN ('superadmin', 'admin'));


-- -----------------------------------------------------------------------------
-- SECTION 8 — RLS POLICIES: points_table
-- -----------------------------------------------------------------------------

DROP POLICY IF EXISTS points_table_select_public ON public.points_table;
CREATE POLICY points_table_select_public
    ON public.points_table
    FOR SELECT
    TO anon, authenticated
    USING (true);

DROP POLICY IF EXISTS points_table_insert_admin ON public.points_table;
CREATE POLICY points_table_insert_admin
    ON public.points_table
    FOR INSERT
    TO authenticated
    WITH CHECK (public.get_my_role() IN ('superadmin', 'admin'));

DROP POLICY IF EXISTS points_table_update_admin ON public.points_table;
CREATE POLICY points_table_update_admin
    ON public.points_table
    FOR UPDATE
    TO authenticated
    USING      (public.get_my_role() IN ('superadmin', 'admin'))
    WITH CHECK (public.get_my_role() IN ('superadmin', 'admin'));

DROP POLICY IF EXISTS points_table_delete_admin ON public.points_table;
CREATE POLICY points_table_delete_admin
    ON public.points_table
    FOR DELETE
    TO authenticated
    USING (public.get_my_role() IN ('superadmin', 'admin'));


-- -----------------------------------------------------------------------------
-- SECTION 9 — RLS POLICIES: tournament_settings
-- -----------------------------------------------------------------------------

DROP POLICY IF EXISTS tournament_settings_select_public ON public.tournament_settings;
CREATE POLICY tournament_settings_select_public
    ON public.tournament_settings
    FOR SELECT
    TO anon, authenticated
    USING (true);

DROP POLICY IF EXISTS tournament_settings_insert_admin ON public.tournament_settings;
CREATE POLICY tournament_settings_insert_admin
    ON public.tournament_settings
    FOR INSERT
    TO authenticated
    WITH CHECK (public.get_my_role() IN ('superadmin', 'admin'));

DROP POLICY IF EXISTS tournament_settings_update_admin ON public.tournament_settings;
CREATE POLICY tournament_settings_update_admin
    ON public.tournament_settings
    FOR UPDATE
    TO authenticated
    USING      (public.get_my_role() IN ('superadmin', 'admin'))
    WITH CHECK (public.get_my_role() IN ('superadmin', 'admin'));

DROP POLICY IF EXISTS tournament_settings_delete_admin ON public.tournament_settings;
CREATE POLICY tournament_settings_delete_admin
    ON public.tournament_settings
    FOR DELETE
    TO authenticated
    USING (public.get_my_role() IN ('superadmin', 'admin'));


-- -----------------------------------------------------------------------------
-- SECTION 10 — SEED DATA: teams
--
-- Guard: only inserts when teams is completely empty.
-- Relies on gen_random_uuid() for id — no fixed UUIDs.
-- team.name has no UNIQUE constraint; names are editable tournament data.
-- -----------------------------------------------------------------------------

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.teams LIMIT 1) THEN
        INSERT INTO public.teams (name, captain_name, captain_category, initial_budget, remaining_budget)
        VALUES
            ('Ibrahim', 'Ibrahim', 'A', 400, 400),
            ('Hussain', 'Hussain', 'A', 400, 400),
            ('Shifat',  'Shifat',  'B', 400, 400),
            ('Saadi',   'Saadi',   'B', 400, 400),
            ('Imam',    'Imam',    'C', 400, 400);
    END IF;
END $$;


-- -----------------------------------------------------------------------------
-- SECTION 11 — SEED DATA: points_table
--
-- Derives team_id from the teams table by name — no hard-coded UUIDs.
-- ON CONFLICT DO NOTHING makes this safe to re-run.
-- -----------------------------------------------------------------------------

INSERT INTO public.points_table (team_id, matches_played, matches_lost, points)
SELECT id, 0, 0, 0
FROM   public.teams
WHERE  name IN ('Ibrahim', 'Hussain', 'Shifat', 'Saadi', 'Imam')
ON CONFLICT (team_id) DO NOTHING;


-- -----------------------------------------------------------------------------
-- SECTION 12 — SEED DATA: tournament_settings
--
-- ON CONFLICT DO UPDATE so re-running corrects stale values.
-- -----------------------------------------------------------------------------

INSERT INTO public.tournament_settings (key, value, description)
VALUES
    ('initial_auction_budget', '400', 'Starting budget for each team in the auction (ML)'),
    ('base_price_category_a',  '85',  'Base bid price for Category A players (ML)'),
    ('base_price_category_b',  '75',  'Base bid price for Category B players (ML)'),
    ('base_price_category_c',  '65',  'Base bid price for Category C players (ML)')
ON CONFLICT (key) DO UPDATE
    SET value       = EXCLUDED.value,
        description = EXCLUDED.description,
        updated_at  = now();
