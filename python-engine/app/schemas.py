"""Pydantic request/response schemas. Every API response is validated against these."""
from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

Prob = Field(ge=0.0, le=1.0)


class TeamRef(BaseModel):
    id: int | str
    name: str = Field(min_length=1, max_length=120)


class HistoricalMatch(BaseModel):
    id: int | str
    date: AwareDatetime
    home_id: int | str
    away_id: int | str
    home_goals: int | None = Field(default=None, ge=0, le=99)
    away_goals: int | None = Field(default=None, ge=0, le=99)


class PredictRequest(BaseModel):
    sport: str = Field(min_length=1, max_length=40)
    competition: str | None = Field(default=None, max_length=120)
    format: str | None = Field(default=None, max_length=40)
    match_id: int | str
    kickoff: AwareDatetime
    home_team: TeamRef
    away_team: TeamRef
    data_source: Literal["provider", "csv_import", "demo"]
    home_history: list[HistoricalMatch] = Field(default_factory=list, max_length=200)
    away_history: list[HistoricalMatch] = Field(default_factory=list, max_length=200)
    h2h: list[HistoricalMatch] = Field(default_factory=list, max_length=200)


class BatchRequest(BaseModel):
    requests: list[PredictRequest] = Field(min_length=1)


class Scoreline(BaseModel):
    score: str
    probability: float = Prob


class FootballPrediction(BaseModel):
    home_win: float = Prob
    draw: float = Prob
    away_win: float = Prob
    both_teams_to_score: float = Prob
    over_0_5_goals: float = Prob
    over_1_5_goals: float = Prob
    over_2_5_goals: float = Prob
    over_3_5_goals: float = Prob
    over_4_5_goals: float = Prob
    expected_home_goals: float = Field(ge=0)
    expected_away_goals: float = Field(ge=0)
    top_scorelines: list[Scoreline]


class Confidence(BaseModel):
    """Deliberately not a 'confidence score': it states whether probabilities were validated
    and how much data sits behind them."""
    calibration_status: Literal["unvalidated", "validated"]
    data_quality: Literal["good", "fair", "limited"]
    sample_matches: dict[str, int]


class ModelInfo(BaseModel):
    name: str
    version: str
    kind: Literal["baseline", "trained", "ensemble"]
    trained: bool


class PredictResponse(BaseModel):
    status: Literal["ok", "unavailable"]
    sport: str
    competition: str | None = None
    match_id: str
    home_team: str
    away_team: str
    data_source: Literal["provider", "csv_import", "demo"]
    generated_at: str
    reason: str | None = None
    prediction: FootballPrediction | None = None
    confidence: Confidence | None = None
    model: ModelInfo | None = None
    explanation: list[str] = Field(default_factory=list)


class BatchResponse(BaseModel):
    results: list[PredictResponse]
