"""PostgreSQL schema (SQLAlchemy 2.0). Designed for Supabase.

Key rules enforced here:
- A match exists once: UNIQUE(provider_id, provider_match_id).
- data_source is stored on matches; training queries must filter data_source != 'demo'.
- predictions are written BEFORE kickoff and never edited (DB trigger in migration 0002);
  outcomes live in a separate table so a prediction is never rewritten after the result.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint, func, text)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _id():
    return mapped_column(BigInteger, primary_key=True, autoincrement=True)


def _now():
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Sport(Base):
    __tablename__ = "sports"
    id: Mapped[int] = _id()
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    data_status: Mapped[str] = mapped_column(String(24), default="awaiting_provider")


class DataProvider(Base):
    __tablename__ = "data_providers"
    id: Mapped[int] = _id()
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    sports: Mapped[list] = mapped_column(JSONB, default=list)
    licence_notes: Mapped[str | None] = mapped_column(Text)
    daily_request_limit: Mapped[int | None] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class Competition(Base):
    __tablename__ = "competitions"
    id: Mapped[int] = _id()
    sport_id: Mapped[int] = mapped_column(ForeignKey("sports.id"))
    provider_id: Mapped[int] = mapped_column(ForeignKey("data_providers.id"))
    provider_competition_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(160))
    country: Mapped[str | None] = mapped_column(String(80))
    format: Mapped[str | None] = mapped_column(String(40))
    __table_args__ = (UniqueConstraint("provider_id", "provider_competition_id"),)


class Team(Base):
    """Teams and individual competitors (tennis players, esports players) share this table."""
    __tablename__ = "teams"
    id: Mapped[int] = _id()
    sport_id: Mapped[int] = mapped_column(ForeignKey("sports.id"))
    provider_id: Mapped[int] = mapped_column(ForeignKey("data_providers.id"))
    provider_team_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(160))
    is_individual: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("provider_id", "provider_team_id"),)


class Player(Base):
    __tablename__ = "players"
    id: Mapped[int] = _id()
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"))
    provider_id: Mapped[int] = mapped_column(ForeignKey("data_providers.id"))
    provider_player_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(160))
    __table_args__ = (UniqueConstraint("provider_id", "provider_player_id"),)


class Match(Base):
    __tablename__ = "matches"
    id: Mapped[int] = _id()
    sport_id: Mapped[int] = mapped_column(ForeignKey("sports.id"))
    competition_id: Mapped[int | None] = mapped_column(ForeignKey("competitions.id"))
    provider_id: Mapped[int] = mapped_column(ForeignKey("data_providers.id"))
    provider_match_id: Mapped[str] = mapped_column(String(64))
    format: Mapped[str | None] = mapped_column(String(40))
    kickoff: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="scheduled")
    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    data_source: Mapped[str] = mapped_column(String(16), default="provider")
    updated_at: Mapped[datetime] = _now()
    result: Mapped["MatchResult | None"] = relationship(back_populates="match", uselist=False)
    __table_args__ = (
        UniqueConstraint("provider_id", "provider_match_id", name="uq_match_provider"),
        CheckConstraint("home_team_id <> away_team_id"),
        CheckConstraint("data_source IN ('provider','csv_import','demo')"),
        Index("ix_matches_kickoff", "kickoff"),
        Index("ix_matches_sport_comp_kickoff", "sport_id", "competition_id", "kickoff"),
    )


class MatchResult(Base):
    __tablename__ = "match_results"
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True)
    home_score: Mapped[int] = mapped_column(Integer)
    away_score: Mapped[int] = mapped_column(Integer)
    detail: Mapped[dict | None] = mapped_column(JSONB)   # sets, quarters, innings ... per sport
    recorded_at: Mapped[datetime] = _now()
    match: Mapped[Match] = relationship(back_populates="result")
    __table_args__ = (CheckConstraint("home_score >= 0 AND away_score >= 0"),)


class MatchStatistic(Base):
    __tablename__ = "match_statistics"
    id: Mapped[int] = _id()
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    stats: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (UniqueConstraint("match_id", "team_id"),)


class HistoricalPerformance(Base):
    """Point-in-time team ratings/form snapshots, so features can be rebuilt as of any date."""
    __tablename__ = "historical_performance"
    id: Mapped[int] = _id()
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    metrics: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (UniqueConstraint("team_id", "as_of"),)


class IngestionLog(Base):
    __tablename__ = "data_ingestion_logs"
    id: Mapped[int] = _id()
    provider_id: Mapped[int] = mapped_column(ForeignKey("data_providers.id"))
    started_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    rows_valid: Mapped[int] = mapped_column(Integer, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, default=0)
    rows_duplicate: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


class ModelRegistryEntry(Base):
    __tablename__ = "model_registry"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    sport_id: Mapped[int] = mapped_column(ForeignKey("sports.id"))
    competition_id: Mapped[int | None] = mapped_column(ForeignKey("competitions.id"))
    target: Mapped[str] = mapped_column(String(40))
    algorithm: Mapped[str] = mapped_column(String(40))
    version: Mapped[str] = mapped_column(String(24))
    training_dataset: Mapped[str] = mapped_column(String(160))
    training_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    training_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data_source: Mapped[str] = mapped_column(String(16))
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="candidate")
    decision_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint("status IN ('candidate','deployed','retired','rejected')"),
        CheckConstraint("data_source <> 'demo' OR status IN ('rejected','candidate')", name="ck_no_demo_deploy"),
        # at most one deployed model per (sport, competition, target)
        Index("uq_one_deployed", "sport_id", "competition_id", "target", unique=True, postgresql_where=text("status = 'deployed'"),
              postgresql_nulls_not_distinct=True),
    )


class TrainingRun(Base):
    __tablename__ = "training_runs"
    id: Mapped[int] = _id()
    model_id: Mapped[str | None] = mapped_column(ForeignKey("model_registry.id"))
    started_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    n_train: Mapped[int | None] = mapped_column(Integer)
    n_validation: Mapped[int | None] = mapped_column(Integer)
    n_test: Mapped[int | None] = mapped_column(Integer)
    log: Mapped[str | None] = mapped_column(Text)


class Prediction(Base):
    __tablename__ = "predictions"
    id: Mapped[int] = _id()
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    model_id: Mapped[str | None] = mapped_column(ForeignKey("model_registry.id"))
    model_name: Mapped[str] = mapped_column(String(80))
    model_version: Mapped[str] = mapped_column(String(24))
    payload: Mapped[dict] = mapped_column(JSONB)          # the exact response served; immutable
    made_at: Mapped[datetime] = _now()
    __table_args__ = (UniqueConstraint("match_id", "model_name", "model_version", "made_at"), Index("ix_predictions_match", "match_id"))


class PredictionOutcome(Base):
    __tablename__ = "prediction_outcomes"
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id"), primary_key=True)
    resolved_at: Mapped[datetime] = _now()
    actual: Mapped[dict] = mapped_column(JSONB)
    scores: Mapped[dict] = mapped_column(JSONB)           # per-prediction log loss, Brier, errors


class ModelEvaluation(Base):
    __tablename__ = "model_evaluations"
    id: Mapped[int] = _id()
    model_id: Mapped[str] = mapped_column(ForeignKey("model_registry.id"))
    kind: Mapped[str] = mapped_column(String(16))         # 'backtest' | 'live'
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    metrics: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()


class UserProfile(Base):
    """Links to Supabase's auth.users. Roles live in auth app_metadata, not here."""
    __tablename__ = "user_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)  # = auth.users.id
    display_name: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = _now()


class SavedMatch(Base):
    __tablename__ = "saved_matches"
    id: Mapped[int] = _id()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    note: Mapped[str | None] = mapped_column(Text)
    saved_at: Mapped[datetime] = _now()
    __table_args__ = (UniqueConstraint("user_id", "match_id"),)


class UserPreference(Base):
    __tablename__ = "user_preferences"
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    favourite_sports: Mapped[list] = mapped_column(JSONB, default=list)
    favourite_teams: Mapped[list] = mapped_column(JSONB, default=list)
    settings: Mapped[dict] = mapped_column(JSONB, default=dict)
