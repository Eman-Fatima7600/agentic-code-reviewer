from pathlib import Path
from fastapi.middleware.cors import CORSMiddleware

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

from agents.reviewer import ReviewError, review_code

_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT / ".env")
load_dotenv(Path(__file__).resolve().parent / ".env")

app = FastAPI(title="Agentic Code Reviewer")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ReviewRequest(BaseModel):
    language: str = Field(..., min_length=1)
    code: str = Field(..., min_length=1)

    @field_validator("language", "code")
    @classmethod
    def not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty")
        return stripped


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "agentic-code-reviewer",
    }


@app.post("/review")
def review(payload: ReviewRequest):
    try:
        return review_code(payload.language, payload.code)
    except ReviewError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
