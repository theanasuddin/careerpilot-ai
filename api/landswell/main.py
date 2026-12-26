"""FastAPI application. Vercel loads `app` from api/app.py, which imports it from here."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from landswell import __version__
from landswell.api import (
    adding,
    agent,
    applications,
    attachments,
    companies,
    cvs,
    demo,
    design,
    documents,
    emails,
    health,
    insights,
    internal,
    interviews,
    invitations,
    jobs,
    language_models,
    matches,
    me,
    messages,
    numbers,
    packs,
    preparation,
    profile,
    ratings,
    searches,
    texts,
    writing,
)
from landswell.core.auth import left_meanwhile
from landswell.core.config import Settings, get_settings
from landswell.core.db import create_engine, create_sessionmaker
from landswell.core.errors import CatchUnexpectedErrors, register_error_handlers
from landswell.core.headers import SafeHeaders
from landswell.core.limits import LimitAddresses, Limiter
from landswell.core.report import Reporter, ReportFirst
from landswell.llm.catalog import Catalog


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = create_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(
        title="Landswell API",
        version=__version__,
        description="Job discovery, matching and the career agent behind Landswell.",
        lifespan=lifespan,
        docs_url="/docs" if settings.shows_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.shows_docs else None,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = create_sessionmaker(engine)
    app.state.per_person = Limiter(settings.requests_per_person, 60)
    app.state.catalog = Catalog(settings)

    # Starlette runs the last middleware added first. CORS wraps whatever can answer with an
    # error, or the browser wouldn't let the web app read it.
    app.add_middleware(CatchUnexpectedErrors, explain=left_meanwhile)
    app.add_middleware(LimitAddresses, limiter=Limiter(settings.requests_per_address, 60))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_origin_regex=settings.cors_allowed_origin_regex,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        # The name of a file.
        expose_headers=["Content-Disposition"],
        max_age=600,
    )
    app.add_middleware(SafeHeaders)
    if settings.sentry_dsn:
        app.add_middleware(ReportFirst, deliver=Reporter(settings).deliver)
    register_error_handlers(app)

    app.include_router(health.router)
    app.include_router(numbers.router)
    app.include_router(demo.router)
    app.include_router(invitations.router)
    app.include_router(me.router)
    app.include_router(profile.router)
    app.include_router(documents.router)
    app.include_router(attachments.router)
    app.include_router(adding.router)
    app.include_router(jobs.router)
    app.include_router(companies.router)
    app.include_router(language_models.router)
    app.include_router(searches.router)
    app.include_router(matches.router)
    app.include_router(ratings.router)
    app.include_router(applications.router)
    app.include_router(interviews.router)
    app.include_router(preparation.router)
    app.include_router(texts.router)
    app.include_router(writing.router)
    app.include_router(cvs.router)
    app.include_router(packs.router)
    app.include_router(design.router)
    app.include_router(agent.router)
    app.include_router(emails.router)
    app.include_router(messages.router)
    app.include_router(insights.router)
    app.include_router(internal.router)
    return app


app = create_app()
