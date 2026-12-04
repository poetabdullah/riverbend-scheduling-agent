"""Mock scheduling API. Stub proving the contract layer is wired; replaced by the API PR."""

from fastapi import FastAPI
from pydantic import BaseModel


class Health(BaseModel):
    status: str


def create_app() -> FastAPI:
    app = FastAPI(title="Riverbend scheduling API", version="0.1.0")

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health(status="ok")

    return app


app = create_app()
