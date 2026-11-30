import json
import os
import sys
from contextlib import asynccontextmanager
from typing import Annotated, Literal, Optional

from fastapi import Body, Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

API_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [API_DIR, os.path.join(os.path.dirname(API_DIR), "model")]
from journal import PROMPTS, JournalError  # noqa: E402
from service import (DEFAULT_DB, PRIVACY_NOTICE, AuthError, TooManyAttempts,  # noqa: E402
                     UsernameTaken, WellbeingService)

Confidence = Literal["low", "medium", "high"]
Source = Literal["survey", "journal"]
JournalAnswer = Annotated[str, Field(max_length=10_000)]
USERNAME_RULES = {"min_length": 3, "max_length": 100, "pattern": r"^[A-Za-z0-9_.\-]+$"}
PASSWORD_RULES = {"min_length": 8, "max_length": 128}


class Credentials(BaseModel):
    username: str = Field(**USERNAME_RULES)
    password: str = Field(**PASSWORD_RULES)


class SessionOut(BaseModel):
    token: str
    username: str
    expires_at: str


class Me(BaseModel):
    username: str


class PasswordConfirmation(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class Question(BaseModel):
    id: str
    label: str
    question: str
    min: float
    max: float


class QuestionsOut(BaseModel):
    model_version: str
    questions: list[Question]
    journal_prompts: list[str]
    privacy_notice: str


class Support(BaseModel):
    level: Literal["crisis", "low_score", "info"]
    message: str


class ExtractedItem(BaseModel):
    value: Optional[float]
    confidence: Confidence
    evidence: str


class JournalIn(BaseModel):
    entries: list[JournalAnswer] = Field(
        min_length=1, max_length=len(PROMPTS),
        description="Answers to journal_prompts, in the same order.")


class JournalOut(BaseModel):
    items: dict[str, ExtractedItem]
    found: list[str] = Field(
        description="Items read with medium or high confidence: show for review.")
    unclear: list[str] = Field(
        description="Items to ask as follow-up questions. A low-confidence "
                    "value may be shown as a hint, never as a default.")
    safety_concern: bool
    support: Optional[Support]


class JournalExtraction(BaseModel):
    items: dict[str, ExtractedItem]
    safety_concern: bool


class ResponseIn(BaseModel):
    source: Source = "survey"
    answers: dict[str, float]
    journal: Optional[JournalExtraction] = Field(
        default=None,
        description="For source='journal': the extraction returned by /journal/extract.")
    save: bool = True


class Previous(BaseModel):
    id: int
    created_at: str
    source: Source
    model_version: str
    overall: float
    subscores: dict[str, float]
    rest: float


class Changes(BaseModel):
    overall: float
    subscores: dict[str, float]
    rest: float


class ResultOut(BaseModel):
    id: Optional[int]
    user_id: str
    created_at: Optional[str]
    source: Source
    model_version: str
    overall: float = Field(description="0-100: higher than this % of people in the training data.")
    subscores: dict[str, float] = Field(description="Approximate percentiles per dimension.")
    rest: float
    answers: dict[str, float]
    previous: Optional[Previous]
    changes: Optional[Changes]
    support: Optional[Support]


class HistoryOut(BaseModel):
    user_id: str
    responses: list[Previous]


@asynccontextmanager
async def lifespan(app):
    service = WellbeingService(db_path=os.environ.get("WELLBEING_DB", DEFAULT_DB))
    service.warm_up()
    app.state.service = service
    yield


app = FastAPI(
    title="Wellbeing API",
    version="0.1.0",
    description="Scores wellbeing from an 18-question survey or a short journal. "
                "Sign in with /auth/register or /auth/login, then send the token as "
                "'Authorization: Bearer <token>'.",
    lifespan=lifespan,
)


def get_service(request: Request) -> WellbeingService:
    return request.app.state.service


bearer = HTTPBearer(auto_error=False)


def unauthorized(detail):
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def get_token(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> str:
    if credentials is None:
        raise unauthorized("Sign in required.")
    return credentials.credentials


def current_user(token: str = Depends(get_token),
                 service: WellbeingService = Depends(get_service)) -> str:
    username = service.user_for_token(token)
    if username is None:
        raise unauthorized("Your session has expired. Please sign in again.")
    return username


@app.get("/health")
def health(service: WellbeingService = Depends(get_service)):
    return {"status": "ok", "model_version": service.model_version}


@app.post("/auth/register", response_model=SessionOut, status_code=201)
def register(body: Credentials, service: WellbeingService = Depends(get_service)):
    try:
        return service.register(body.username, body.password)
    except UsernameTaken as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/auth/login", response_model=SessionOut)
def login(body: Credentials, service: WellbeingService = Depends(get_service)):
    try:
        return service.login(body.username, body.password)
    except TooManyAttempts as e:
        raise HTTPException(status_code=429, detail=str(e))
    except AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))


@app.post("/auth/logout", status_code=204)
def logout(token: str = Depends(get_token), service: WellbeingService = Depends(get_service)):
    service.logout(token)
    return Response(status_code=204)


@app.get("/auth/me", response_model=Me)
def me(username: str = Depends(current_user)):
    return {"username": username}


@app.get("/questions", response_model=QuestionsOut)
def questions(service: WellbeingService = Depends(get_service)):
    return {"model_version": service.model_version, "questions": service.questions(),
            "journal_prompts": PROMPTS, "privacy_notice": PRIVACY_NOTICE}


@app.post("/journal/extract", response_model=JournalOut)
def journal_extract(body: JournalIn, _: str = Depends(current_user),
                    service: WellbeingService = Depends(get_service)):
    try:
        return service.extract_journal(body.entries)
    except JournalError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/responses", response_model=ResultOut, status_code=201)
def submit_response(body: ResponseIn, username: str = Depends(current_user),
                    service: WellbeingService = Depends(get_service)):
    if body.source == "journal" and body.journal is None:
        raise HTTPException(status_code=422,
                            detail="source 'journal' requires the 'journal' extraction.")
    extraction = body.journal.model_dump() if body.journal else None
    if extraction and set(extraction["items"]) != set(service.items):
        raise HTTPException(status_code=422,
                            detail="'journal' must contain every survey item.")
    try:
        return service.submit(username, body.answers, body.source, extraction, body.save)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/me/responses", response_model=HistoryOut)
def my_history(username: str = Depends(current_user),
               service: WellbeingService = Depends(get_service)):
    return {"user_id": username, "responses": service.history(username)}


@app.delete("/me/responses/{response_id}", status_code=204)
def delete_my_response(response_id: int = Path(ge=1),
                       username: str = Depends(current_user),
                       service: WellbeingService = Depends(get_service)):
    if not service.delete_response(username, response_id):
        raise HTTPException(status_code=404, detail="Check-in not found.")
    return Response(status_code=204)


@app.get("/me/export")
def export_my_data(format: Literal["json", "csv"] = Query("json"),
                   username: str = Depends(current_user),
                   service: WellbeingService = Depends(get_service)):
    filename = f"wellbeing-{username}.{format}"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    if format == "csv":
        return Response(service.export_csv(username), media_type="text/csv", headers=headers)
    body = json.dumps(service.export(username), indent=2)
    return Response(body, media_type="application/json", headers=headers)


@app.delete("/me", status_code=204)
def delete_my_account(body: PasswordConfirmation = Body(...),
                      username: str = Depends(current_user),
                      service: WellbeingService = Depends(get_service)):
    try:
        service.delete_account(username, body.password)
    except TooManyAttempts as e:
        raise HTTPException(status_code=429, detail=str(e))
    except AuthError as e:
        raise HTTPException(status_code=403, detail=str(e))
    return Response(status_code=204)
