from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request

from .deps import require_admin, require_service_key

router = APIRouter()


def _public(r) -> dict:
    d = asdict(r)
    d.pop("decision_reasons", None) if r.status == "deployed" else None
    return d


@router.get("/models", dependencies=[Depends(require_service_key)])
def list_models(request: Request, sport: str | None = None):
    return {"models": [_public(r) for r in request.app.state.models.list(sport)]}


@router.get("/models/performance", dependencies=[Depends(require_service_key)])
def performance(request: Request):
    st = request.app.state
    deployed = [r for r in st.models.list() if r.status == "deployed"]
    return {
        "models": [
            {"sport": r.sport, "competition": r.competition, "target": r.target, "name": r.algorithm, "version": r.version,
             "kind": "trained", "trained": True, "training_period": r.training_period, "evaluation": r.metrics}
            for r in deployed
        ]
        + [
            # Sports with only the statistical baseline: reported honestly as untrained, unevaluated.
            {"sport": s["id"], "name": s.get("baselineModel"), "kind": "baseline", "trained": False, "evaluation": None}
            for s in map(st.sports.get, st.sports.ids())
            if s["modelStatus"] == "baseline" and not any(r.sport == s["id"] for r in deployed)
        ],
        "note": "Evaluation figures come only from chronological backtests of registered models.",
    }


@router.get("/models/{sport}/status", dependencies=[Depends(require_service_key)])
def sport_status(sport: str, request: Request):
    st = request.app.state
    s = st.sports.get(sport)
    if s is None:
        raise HTTPException(404, "Unknown sport.")
    av = st.sports.availability(sport)
    return {"sport": sport, "available": av.available, "reason": av.reason, "data_status": s["dataStatus"],
            "model_status": s["modelStatus"], "registered_models": len(st.models.list(sport)),
            "deployed_models": [r.id for r in st.models.list(sport) if r.status == "deployed"]}


@router.post("/models/{model_id}/deploy")
def deploy(model_id: str, request: Request, _admin: dict = Depends(require_admin)):
    reg = request.app.state.models
    if model_id not in {r.id for r in reg.list()}:
        raise HTTPException(404, "Unknown model.")
    ok, reasons = reg.try_deploy(model_id)
    return {"deployed": ok, "reasons": reasons}
