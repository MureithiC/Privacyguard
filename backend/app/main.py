"""FastAPI application factory."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging, request_id_var
from app.db.session import get_engine

logger = logging.getLogger("privacyguard.http")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), interest-cohort=()",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    app = FastAPI(
        title="PrivacyGuard API",
        version="1.0.0",
        description="Digital footprint discovery, removal requests and breach monitoring. All responses use "
        "`{data, meta}` on success and `{error: {code, message, details}}` on failure.",
        # The contract is published as docs/openapi.json; production does not serve interactive docs.
        openapi_url=None if settings.is_production else f"{settings.api_prefix}/openapi.json",
        docs_url=None if settings.is_production else f"{settings.api_prefix}/docs",
        redoc_url=None,
    )
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.public_web_url],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["content-type", "x-csrf-token", "idempotency-key"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        token = request_id_var.set(rid[:64])
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid[:64]
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if request.url.path.endswith("/docs"):
            del response.headers["Content-Security-Policy"]  # Swagger UI needs scripts
        if settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
        logger.info("request", extra={"extra_fields": {
            "method": request.method, "path": request.url.path, "status": response.status_code,
            "ms": round((time.perf_counter() - start) * 1000, 1), "request_id": rid[:64]}})  # fmt: skip
        return response

    from app.modules import dashboard_router
    from app.modules.alerts.router import router as alerts
    from app.modules.auth.router import router as auth
    from app.modules.billing.router import router as billing
    from app.modules.breach.router import router as breach
    from app.modules.brokers.router import router as brokers
    from app.modules.discovery.router import router as discovery
    from app.modules.identity.router import router as identity
    from app.modules.legal.router import router as legal
    from app.modules.monitoring.router import router as monitoring
    from app.modules.quickcheck.router import router as quickcheck
    from app.modules.removal.router import router as removal
    from app.modules.settings.router import router as settings_router

    for r in (quickcheck, auth, identity, discovery, brokers, removal, breach, alerts, monitoring, legal, settings_router, billing,
              dashboard_router.router):  # fmt: skip
        app.include_router(r, prefix=settings.api_prefix)

    if settings.dev_mailbox and settings.environment in ("development", "test"):
        from app.modules.dev_router import router as dev

        app.include_router(dev, prefix=settings.api_prefix)

    @app.get("/healthz", tags=["ops"])
    def healthz():
        return {"status": "ok"}

    @app.get("/readyz", tags=["ops"])
    def readyz():
        with get_engine().connect() as c:
            c.execute(text("select 1"))
        return {"status": "ready"}

    @app.get(f"{settings.api_prefix}/meta", tags=["ops"])
    def meta():
        from app.providers.lookup.profiles import CREDITS as LOOKUP_CREDITS
        from app.providers.registry import get_breach_provider, get_lookup_providers, get_search_providers
        from app.providers.search.community import CREDITS as COMMUNITY_CREDITS

        bp = get_breach_provider()
        sps = get_search_providers()
        # Credits required or requested by free data sources, shown wherever their data appears.
        credits = {"xposedornot": {"name": "XposedOrNot", "url": "https://xposedornot.com", "for": "breach data"},
                   "gdelt": {"name": "The GDELT Project", "url": "https://www.gdeltproject.org", "for": "news search"},
                   "hibp": {"name": "Have I Been Pwned", "url": "https://haveibeenpwned.com", "for": "breach data"},
                   "brave": {"name": "Brave Search", "url": "https://brave.com/search/api/", "for": "web search"}}
        credits |= COMMUNITY_CREDITS | LOOKUP_CREDITS
        lps = get_lookup_providers()
        used = [p.code for p in sps] + ([bp.code] if bp else []) + [p.code for p in lps]
        return {"data": {
            "environment": settings.environment,
            "search_providers": [{"code": p.code, "demo": p.is_demo} for p in sps],
            "breach_provider": {"code": bp.code, "demo": bp.is_demo} if bp else None,
            "lookup_providers": [p.code for p in lps],
            "attributions": [credits[c] for c in used if c in credits],
            "all_free": settings.all_free,
        }}  # fmt: skip

    return app


app = create_app()
