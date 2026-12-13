from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/health")
def health(request: Request):
    st = request.app.state
    return {
        "status": "ok",
        "environment": st.settings.environment,
        "sports_loaded": len(st.sports.ids()),
        "models_registered": len(st.models.list()),
        "database_configured": st.settings.database_url is not None,
    }
