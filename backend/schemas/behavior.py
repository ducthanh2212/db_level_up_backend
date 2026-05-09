from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field


class BehaviorBase(BaseModel):
    student_id: str = Field(..., max_length=20)
    semester: str = Field(..., max_length=10)
    academic_year: str = Field(..., max_length=15)
    absent_days: int = Field(default=0, ge=0)
    conduct_rank_code: int | None = Field(default=None, ge=1, le=4)
    total_assignments: float | None = None
    total_time_online: float | None = None
    engagement_trend: float | None = Field(default=None, ge=-1.0, le=1.0)


class BehaviorCreate(BehaviorBase):
    pass


class BehaviorUpdate(BaseModel):
    semester: str | None = Field(default=None, max_length=10)
    academic_year: str | None = Field(default=None, max_length=15)
    absent_days: int | None = Field(default=None, ge=0)
    conduct_rank_code: int | None = Field(default=None, ge=1, le=4)
    total_assignments: float | None = None
    total_time_online: float | None = None
    engagement_trend: float | None = Field(default=None, ge=-1.0, le=1.0)


class BehaviorOut(BehaviorBase):
    behavior_id: int
    created_at: dt.datetime
    updated_at: dt.datetime

    class Config:
        from_attributes = True
