import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from typing import Annotated, Literal, Optional

from fastapi import Body, Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

API_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [API_DIR, os.path.join(os.path.dirname(API_DIR), "model")]
from journal import PROMPTS, JournalError  # noqa: E402
from ollama_server import OllamaServer  # noqa: E402
from personalize import OllamaBackend  # noqa: E402
from pets import MAX_PHOTO_BYTES, MAX_PHOTOS, Gallery, PhotoError  # noqa: E402
from quotes import Quotes  # noqa: E402
from radio import Radio  # noqa: E402
from service import (CONSENT_VERSION, DEFAULT_DB, AuthError, ConsentError,  # noqa: E402
                     TooManyAttempts, UsernameTaken, WellbeingService)

Confidence = Literal["low", "medium", "high"]
ConsentScope = Literal["ai_suggestions", "ai_journal_text"]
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


class SafetyQuestion(BaseModel):
    question: str
    note: str
    support: Support


class ExtractedItem(BaseModel):
    value: Optional[float]
    confidence: Confidence
    evidence: str
    reader: Literal["rules", "ai"] = Field(
        default="rules", description="'ai' when the AI model read this item, not the rules.")


class JournalIn(BaseModel):
    entries: list[JournalAnswer] = Field(
        min_length=1, max_length=len(PROMPTS),
        description="Answers to journal_prompts, in the same order.")
    ai_read: bool = Field(
        default=False,
        description="Let the AI model help read this entry. Only used if the person has "
                    "turned on full-journal sharing (consent 'ai_journal_text').")


class JournalOut(BaseModel):
    ai_read: bool = Field(description="Whether the AI model helped read this entry.")
    items: dict[str, ExtractedItem]
    found: list[str] = Field(
        description="Items read with medium or high confidence: show for review.")
    unclear: list[str] = Field(
        description="Items to ask as follow-up questions. A low-confidence "
                    "value may be shown as a hint, never as a default.")
    safety_concern: bool
    support: Optional[Support]
    safety_question: Optional[SafetyQuestion] = Field(
        default=None,
        description="Set when the journal might describe thoughts of self-harm but doesn't say "
                    "so explicitly. Ask the question before showing results, show 'support' "
                    "straight away on a 'yes', and send the answer back as "
                    "journal.safety_answer.")


class JournalExtraction(BaseModel):
    items: dict[str, ExtractedItem]
    safety_concern: bool
    safety_question_asked: bool = False
    safety_answer: Optional[Literal["yes", "no"]] = Field(
        default=None, description="Required when safety_question_asked is true.")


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


class Suggestion(BaseModel):
    id: str
    title: str
    dimension: str
    reason: str
    first_step: str
    steps: list[str]
    why_it_helps: str
    source: str


class SuggestionsOut(BaseModel):
    response_id: int
    source: Literal["library", "ai"] = Field(
        description="'ai' when the AI model personalised the ideas, 'library' for the "
                    "rule-based ones.")
    items: list[Suggestion]


class PersonalizeIn(BaseModel):
    journal_entries: Optional[list[JournalAnswer]] = Field(
        default=None, max_length=len(PROMPTS),
        description="This check-in's journal answers, only if the user chose to share them. "
                    "Used for this request and never stored.")


class ConsentRecord(BaseModel):
    granted: bool
    version: Optional[str]
    updated_at: Optional[str]


class AIProvider(BaseModel):
    name: str = Field(description="The AI model, which runs on Solace's own server.")


class ConsentsOut(BaseModel):
    policy_version: str
    ai_available: bool = Field(description="Whether AI suggestions are set up on this server.")
    ai_provider: Optional[AIProvider]
    ai_suggestions: ConsentRecord
    ai_journal_text: ConsentRecord


class ConsentIn(BaseModel):
    granted: bool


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
    suggestions: list[Suggestion]
    ai_personalize: bool = Field(
        description="True when the client should ask for AI-personalised suggestions.")


class Highlight(BaseModel):
    item: str
    dimension: str
    kind: Literal["strength", "work_on"]
    text: str


class HistoryEntry(Previous):
    journal_quotes: list[str] = Field(
        description="Up to 3 short quotes saved from a journal check-in (empty for surveys).")
    highlights: list[Highlight] = Field(
        default_factory=list,
        description="Survey answers that stood out, compared with the training data "
                    "(empty for journals).")


class Track(BaseModel):
    id: str
    title: str
    url: str = Field(description="Path to stream the track from, under this API.")
    credit: Optional[str] = Field(
        description="Attribution the licence asks for, shown while the track plays.")


class Station(BaseModel):
    id: str
    name: str
    description: str
    color: Optional[str] = Field(
        default=None,
        description="The station's colour in the player, as #rrggbb.")
    artist: str
    album: Optional[str]
    licence: str
    licence_url: str
    source_url: str
    tracks: list[Track]


class StationsOut(BaseModel):
    stations: list[Station]


class GalleryPhoto(BaseModel):
    id: str
    url: str = Field(description="Unsplash image link for the full photo.")
    thumb: str = Field(description="Unsplash image link for a small version.")
    alt: str
    photographer: str
    photographer_url: str
    photo_url: str = Field(description="The photo's page on Unsplash.")


class GalleryOut(BaseModel):
    photos: list[GalleryPhoto]


class PetPhoto(BaseModel):
    id: int
    uploaded_at: str


class PetPhotosOut(BaseModel):
    photos: list[PetPhoto]
    max_photos: int


class Quote(BaseModel):
    quote: str
    author: Optional[str] = None
    work: Optional[str] = None


class QuoteOut(BaseModel):
    quote: Optional[Quote] = Field(
        description="Today's quote, or null if quotes aren't set up or API Ninjas can't be reached.")
    source: str = "API Ninjas"
    source_url: str = "https://api-ninjas.com/api/quotes"


class HistoryOut(BaseModel):
    user_id: str
    responses: list[HistoryEntry]


def show_logs():
    logger = logging.getLogger("solace")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app):
    show_logs()
    service = WellbeingService(db_path=os.environ.get("WELLBEING_DB", DEFAULT_DB))
    backend = service.personalizer.backend
    ollama = OllamaServer(backend.url, backend.model) if isinstance(backend, OllamaBackend) else None
    if ollama:
        ollama.start()
    service.warm_up()
    app.state.service = service
    try:
        yield
    finally:
        if ollama:
            ollama.stop()


app = FastAPI(
    title="Wellbeing API",
    version="0.1.0",
    description="Scores wellbeing from an 18-question survey or a short journal. "
                "Sign in with /auth/register or /auth/login, then send the token as "
                "'Authorization: Bearer <token>'.",
    lifespan=lifespan,
)

# The phone app's origins (Capacitor); SOLACE_APP_ORIGINS adds more.
APP_ORIGINS = ["capacitor://localhost", "https://localhost", "http://localhost"] + [
    o.strip() for o in os.environ.get("SOLACE_APP_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=APP_ORIGINS,
                   allow_methods=["GET", "POST", "PUT", "DELETE"],
                   allow_headers=["Authorization", "Content-Type"])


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
    return {"status": "ok", "model_version": service.model_version,
            "safety_check": service.safety_check}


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


def get_radio(request: Request) -> Radio:
    if not hasattr(request.app.state, "radio"):
        request.app.state.radio = Radio()
    return request.app.state.radio


@app.get("/radio/stations", response_model=StationsOut)
def radio_stations(radio: Radio = Depends(get_radio)):
    """Music stations with tracks on this server. Public: the music is public domain or
    Creative Commons, and audio elements can't send a sign-in token."""
    return {"stations": radio.stations()}


@app.get("/radio/{station_id}/{track:path}")
def radio_track(station_id: str, track: str, radio: Radio = Depends(get_radio)):
    path = radio.track_path(station_id, track)
    if path is None:
        raise HTTPException(status_code=404, detail="No such track.")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})


def get_quotes(request: Request) -> Quotes:
    if not hasattr(request.app.state, "quotes"):
        request.app.state.quotes = Quotes()
    return request.app.state.quotes


@app.get("/me/quote", response_model=QuoteOut)
def my_quote(username: str = Depends(current_user), quotes: Quotes = Depends(get_quotes)):
    """An inspirational quote for today, the same one all day."""
    return {"quote": quotes.for_user(username)}


def get_gallery(request: Request) -> Gallery:
    if not hasattr(request.app.state, "gallery"):
        request.app.state.gallery = Gallery()
    return request.app.state.gallery


@app.get("/pets/gallery", response_model=GalleryOut)
def pet_gallery(gallery: Gallery = Depends(get_gallery)):
    """Pet photos from Unsplash, with the credit to show. The images load from Unsplash."""
    return {"photos": gallery.photos()}


def pet_photos_out(service, username):
    return {"photos": service.pet_photos(username), "max_photos": MAX_PHOTOS}


@app.get("/me/pets", response_model=PetPhotosOut)
def my_pet_photos(username: str = Depends(current_user),
                  service: WellbeingService = Depends(get_service)):
    return pet_photos_out(service, username)


@app.post("/me/pets", response_model=PetPhoto, status_code=201,
          openapi_extra={"requestBody": {"required": True, "content": {
              "image/jpeg": {"schema": {"type": "string", "format": "binary"}}}}})
async def upload_pet_photo(request: Request, username: str = Depends(current_user),
                           service: WellbeingService = Depends(get_service)):
    """Upload a photo of your pet as the request body (image/jpeg, up to 3 MB). Its metadata,
    such as where it was taken, is removed before it is saved."""
    if request.headers.get("content-type", "").split(";")[0].strip() != "image/jpeg":
        raise HTTPException(status_code=415, detail="Only JPEG photos can be uploaded.")
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="Photos can be up to 3 MB.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_PHOTO_BYTES:
            raise HTTPException(status_code=413, detail="Photos can be up to 3 MB.")
    try:
        return service.add_pet_photo(username, bytes(data))
    except PhotoError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/me/pets/{photo_id}", response_class=Response,
         responses={200: {"content": {"image/jpeg": {}}}})
def my_pet_photo(photo_id: int = Path(ge=1), username: str = Depends(current_user),
                 service: WellbeingService = Depends(get_service)):
    data = service.pet_photo(username, photo_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Photo not found.")
    return Response(data, media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=86400"})


@app.delete("/me/pets/{photo_id}", status_code=204)
def delete_my_pet_photo(photo_id: int = Path(ge=1), username: str = Depends(current_user),
                        service: WellbeingService = Depends(get_service)):
    if not service.delete_pet_photo(username, photo_id):
        raise HTTPException(status_code=404, detail="Photo not found.")
    return Response(status_code=204)


@app.get("/questions", response_model=QuestionsOut)
def questions(service: WellbeingService = Depends(get_service)):
    return {"model_version": service.model_version, "questions": service.questions(),
            "journal_prompts": PROMPTS, "privacy_notice": service.privacy_notice()}


@app.post("/journal/extract", response_model=JournalOut)
def journal_extract(body: JournalIn, username: str = Depends(current_user),
                    service: WellbeingService = Depends(get_service)):
    try:
        return service.extract_journal(body.entries, username, body.ai_read)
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


@app.get("/me/responses/{response_id}/suggestions", response_model=SuggestionsOut)
def my_suggestions(response_id: int = Path(ge=1),
                   username: str = Depends(current_user),
                   service: WellbeingService = Depends(get_service)):
    suggestions = service.suggestions_for(username, response_id)
    if suggestions is None:
        raise HTTPException(status_code=404, detail="Check-in not found.")
    return {"response_id": response_id, **suggestions}


@app.post("/me/responses/{response_id}/suggestions/personalize", response_model=SuggestionsOut)
def personalize_suggestions(body: PersonalizeIn = Body(default_factory=PersonalizeIn),
                            response_id: int = Path(ge=1),
                            username: str = Depends(current_user),
                            service: WellbeingService = Depends(get_service)):
    try:
        suggestions = service.personalize(username, response_id, body.journal_entries)
    except ConsentError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if suggestions is None:
        raise HTTPException(status_code=404, detail="Check-in not found.")
    return {"response_id": response_id, **suggestions}


def ai_status(service):
    return {"policy_version": CONSENT_VERSION, "ai_available": service.personalizer.available,
            "ai_provider": service.personalizer.provider}


@app.get("/me/consents", response_model=ConsentsOut)
def my_consents(username: str = Depends(current_user),
                service: WellbeingService = Depends(get_service)):
    return {**ai_status(service), **service.consents(username)}


@app.put("/me/consents/{scope}", response_model=ConsentsOut)
def update_consent(body: ConsentIn, scope: ConsentScope = Path(),
                   username: str = Depends(current_user),
                   service: WellbeingService = Depends(get_service)):
    try:
        consents = service.set_consent(username, scope, body.granted)
    except ConsentError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {**ai_status(service), **consents}
