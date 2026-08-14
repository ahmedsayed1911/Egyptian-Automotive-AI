"""FastAPI application factory and versioned routes."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.diagnostic.config import DEFAULT_CONFIG, KnowledgePolicy
from src.diagnostic.engine import DiagnosticEngine
from src.voice.config import VoiceConfig
from src.voice.pipeline import VoicePipeline

from .audio_upload import save_validated_upload
from .config import ApiConfig
from .errors import ApiError
from .metrics import AppMetrics
from .middleware import error_payload, install_boundary_middleware
from .schemas import (
    ChatRequest,
    DiagnosticResponse,
    DiagnosticStateResponse,
    ErrorResponse,
    HealthResponse,
    ReadyResponse,
    ResetSessionResponse,
    SessionResponse,
    VehicleInput,
    VoiceResponse,
)
from .serializers import state_response
from .services import DiagnosticService, VoiceService, component_status
from .store import AudioArtifactStore, InMemorySessionStore, record_to_dict

VERSION = "5.0.0"


def create_app(
    config: ApiConfig | None = None,
    *,
    engine: DiagnosticEngine | None = None,
    voice_pipeline: VoicePipeline | None = None,
) -> FastAPI:
    config = config or ApiConfig.from_env()
    injected_engine = engine
    injected_pipeline = voice_pipeline

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        startup_error = ""
        active_engine = injected_engine
        if active_engine is None:
            policy = KnowledgePolicy(
                allow_unreviewed=config.allow_unreviewed_knowledge,
                allow_approved_with_changes=True,
                allow_needs_specialist=config.environment != "production",
                allow_rejected=False,
            )
            engine_config = replace(DEFAULT_CONFIG, policy=policy)
            try:
                active_engine = await asyncio.to_thread(
                    DiagnosticEngine.create, config.project_root, engine_config
                )
            except Exception as exc:  # readiness reports failure without leaking it
                logging.getLogger("automotive.api").exception("core_startup_failed")
                startup_error = type(exc).__name__

        app.state.engine = active_engine
        app.state.startup_error = startup_error
        app.state.metrics = AppMetrics()
        if active_engine is not None:
            sessions = InMemorySessionStore(
                active_engine, config.session_ttl_seconds
            )
            artifacts = AudioArtifactStore(config.audio_reference_ttl_seconds)
            pipeline = injected_pipeline or VoicePipeline(
                active_engine,
                VoiceConfig().with_overrides(
                    max_audio_seconds=config.max_audio_seconds,
                    enable_tts=config.voice_tts_enabled,
                ),
                root=config.project_root,
            )
            app.state.sessions = sessions
            app.state.audio_artifacts = artifacts
            app.state.voice_pipeline = pipeline
            app.state.diagnostic_service = DiagnosticService(
                active_engine, sessions, app.state.metrics
            )
            app.state.voice_service = VoiceService(
                pipeline, sessions, artifacts, app.state.metrics, config
            )
        yield
        if getattr(app.state, "sessions", None) is not None:
            app.state.sessions.clear()
        if getattr(app.state, "audio_artifacts", None) is not None:
            app.state.audio_artifacts.cleanup()

    app = FastAPI(
        title="مساعد تشخيص أعطال السيارات",
        description="Arabic automotive triage API backed by the Phase 3 and 4 engines.",
        version=VERSION,
        lifespan=lifespan,
    )
    app.state.config = config
    app.state.engine = None
    app.state.voice_pipeline = None
    app.state.startup_error = "Application has not started."
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    install_boundary_middleware(app, config)

    def request_id(request: Request) -> str:
        return getattr(request.state, "request_id", "unknown")

    def require_core(request: Request) -> DiagnosticEngine:
        active = getattr(request.app.state, "engine", None)
        if active is None:
            raise ApiError(503, "CORE_UNAVAILABLE", "Diagnostic core is unavailable.", retryable=True)
        return active

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc, request_id(request)),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            {"location": list(item.get("loc", ())), "type": item.get("type", "")}
            for item in exc.errors()
        ]
        error = ApiError(
            422,
            "VALIDATION_ERROR",
            "The request contains invalid or missing fields.",
            details={"issues": details},
        )
        return JSONResponse(
            status_code=422,
            content=error_payload(error, request_id(request)),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        error = ApiError(
            exc.status_code,
            "ROUTE_NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR",
            "The requested route was not found." if exc.status_code == 404 else "The request could not be completed.",
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(error, request_id(request)),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger("automotive.api").exception(
            "unhandled_request_error request_id=%s", request_id(request)
        )
        error = ApiError(
            500,
            "INTERNAL_ERROR",
            "An unexpected error occurred.",
            retryable=True,
        )
        return JSONResponse(
            status_code=500,
            content=error_payload(error, request_id(request)),
        )

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {"name": "automotive-diagnostic-assistant", "version": VERSION}

    @app.get("/health", response_model=HealthResponse)
    async def health(request: Request) -> HealthResponse:
        components = component_status(
            getattr(request.app.state, "engine", None),
            getattr(request.app.state, "voice_pipeline", None),
            getattr(request.app.state, "startup_error", ""),
        )
        degraded = any(item["status"] != "available" for item in components.values())
        metrics = (
            request.app.state.metrics.snapshot()
            if config.debug and getattr(request.app.state, "metrics", None)
            else None
        )
        return HealthResponse(
            status="degraded" if degraded else "ok",
            version=VERSION,
            components=components,
            metrics=metrics,
        )

    @app.get("/ready", response_model=ReadyResponse)
    async def ready(request: Request) -> ReadyResponse | JSONResponse:
        active = getattr(request.app.state, "engine", None)
        is_ready = bool(active is not None and active.view.entries)
        payload = ReadyResponse(
            ready=is_ready,
            core_diagnosis="available" if is_ready else "unavailable",
        )
        if not is_ready:
            return JSONResponse(status_code=503, content=payload.model_dump())
        return payload

    @app.post(
        "/api/v1/sessions",
        response_model=SessionResponse,
        status_code=201,
        responses={503: {"model": ErrorResponse}},
    )
    async def create_session(request: Request) -> SessionResponse:
        engine = require_core(request)
        record = request.app.state.sessions.create()
        return SessionResponse.model_validate(record_to_dict(record, engine))

    @app.get(
        "/api/v1/sessions/{session_id}",
        response_model=SessionResponse,
        responses={404: {"model": ErrorResponse}},
    )
    async def get_session(session_id: str, request: Request) -> SessionResponse:
        engine = require_core(request)
        record = request.app.state.sessions.get(session_id)
        return SessionResponse.model_validate(record_to_dict(record, engine))

    @app.delete(
        "/api/v1/sessions/{session_id}",
        status_code=204,
        responses={404: {"model": ErrorResponse}},
    )
    async def delete_session(session_id: str, request: Request) -> Response:
        require_core(request)
        request.app.state.sessions.delete(session_id)
        return Response(status_code=204)

    @app.post(
        "/api/v1/sessions/{session_id}/reset",
        response_model=ResetSessionResponse,
        responses={404: {"model": ErrorResponse}},
    )
    async def reset_session(session_id: str, request: Request) -> ResetSessionResponse:
        engine = require_core(request)
        record = request.app.state.sessions.reset(session_id)
        session = SessionResponse.model_validate(record_to_dict(record, engine))
        return ResetSessionResponse(replaced_session_id=session_id, session=session)

    @app.patch(
        "/api/v1/sessions/{session_id}/vehicle",
        response_model=SessionResponse,
        responses={404: {"model": ErrorResponse}},
    )
    async def update_vehicle(
        session_id: str, payload: VehicleInput, request: Request
    ) -> SessionResponse:
        engine = require_core(request)
        values = payload.model_dump(exclude_unset=True)
        request.app.state.diagnostic_service.update_vehicle(session_id, values)
        record = request.app.state.sessions.get(session_id)
        return SessionResponse.model_validate(record_to_dict(record, engine))

    @app.post(
        "/api/v1/sessions/{session_id}/chat",
        response_model=DiagnosticResponse,
        responses={404: {"model": ErrorResponse}},
    )
    async def chat(
        session_id: str,
        payload: ChatRequest,
        request: Request,
        debug: bool = Query(default=False),
    ) -> DiagnosticResponse:
        require_core(request)
        if len(payload.message) > config.max_message_characters:
            raise ApiError(
                413,
                "MESSAGE_TOO_LONG",
                "The message exceeds the configured character limit.",
                details={"maximum_characters": config.max_message_characters},
            )
        return await asyncio.to_thread(
            request.app.state.diagnostic_service.chat,
            session_id,
            payload.message,
            debug=config.debug and debug,
        )

    @app.post(
        "/api/v1/sessions/{session_id}/voice",
        response_model=VoiceResponse,
        responses={404: {"model": ErrorResponse}},
    )
    async def voice(
        session_id: str,
        request: Request,
        audio: UploadFile = File(...),
        synthesize: bool = Form(default=False),
        debug: bool = Query(default=False),
    ) -> VoiceResponse:
        require_core(request)
        request.app.state.sessions.get(session_id)
        upload = await save_validated_upload(audio, config)
        try:
            return await asyncio.to_thread(
                request.app.state.voice_service.process,
                session_id,
                upload,
                synthesize=synthesize,
                debug=config.debug and debug,
            )
        finally:
            upload.path.unlink(missing_ok=True)

    @app.get(
        "/api/v1/sessions/{session_id}/diagnostics/state",
        response_model=DiagnosticStateResponse,
        responses={404: {"model": ErrorResponse}},
    )
    async def diagnostic_state(
        session_id: str,
        request: Request,
        debug: bool = Query(default=False),
    ) -> DiagnosticStateResponse:
        engine = require_core(request)
        with request.app.state.sessions.guard(session_id):
            state = engine.get_session(session_id)
            return state_response(state, include_debug=config.debug and debug)

    @app.get("/api/v1/audio/{token}")
    async def response_audio(token: str, request: Request) -> FileResponse:
        require_core(request)
        artifact = request.app.state.audio_artifacts.get(token)
        if artifact is None:
            raise ApiError(
                404,
                "AUDIO_NOT_FOUND",
                "The response audio does not exist or has expired.",
            )
        return FileResponse(
            artifact.path,
            media_type=artifact.media_type,
            headers={"Cache-Control": "private, max-age=60, no-store"},
        )

    return app
