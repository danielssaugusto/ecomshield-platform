"""Load and serve the versioned academic intention classifier."""
from functools import lru_cache
from pathlib import Path

import joblib
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from src.app.auth import get_current_user
from src.app.models import User

MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "bitext_intent_tfidf_logreg.joblib"
router = APIRouter(tags=["Classificação de intenção"])


class ClassifyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2_000)
    model_config = ConfigDict(extra="forbid")


class ClassifyResponse(BaseModel):
    intent: str
    probability: float = Field(ge=0, le=1)


@lru_cache(maxsize=1)
def load_model():
    """Load once, failing startup if the artifact is missing or incompatible."""
    return joblib.load(MODEL_PATH)


@router.post("/classify", response_model=ClassifyResponse)
def classify(payload: ClassifyRequest, _: User = Depends(get_current_user)) -> ClassifyResponse:
    model = load_model()
    probabilities = model.predict_proba([payload.text])[0]
    index = int(probabilities.argmax())
    return ClassifyResponse(intent=str(model.classes_[index]), probability=float(probabilities[index]))
