"""FastAPI entrypoint for the Quant Trading Simulator backend."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.api.backtest_routes import router as backtest_router
from backend.api.data_routes import router as data_router
from backend.api.indicator_routes import router as indicator_router
from backend.api.strategy_routes import router as strategy_router
from backend.api.ws_manual_routes import router as ws_manual_router
from backend.api.ws_routes import router as ws_router
from backend.config import Settings, get_settings
from backend.services.cache import MarketDataCache
from backend.services.market_data import MarketDataService
from backend.services.strategy_runner import StrategyRegistry, StrategyRunnerService


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        cache = MarketDataCache(resolved_settings.cache_db_path)
        market_data_service = MarketDataService(
            settings=resolved_settings,
            cache=cache,
        )
        registry = StrategyRegistry(resolved_settings.strategies_dir)
        runner = StrategyRunnerService(
            market_data_service=market_data_service,
            registry=registry,
        )

        app_instance.state.settings = resolved_settings
        app_instance.state.cache = cache
        app_instance.state.market_data_service = market_data_service
        app_instance.state.strategy_registry = registry
        app_instance.state.strategy_runner = runner
        yield

    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description="Localhost trading simulator, indicator visualizer, and dual-engine backtester.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(data_router)
    application.include_router(indicator_router)
    application.include_router(strategy_router)
    application.include_router(backtest_router)
    application.include_router(ws_router)
    application.include_router(ws_manual_router)

    @application.get("/api/health", tags=["system"])
    def health_check() -> dict[str, object]:
        return {
            "status": "ok",
            "app": resolved_settings.app_name,
            "version": resolved_settings.app_version,
            "phase": 6,
        }

    dist_dir = resolved_settings.frontend_dist_dir
    index_file = dist_dir / "index.html"
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        application.mount(
            "/assets",
            StaticFiles(directory=assets_dir),
            name="frontend-assets",
        )

    @application.get("/", include_in_schema=False)
    def serve_spa_root():
        if index_file.exists():
            return FileResponse(index_file)
        return JSONResponse(
            {
                "message": "Frontend bundle not built yet. Run 'npm run build' in simulator/frontend or visit /docs.",
                "docs": "/docs",
            }
        )

    return application


app = create_app()
