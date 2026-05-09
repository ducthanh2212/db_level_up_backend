from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field


class AcademicBase(BaseModel):
    student_id: str = Field(..., max_length=20)
    academic_year: str = Field(..., max_length=15)
    class_id: str | None = Field(default=None, max_length=10)
    score_math: float | None = None
    score_literature: float | None = None
    score_english: float | None = None
    gpa: float | None = None
    failed_subjects_count: int = 0
    critical_failed_count: int = 0
    academic_rank_code: int | None = None
    academic_honor_code: int | None = None


class AcademicCreate(AcademicBase):
    pass


class AcademicUpdate(BaseModel):
    academic_year: str | None = Field(default=None, max_length=15)
    class_id: str | None = Field(default=None, max_length=10)
    score_math: float | None = None
    score_literature: float | None = None
    score_english: float | None = None
    gpa: float | None = None
    failed_subjects_count: int | None = None
    critical_failed_count: int | None = None
    academic_rank_code: int | None = None
    academic_honor_code: int | None = None


class AcademicOut(AcademicBase):
    record_id: int
    created_at: dt.datetime
    updated_at: dt.datetime

    class Config:
        from_attributes = True
