"""HTTP API."""

from fastapi import FastAPI

from .. import __version__
from ..config import settings

app = FastAPI(title="chess-coach", version=__version__)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "env": settings.app_env}
