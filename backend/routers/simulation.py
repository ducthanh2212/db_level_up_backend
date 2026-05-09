from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from services.simulation_service import run_simulation

router = APIRouter(prefix="/simulation", tags=["simulation"])


class SimulationModification(BaseModel):
    table: str | None = None
    field: str
    condition: dict = Field(default_factory=dict)
    new_value: object


class SimulationRunRequest(BaseModel):
    scenario_name: str | None = None
    modifications: list[SimulationModification] = Field(default_factory=list)


@router.post("/run")
def run(payload: SimulationRunRequest, db: Session = Depends(get_db)):
    try:
        result = run_simulation(
            db,
            scenario_name=payload.scenario_name,
            modifications=[m.model_dump() for m in payload.modifications],
        )
        return {
            "success": True,
            "data": {
                "before": result.before,
                "after": result.after,
                "delta": result.delta,
                "affected_students": result.affected_students,
                "prob_metrics": result.prob_metrics,
            },
            "message": "OK",
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/scenarios")
def scenarios():
    # Preset scenarios — conditions must work with the aggregated dataset
    # (1 row per student, absent_days = mean across all semesters, etc.)
    return {
        "success": True,
        "data": [
            {
                "scenario_name": "Hỗ trợ xe đưa đón",
        "description": "Giả định trường cung cấp xe đưa đón cho HS ở xa → giảm khoảng cách (distance_km) xuống 1",
                "modifications": [
                    {
                        "table": "dim_students",
            "field": "distance_km",
                        "condition": {},
            "new_value": 1,
                    }
                ],
            },
            {
                "scenario_name": "Giảm số ngày vắng cho nhóm nghỉ nhiều",
                "description": "Can thiệp giảm absent_days xuống 5 cho HS có trung bình nghỉ > 10 ngày/kỳ",
                "modifications": [
                    {
                        "table": "fact_behavior_engagement",
                        "field": "absent_days",
                        "condition": {"min_value": 10},
                        "new_value": 5,
                    }
                ],
            },
            {
                "scenario_name": "Tăng cường tương tác số",
                "description": "Cải thiện engagement_trend lên 0.3 cho HS có xu hướng âm",
                "modifications": [
                    {
                        "table": "fact_behavior_engagement",
                        "field": "engagement_trend",
                        "condition": {"max_value": 0},
                        "new_value": 0.3,
                    }
                ],
            },
        ],
        "message": "OK",
    }
