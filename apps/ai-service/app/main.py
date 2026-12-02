from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    model_path: str = "artifacts/checkpoints/best_model.onnx"
    max_landmarks_per_frame: int = 543
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


class RecognitionRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    frames: list[list[float]] = Field(min_length=1)
    language: str = Field(default="vi-VN", min_length=2, max_length=16)


class RecognitionResponse(BaseModel):
    session_id: str
    status: str
    predicted_gloss: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    message: str


settings = Settings()
app = FastAPI(title="VSign AI Inference Service", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str | bool]:
    model_available = Path(settings.model_path).is_file()
    return {"status": "ok", "model_loaded": model_available, "environment": settings.app_env}


@app.post("/v1/recognition", response_model=RecognitionResponse)
def recognize(
    payload: RecognitionRequest,
    x_session_token: Annotated[str | None, Header()] = None,
) -> RecognitionResponse:
    if not x_session_token:
        raise HTTPException(status_code=401, detail="Missing X-Session-Token header")

    for frame in payload.frames:
        if len(frame) > settings.max_landmarks_per_frame:
            raise HTTPException(status_code=422, detail="Frame contains too many landmark values")

    if not Path(settings.model_path).is_file():
        return RecognitionResponse(
            session_id=payload.session_id,
            status="model_unavailable",
            message="No inference model is configured. Upload a model before recognition.",
        )

    # Model execution is intentionally isolated behind this contract.
    return RecognitionResponse(
        session_id=payload.session_id,
        status="not_implemented",
        message="Model runner is ready to be connected to the configured checkpoint.",
    )

