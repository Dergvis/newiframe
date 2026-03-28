from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from service_layer import ServiceLayer
from session_store import SessionStore


DB_PATH = Path(os.getenv("IFRAME_DB_PATH", "/tmp/iframe_sessions.db"))
TOKEN_TTL_SEC = int(os.getenv("IFRAME_TOKEN_TTL_SEC", "900"))
WIDGET_ORIGINS = [o.strip() for o in os.getenv("IFRAME_WIDGET_ALLOWED_ORIGINS", "https://widget.everybank.ru").split(",") if o.strip()]

store = SessionStore(DB_PATH)
service = ServiceLayer(store)
app = FastAPI(title="Everybank Flow API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=WIDGET_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ValueError)
async def value_error_handler(_, exc: ValueError):
    return JSONResponse(
        status_code=400,
        content={"detail": str(exc)},
    )


@app.middleware("http")
async def csp_frame_ancestors(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = f"frame-ancestors {' '.join(WIDGET_ORIGINS)}"
    return response


class PartnerRegisterReq(BaseModel):
    partner_id: str
    name: str
    allowed_origins: list[str] = Field(default_factory=list)
    scopes: list[str] = Field(default_factory=lambda: ["iframe:create_session"])


class TokenReq(BaseModel):
    partner_id: str
    partner_secret: str
    nonce: str


class SessionReq(BaseModel):
    external_user_id: str


class EmbedBootstrapReq(BaseModel):
    embed_key: str
    external_user_id: str | None = None


class IntakeIdReq(BaseModel):
    session_id: str
    purchase_id: str


class IntakeFileReq(BaseModel):
    session_id: str
    filename: str
    content_base64: str


class LawReq(BaseModel):
    session_id: str
    law: str


class OfferSelectReq(BaseModel):
    session_id: str
    bank_ids: list[str]


class ManagerReq(BaseModel):
    session_id: str
    mode: str
    payload: dict[str, Any] = Field(default_factory=dict)


class StatusReq(BaseModel):
    session_id: str


class PipelineStartReq(BaseModel):
    session_id: str


class PipelineTaskReq(BaseModel):
    task_id: str


def _partner_secret(partner_id: str) -> str:
    partner = store.get_partner(partner_id)
    if not partner:
        raise HTTPException(status_code=404, detail="Unknown partner")
    return partner["secret"]


def _encode_token(payload: dict[str, Any], secret: str) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def _decode_token(token: str, secret: str) -> dict[str, Any]:
    try:
        body, sig = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Bad token format") from exc

    expected = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise HTTPException(status_code=401, detail="Bad token signature")

    payload = json.loads(base64.urlsafe_b64decode(body.encode("ascii")).decode("utf-8"))
    if payload.get("exp", 0) < int(time.time()):
        raise HTTPException(status_code=401, detail="Token expired")
    return payload


def _auth_payload(authorization: str = Header(...)) -> dict[str, Any]:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Bearer token required")
    token = authorization.split(" ", 1)[1].strip()
    try:
        unsigned = token.split(".", 1)[0]
        seed_payload = json.loads(base64.urlsafe_b64decode(unsigned.encode("ascii")).decode("utf-8"))
        partner_id = seed_payload["partner_id"]
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc

    secret = _partner_secret(partner_id)
    payload = _decode_token(token, secret)
    return payload


def _assert_scope(payload: dict[str, Any], scope: str) -> None:
    scopes = set(payload.get("scopes") or [])
    if scope not in scopes:
        raise HTTPException(status_code=403, detail=f"Missing scope: {scope}")


def _origin_from_request(request: Request) -> str:
    return request.headers.get("origin", "").strip()


def _assert_origin_allowed(*, origin: str, allowed_origins: list[str]) -> None:
    if not origin:
        raise HTTPException(status_code=400, detail="Origin header is required for iframe flow")
    if origin not in allowed_origins:
        raise HTTPException(status_code=403, detail="Origin not allowed for partner")


@app.post("/api/v1/partners/register")
def register_partner(req: PartnerRegisterReq):
    secret = secrets.token_urlsafe(24)
    embed_key = f"emb_{secrets.token_urlsafe(24)}"
    store.put_partner(
        partner_id=req.partner_id,
        name=req.name,
        secret=secret,
        embed_key=embed_key,
        allowed_origins=req.allowed_origins,
        scopes=req.scopes,
    )
    return {
        "partner_id": req.partner_id,
        "secret": secret,
        "embed_key": embed_key,
        "allowed_origins": req.allowed_origins,
        "scopes": req.scopes,
    }


@app.post("/api/v1/auth/token")
def auth_token(req: TokenReq):
    partner = store.get_partner(req.partner_id)
    if not partner:
        raise HTTPException(status_code=404, detail="Partner not found")
    if not hmac.compare_digest(req.partner_secret, partner["secret"]):
        raise HTTPException(status_code=401, detail="Invalid partner secret")

    if not store.use_nonce(req.nonce):
        raise HTTPException(status_code=409, detail="Nonce already used")

    payload = {
        "partner_id": req.partner_id,
        "scopes": partner["scopes"],
        "exp": int(time.time()) + TOKEN_TTL_SEC,
        "nonce": req.nonce,
    }
    token = _encode_token(payload, partner["secret"])
    return {"access_token": token, "token_type": "bearer", "expires_in": TOKEN_TTL_SEC}


@app.post("/api/v1/embed/bootstrap")
def embed_bootstrap(req: EmbedBootstrapReq, request: Request):
    partner = store.get_partner_by_embed_key(req.embed_key)
    if not partner:
        raise HTTPException(status_code=404, detail="Unknown embed key")

    origin = _origin_from_request(request)
    _assert_origin_allowed(origin=origin, allowed_origins=partner["allowed_origins"])

    payload = {
        "partner_id": partner["partner_id"],
        "scopes": partner["scopes"],
        "exp": int(time.time()) + TOKEN_TTL_SEC,
        "nonce": str(uuid.uuid4()),
    }
    access_token = _encode_token(payload, partner["secret"])

    ext_user = req.external_user_id or f"anon_{uuid.uuid4().hex[:10]}"
    event = service.create_session(
        partner_id=partner["partner_id"],
        external_user_id=ext_user,
        origin=origin,
        channel="iframe",
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": TOKEN_TTL_SEC,
        "session": event,
    }


@app.get("/api/v1/embed/config")
def embed_config(payload: dict[str, Any] = Depends(_auth_payload)):
    partner = store.get_partner(payload["partner_id"])
    return {
        "widget_origins": WIDGET_ORIGINS,
        "partner_id": payload["partner_id"],
        "allowed_origins": partner["allowed_origins"] if partner else [],
    }


@app.post("/api/v1/sessions")
def create_session(req: SessionReq, request: Request, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    partner = store.get_partner(payload["partner_id"])
    if not partner:
        raise HTTPException(status_code=404, detail="Unknown partner")

    origin = _origin_from_request(request)
    _assert_origin_allowed(origin=origin, allowed_origins=partner["allowed_origins"])

    ev = service.create_session(
        partner_id=payload["partner_id"],
        external_user_id=req.external_user_id,
        origin=origin,
        channel="iframe",
    )
    return ev


@app.post("/api/v1/intake/id")
def intake_id(req: IntakeIdReq, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.intake_id(session_id=req.session_id, purchase_id=req.purchase_id)


@app.post("/api/v1/intake/file")
def intake_file(req: IntakeFileReq, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.intake_file(session_id=req.session_id, filename=req.filename, content_base64=req.content_base64)


@app.post("/api/v1/law")
def set_law(req: LawReq, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.select_law(session_id=req.session_id, law=req.law)


@app.get("/api/v1/offers")
def get_offers(session_id: str, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.get_offers(session_id=session_id)


@app.post("/api/v1/offers/select")
def offers_select(req: OfferSelectReq, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.select_banks(session_id=req.session_id, bank_ids=req.bank_ids)


@app.post("/api/v1/documents/upload")
def upload_document(req: IntakeFileReq, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.upload_document(session_id=req.session_id, filename=req.filename, content_base64=req.content_base64)


@app.post("/api/v1/manager/request")
def manager_request(req: ManagerReq, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.request_manager(session_id=req.session_id, mode=req.mode, payload=req.payload)


@app.get("/api/v1/status")
def status(session_id: str, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.get_status(session_id=session_id)


@app.post("/api/v1/pipeline/start")
def pipeline_start(req: PipelineStartReq, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.start_pipeline(session_id=req.session_id)


@app.get("/api/v1/pipeline/task")
def pipeline_task(task_id: str, payload: dict[str, Any] = Depends(_auth_payload)):
    _assert_scope(payload, "iframe:create_session")
    return service.get_task_status(task_id=task_id)
