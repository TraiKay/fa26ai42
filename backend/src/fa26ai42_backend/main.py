from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from redis import Redis
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from fa26ai42_backend import __version__
from fa26ai42_backend.api.auth import router as auth_router
from fa26ai42_backend.api.alert_channels import router as alert_channels_router
from fa26ai42_backend.api.cameras import router as cameras_router
from fa26ai42_backend.api.detection_settings import router as detection_settings_router
from fa26ai42_backend.api.behaviors import router as behaviors_router
from fa26ai42_backend.api.behavior_history import router as behavior_history_router
from fa26ai42_backend.api.alerts import router as alerts_router
from fa26ai42_backend.api.config_revisions import router as config_revisions_router
from fa26ai42_backend.api.events import router as events_router
from fa26ai42_backend.api.event_actions import router as event_actions_router
from fa26ai42_backend.api.event_groups import router as event_groups_router
from fa26ai42_backend.api.event_media import router as event_media_router
from fa26ai42_backend.api.live_frames import router as live_frames_router
from fa26ai42_backend.api.rois import router as rois_router
from fa26ai42_backend.api.storage import router as storage_router
from fa26ai42_backend.api.users import router as users_router
from fa26ai42_backend.db import create_database_engine, create_session_factory
from fa26ai42_backend.event_realtime import EventUpdateBroker, RedisEventUpdateBroker
from fa26ai42_backend.live_frames import LiveFrameStore, RedisLiveFrameStore
from fa26ai42_backend.settings import Settings, get_settings
from fa26ai42_backend.storage_service import (
    MediaRpcProtocol,
    RedisMediaRpcClient,
    StorageCleanupRequest,
    read_storage_policy,
    run_storage_cleanup,
)

logger = logging.getLogger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    engine: Engine | None = None,
    session_factory: sessionmaker[Session] | None = None,
    event_update_broker: EventUpdateBroker | None = None,
    live_frame_store: LiveFrameStore | None = None,
    media_rpc_client: MediaRpcProtocol | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    resolved_engine = engine or create_database_engine(resolved_settings)
    resolved_session_factory = session_factory or create_session_factory(resolved_engine)
    redis = Redis.from_url(resolved_settings.redis_url, decode_responses=True, protocol=2)
    # A blocking XREAD must outlast the heartbeat interval at the socket layer.
    stream_reader = Redis.from_url(
        resolved_settings.redis_url,
        decode_responses=True,
        protocol=2,
        socket_timeout=resolved_settings.sse_block_milliseconds / 1000 + 5,
        socket_connect_timeout=5,
    )
    resolved_event_update_broker = event_update_broker or RedisEventUpdateBroker(
        redis,
        resolved_settings.redis_dashboard_event_stream,
        block_milliseconds=resolved_settings.sse_block_milliseconds,
        read_redis=stream_reader,
    )
    resolved_live_frame_store = live_frame_store or RedisLiveFrameStore(
        redis, resolved_settings.redis_live_frame_prefix
    )
    resolved_media_rpc_client = media_rpc_client or RedisMediaRpcClient(redis, resolved_settings.media_root)

    async def auto_cleanup_loop(stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            interval_seconds = 60 * 60
            try:
                policy = read_storage_policy(resolved_settings.media_root, redis)
                interval_seconds = max(60, int(policy.get("cleanup_interval_minutes", 60)) * 60)
            except Exception:
                pass
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
                break
            except TimeoutError:
                pass
            try:
                policy = read_storage_policy(resolved_settings.media_root, redis)
                if not bool(policy.get("auto_cleanup_enabled", False)):
                    continue

                def _tick() -> None:
                    with resolved_session_factory() as session:
                        run_storage_cleanup(
                            session,
                            media_root=resolved_settings.media_root,
                            redis=redis,
                            rpc=resolved_media_rpc_client,
                            user=None,
                            body=StorageCleanupRequest(mode="orphans", dry_run=False),
                        )
                        run_storage_cleanup(
                            session,
                            media_root=resolved_settings.media_root,
                            redis=redis,
                            rpc=resolved_media_rpc_client,
                            user=None,
                            body=StorageCleanupRequest(mode="retention", dry_run=False),
                        )

                await asyncio.to_thread(_tick)
            except Exception:
                logger.warning("Scheduled storage cleanup failed", exc_info=True)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):  # type: ignore[no-untyped-def]
        stop_cleanup = asyncio.Event()
        cleanup_task = asyncio.create_task(auto_cleanup_loop(stop_cleanup))
        try:
            yield
        finally:
            stop_cleanup.set()
            cleanup_task.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup_task
            stream_reader.close()
            redis.close()

    app = FastAPI(
        title="FA26AI42 Security API",
        version=__version__,
        description="Backend quản lý camera, ROI, sự kiện an ninh và phân quyền.",
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.engine = resolved_engine
    app.state.session_factory = resolved_session_factory
    app.state.event_update_broker = resolved_event_update_broker
    app.state.live_frame_store = resolved_live_frame_store
    app.state.media_rpc_client = resolved_media_rpc_client
    app.state.live_redis = redis

    @app.exception_handler(RequestValidationError)
    async def invalid_request_handler(request: Request, exc: RequestValidationError):
        try:
            return await request_validation_exception_handler(request, exc)
        except ValueError:
            # Nonfinite input is invalid JSON; never echo it into JSONResponse.
            return JSONResponse(status_code=422, content={"detail":"Giá trị số trong request phải hữu hạn"})

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        del request, exc
        return JSONResponse(
            status_code=500,
            content={"detail": "Đã xảy ra lỗi nội bộ"},
        )

    @app.get("/health", tags=["Hệ thống"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(users_router, prefix="/api/v1")
    app.include_router(cameras_router, prefix="/api/v1")
    app.include_router(detection_settings_router, prefix="/api/v1")
    app.include_router(rois_router, prefix="/api/v1")
    app.include_router(event_groups_router, prefix="/api/v1")
    app.include_router(event_media_router, prefix="/api/v1")
    app.include_router(behaviors_router, prefix="/api/v1")
    app.include_router(behavior_history_router, prefix="/api/v1")
    app.include_router(alerts_router, prefix="/api/v1")
    app.include_router(events_router, prefix="/api/v1")
    app.include_router(event_actions_router, prefix="/api/v1")
    app.include_router(live_frames_router, prefix="/api/v1")
    app.include_router(config_revisions_router, prefix="/api/v1")
    app.include_router(alert_channels_router, prefix="/api/v1")
    app.include_router(storage_router, prefix="/api/v1")
    return app
