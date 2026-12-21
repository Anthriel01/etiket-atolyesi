from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.guard import LocalGuard
from app.config import Config
from app.container import build
from app.domain.errors import AppError, Conflict, FileBusy, InvalidInput, NotFound

STATUS = {NotFound: 404, Conflict: 409, InvalidInput: 422, FileBusy: 423}


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config.from_env()
    parts = build(config)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        parts.close()

    app = FastAPI(title="Etiket Atölyesi", lifespan=lifespan)
    app.add_middleware(LocalGuard, allowed_hosts=config.allowed_hosts)

    @app.exception_handler(AppError)
    async def known(_, error: AppError):
        code = next((c for kind, c in STATUS.items() if isinstance(error, kind)), 400)
        return JSONResponse({"detail": str(error)}, code)

    for router in parts.routers:
        app.include_router(router)
    if config.static.exists():
        app.mount("/", StaticFiles(directory=config.static, html=True))
    return app
