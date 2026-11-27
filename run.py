"""Uvicorn entrypoint: `python run.py` (host/port from app.config.settings)."""
import uvicorn

from app.config import settings

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.host, port=settings.port)
