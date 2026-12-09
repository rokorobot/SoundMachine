from fastapi import APIRouter

from app.schemas import CompareRequest
from app.prompt_engine import PromptEngine
from app.scoring_engine import ScoringEngine

router = APIRouter(prefix="/api")


@router.post("/compare")
def compare_configurations(payload: CompareRequest):
    a = payload.blueprint_a
    b = payload.blueprint_b

    scores_a = ScoringEngine.evaluate(a, PromptEngine.generate(a))
    scores_b = ScoringEngine.evaluate(b, PromptEngine.generate(b))

    diff = {}
    for field in a.model_fields.keys():
        val_a = getattr(a, field)
        val_b = getattr(b, field)
        if val_a != val_b:
            if isinstance(val_a, int):
                diff[field] = {"value_a": val_a, "value_b": val_b, "delta": val_b - val_a}
            else:
                diff[field] = {"value_a": val_a, "value_b": val_b, "delta": "changed"}

    return {
        "diff": diff,
        "scores_a": scores_a,
        "scores_b": scores_b,
        "overall_delta": scores_b["overall"] - scores_a["overall"],
    }
