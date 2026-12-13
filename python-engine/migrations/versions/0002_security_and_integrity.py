"""Row Level Security for Supabase + immutable predictions.

Revision ID: 0002
Revises: 0001

The browser never talks to these tables directly with elevated rights: Express/FastAPI use the
server connection. RLS is enabled everywhere as defence in depth (Supabase exposes tables through
its REST API), and only per-user tables get policies.
"""
from alembic import op

revision = "0002"
down_revision = "0001"

ALL = ["sports", "data_providers", "competitions", "teams", "players", "matches", "match_results", "match_statistics",
       "historical_performance", "data_ingestion_logs", "model_registry", "training_runs", "predictions",
       "prediction_outcomes", "model_evaluations", "user_profiles", "saved_matches", "user_preferences"]
USER_TABLES = ["user_profiles", "saved_matches", "user_preferences"]
PUBLIC_READ = ["sports", "competitions", "teams", "matches", "match_results", "predictions", "prediction_outcomes"]


def upgrade() -> None:
    for t in ALL:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
    for t in PUBLIC_READ:
        op.execute(f'CREATE POLICY "{t}_read" ON {t} FOR SELECT USING (true)')
    for t in USER_TABLES:
        op.execute(f'CREATE POLICY "{t}_own" ON {t} FOR ALL USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid())')
    # Predictions are written before the match and never edited or deleted.
    op.execute("""
        CREATE OR REPLACE FUNCTION forbid_prediction_change() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'predictions are immutable'; END; $$ LANGUAGE plpgsql;
    """)
    op.execute("CREATE TRIGGER predictions_immutable BEFORE UPDATE OR DELETE ON predictions "
               "FOR EACH ROW EXECUTE FUNCTION forbid_prediction_change()")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS predictions_immutable ON predictions")
    op.execute("DROP FUNCTION IF EXISTS forbid_prediction_change()")
    for t in USER_TABLES:
        op.execute(f'DROP POLICY IF EXISTS "{t}_own" ON {t}')
    for t in PUBLIC_READ:
        op.execute(f'DROP POLICY IF EXISTS "{t}_read" ON {t}')
    for t in ALL:
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")
