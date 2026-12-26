from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .auth import UserModel, get_current_admin, get_current_fan, get_current_user
from .signup import database, router

app = FastAPI()
app.include_router(router)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Validation inputs can contain passwords, including inside rejected fields.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": error["loc"], "type": error["type"]} for error in exc.errors()
    ]})


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


# --- bearer-auth dependencies ---

@app.get("/api/auth/me")
async def me(current: UserModel = Depends(get_current_user)) -> UserModel:
    """Return the authenticated user's public fields."""
    return current


class MatchSummary(BaseModel):
    id: str
    name: str


class MatchList(BaseModel):
    matches: list[MatchSummary]


@app.get("/api/matches")
async def list_matches(conn=Depends(database)) -> MatchList:
    rows = await conn.fetch("SELECT id, name FROM public.matches ORDER BY id")
    return MatchList(matches=[MatchSummary(id=row["id"], name=row["name"]) for row in rows])


# --- protected match routes ---

@app.post("/api/matches/{match_id}/simulate")
async def simulate_admin(current: UserModel = Depends(get_current_admin)) -> dict:
    """Admin-only: trigger a simulation for the match."""
    return {"status": "simulation started", "admin": current.id}


@app.post("/api/matches/{match_id}/predictions")
async def submit_prediction(
    current: UserModel = Depends(get_current_fan),
) -> dict:
    """Fan-only: submit a prediction bucket for the next over."""
    return {"status": "prediction accepted", "fan": current.id}
