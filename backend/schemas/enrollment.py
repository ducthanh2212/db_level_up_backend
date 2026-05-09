from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field


class EnrollmentBase(BaseModel):
    student_id: str = Field(..., max_length=20)
    original_status: str | None = Field(default=None, max_length=50)
    dropout_reason: str | None = Field(default=None, max_length=255)
    promotion_result: str | None = Field(default=None, max_length=50)
    previous_retained: int = 0
    target: str = Field(..., max_length=20, pattern="^(Dropout|Enrolled|Graduate)$")


class EnrollmentCreate(EnrollmentBase):
    pass


class EnrollmentUpdate(BaseModel):
    original_status: str | None = Field(default=None, max_length=50)
    dropout_reason: str | None = Field(default=None, max_length=255)
    promotion_result: str | None = Field(default=None, max_length=50)
    previous_retained: int | None = None
    target: str | None = Field(default=None, max_length=20, pattern="^(Dropout|Enrolled|Graduate)$")


class EnrollmentOut(EnrollmentBase):
    status_id: int
    created_at: dt.datetime
    updated_at: dt.datetime

    class Config:
        from_attributes = True
