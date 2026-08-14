"""ASGI entry point used by Uvicorn and the backend container."""

from .app import create_app

app = create_app()
