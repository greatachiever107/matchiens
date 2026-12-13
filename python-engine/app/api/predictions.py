from fastapi import APIRouter, Depends, HTTPException, Request

from ..schemas import BatchRequest, BatchResponse, PredictRequest, PredictResponse
from .deps import require_service_key

router = APIRouter(dependencies=[Depends(require_service_key)])


@router.post("/predict", response_model=PredictResponse, response_model_exclude_none=True)
def predict(body: PredictRequest, request: Request):
    return request.app.state.predictions.predict(body.model_dump())


@router.post("/predict/batch", response_model=BatchResponse, response_model_exclude_none=True)
def predict_batch(body: BatchRequest, request: Request):
    limit = request.app.state.settings.max_batch_size
    if len(body.requests) > limit:
        raise HTTPException(413, f"Batch too large (max {limit}).")
    svc = request.app.state.predictions
    return {"results": [svc.predict(r.model_dump()) for r in body.requests]}
